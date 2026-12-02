# Databricks notebook source
"""Manual integration assertions after notebooks 01–05 with the supplied manifest."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path.cwd().parent / "src"))
from runtime import Context
from bronze import ingest

ctx = Context(spark,dbutils)
before = ctx.scoped("bronze.records",batch=True)
ids = before.where("entry_kind='record'").select("record_id")
original = {r.record_id for r in ids.limit(6).collect()}
ingest(ctx)
after = ctx.scoped("bronze.records",batch=True)
assert after.count() == 6
assert {r.record_id for r in after.where("entry_kind='record'").take(5)} == original
summary = ctx.scoped("gold.dataset_quality").first()
assert (summary.total_records,summary.valid_records,summary.invalid_records,summary.quality_score) == (5,2,3,40)
assert summary.warning_violations == 2
assert summary.duplicate_records == 1
assert ctx.scoped("quarantine.records").where("size(failures) >= 2").count() == 1
