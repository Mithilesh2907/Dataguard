"""Strict CSV width checks and bounded row batches for single-file uploads."""
import csv
import io
import json
import os

from pyspark.sql import types as T


def csv_rows(spark, path, options):
    import pandas as pd

    delimiter = options.get("delimiter", ",")
    encoding = options.get("encoding", "utf-8-sig")
    header = str(options.get("header", True)).lower()
    if os.path.getsize(path) > 50 * 1024 * 1024:
        raise ValueError("CSV exceeds the 50 MiB single-file processing limit")
    if not isinstance(delimiter,str) or len(delimiter) != 1 or header not in {"true","false"}:
        raise ValueError("Invalid CSV delimiter or header setting")
    with open(path, encoding=encoding, newline="") as stream:
        first = next(csv.reader(stream,delimiter=delimiter,strict=True),None)
    if not first:
        raise ValueError("CSV requires a header or a first data record")
    names = first if header == "true" else [f"_c{i}" for i in range(len(first))]
    if any(not name for name in names) or len({n.casefold() for n in names}) != len(names):
        raise ValueError("CSV requires nonempty, unique field names")
    schema = T.StructType([T.StructField(name,T.StringType()) for name in names])

    def parse(files):
        for frame in files:
            for content in frame.content:
                stream = io.TextIOWrapper(io.BytesIO(content), encoding=encoding, newline="")
                captured = []

                def lines():
                    for line in stream:
                        captured.append(line)
                        yield line

                reader = csv.reader(lines(),delimiter=delimiter,strict=True)
                if header == "true":
                    next(reader)
                batch = []
                while True:
                    captured.clear()
                    try:
                        values = next(reader)
                    except StopIteration:
                        break
                    except csv.Error:
                        values = None
                    if values is None or len(values) != len(names):
                        batch.append((None,"".join(captured)))
                    else:
                        record = dict(zip(names,(value if value else None for value in values)))
                        batch.append((json.dumps(record,ensure_ascii=False),None))
                    if len(batch) == 2048:
                        yield pd.DataFrame(batch,columns=["original_json","malformed_text"])
                        batch.clear()
                if batch:
                    yield pd.DataFrame(batch,columns=["original_json","malformed_text"])

    files = spark.read.format("binaryFile").load(path).select("content")
    return files.mapInPandas(parse,"original_json string, malformed_text string"), schema
