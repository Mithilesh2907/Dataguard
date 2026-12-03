"""Shared notebook parameters, table names and scoped Delta writes."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from pyspark.sql import functions as F


def identifier(value):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError("Expected a simple catalog, schema or column identifier")
    return value


def widget(dbutils, key, default=""):
    if key not in dbutils.widgets.getAll():
        dbutils.widgets.text(key, default)
    return dbutils.widgets.get(key)


class Context:
    def __init__(self, spark, dbutils, setup=False):
        self.spark = spark
        self.catalog = identifier(widget(dbutils, "catalog", "workspace"))
        self.schemas = {s: identifier(widget(dbutils, s + "_schema", s))
                        for s in ("bronze", "silver", "quarantine", "gold")}
        self.volume = identifier(widget(dbutils, "volume", "uploads"))
        if setup:
            return
        self.ids = {k: str(UUID(widget(dbutils, k))) for k in
                    ("dataset_id", "version_id", "batch_id", "run_id")}
        self.root = f"/Volumes/{self.catalog}/{self.schemas['bronze']}/{self.volume}/datasets/{self.ids['dataset_id']}"
        path = self.root + "/runs/" + self.ids["run_id"] + "/manifest.json"
        if widget(dbutils, "manifest_path") != path or widget(dbutils, "contract_version", "1") != "1":
            raise ValueError("Invalid manifest path or version")
        with open(path, encoding="utf8") as stream:
            self.manifest = json.load(stream)
        if self.manifest.get("contract_version") != 1 or any(self.manifest.get(k) != v for k,v in self.ids.items()):
            raise ValueError("Manifest identity mismatch")

    def table(self, key):
        layer, name = key.split(".")
        return f"{self.catalog}.{self.schemas[layer]}.{identifier(name)}"

    def scoped(self, key, batch=False):
        df = self.spark.table(self.table(key))
        for k,v in self.ids.items():
            if not batch or k != "run_id":
                df = df.where(F.col(k) == v)
        return df

    def write(self, df, key, batch=False):
        ids = {k:v for k,v in self.ids.items() if not batch or k != "run_id"}
        for k,v in ids.items():
            df = df.withColumn(k, F.lit(v))
        predicate = " AND ".join(f"{k} = '{v}'" for k,v in ids.items())
        table = self.table(key)
        if self.spark.catalog.tableExists(table):
            df = df.select(*self.spark.table(table).columns)
        writer = df.write.format("delta").mode("overwrite").option("replaceWhere", predicate)
        if key.startswith("silver.validated_"):
            writer = writer.option("mergeSchema","true")
        writer.saveAsTable(table)


def execute_task(spark, dbutils, key, operation):
    """Persist timings for each manual or orchestrated task attempt."""
    ctx = Context(spark, dbutils)
    attempt = int(widget(dbutils, "attempt", "1"))
    if attempt < 1:
        raise ValueError("Expected a positive attempt number")
    start = datetime.now(timezone.utc)
    state = "failed"
    try:
        operation(ctx)
        state = "succeeded"
    finally:
        end = datetime.now(timezone.utc)
        table = ctx.table("gold.pipeline_metrics")
        row = dict(ctx.ids, task_key=key, attempt=attempt, state=state, started_at=start,
                   ended_at=end, duration_ms=int((end-start).total_seconds()*1000))
        predicate = f"run_id = '{ctx.ids['run_id']}' AND task_key = '{identifier(key)}' AND attempt = {attempt}"
        metrics = spark.createDataFrame([row],spark.table(table).schema)
        metrics.write.format("delta").mode("overwrite").option("replaceWhere",predicate).saveAsTable(table)


def setup_tables(ctx):
    for schema in ctx.schemas.values():
        ctx.spark.sql(f"CREATE SCHEMA IF NOT EXISTS {ctx.catalog}.{schema}")
    ctx.spark.sql(f"CREATE VOLUME IF NOT EXISTS {ctx.catalog}.{ctx.schemas['bronze']}.{ctx.volume}")
    schemas = json.loads((Path(__file__).resolve().parents[1] / "sql/schemas.json").read_text())
    for key, columns in schemas.items():
        ctx.spark.sql(f"CREATE TABLE IF NOT EXISTS {ctx.table(key)} ({columns}) USING DELTA")
