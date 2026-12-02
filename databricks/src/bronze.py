import json
from pyspark.sql import functions as F, types as T


def ingest(ctx):
    m = ctx.manifest
    fmt = m["source_format"]
    if fmt not in {"csv", "json", "parquet"}:
        raise ValueError("Unsupported source format")
    path = ctx.root + "/batches/" + ctx.ids["batch_id"] + "/source." + fmt
    if path != m["source_path"]:
        raise ValueError("Source path mismatch")
    existing = ctx.scoped("bronze.records", batch=True).where("entry_kind = 'batch'")
    if not existing.take(1):
        opts = m.get("reader_options", {})
        allowed = {"csv": {"header","delimiter","encoding"}, "json": {"multiLine"}, "parquet": set()}
        if set(opts) - allowed[fmt]:
            raise ValueError("Unsupported reader options")
        if fmt == "csv":
            from csv_source import csv_rows
            parsed, schema = csv_rows(ctx.spark, path, opts)
        else:
            reader = ctx.spark.read.format(fmt).options(**opts)
            if fmt == "json":
                reader = reader.option("mode","PERMISSIVE").option("columnNameOfCorruptRecord","_dg_corrupt")
            raw = reader.load(path)
            schema = T.StructType([f for f in raw.schema if fmt != "json" or f.name != "_dg_corrupt"])
            names = schema.fieldNames()
            if len(set(n.casefold() for n in names)) != len(names):
                raise ValueError("Ambiguous source fields")
            cols = [F.col("`" + n.replace("`","``") + "`") for n in names]
            corrupt = F.col("_dg_corrupt") if fmt == "json" and "_dg_corrupt" in raw.columns else F.lit(None).cast("string")
            parsed = raw.select(F.to_json(F.struct(*cols), {"ignoreNullFields":"false"}).alias("original_json"),
                                corrupt.alias("malformed_text"))
        rows = parsed.withColumn("entry_kind",F.lit("record")).withColumn("record_id",F.expr("uuid()"))
        marker = ctx.spark.range(1).selectExpr("'batch' AS entry_kind","CAST(NULL AS STRING) AS record_id",
                                               "CAST(NULL AS STRING) AS malformed_text").withColumn("original_json",F.lit(schema.json()))
        output = rows.unionByName(marker).withColumn("source_name",F.lit(m["source_name"])).withColumn("source_path",F.lit(path))
        output = output.withColumn("ingested_at",F.current_timestamp()).withColumn(
            "parse_error",F.when(F.col("malformed_text").isNotNull(),F.lit("Malformed source record")))
        for k,v in ctx.ids.items():
            if k != "run_id":
                output = output.withColumn(k,F.lit(v))
        output.write.format("delta").mode("append").option("txnAppId",ctx.ids["batch_id"]).option(
            "txnVersion",0).saveAsTable(ctx.table("bronze.records"))
    ctx.write(existing.selectExpr("ingested_at AS captured_at","original_json AS schema_json"), "bronze.schema_snapshots",batch=True)


def records(ctx):
    snapshot = ctx.scoped("bronze.schema_snapshots",batch=True).select("schema_json").first()
    schema = T.StructType.fromJson(json.loads(snapshot.schema_json))
    frame = ctx.scoped("bronze.records",batch=True).where("entry_kind = 'record'")
    from remediation import candidates
    frame = candidates(ctx,frame,schema)
    return frame.withColumn("values",F.from_json("original_json",schema,{"mode":"FAILFAST"})), schema
