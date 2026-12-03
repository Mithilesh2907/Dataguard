import hashlib
import json
from datetime import timedelta
from pyspark.sql import functions as F
from comparisons import schema_changes, compare_profiles
from reports import report

DEFAULTS = dict(relative_change=0.25,percentage_points=10.0,psi=0.25,min_sample=30)


def prior(ctx,table,baseline,batch=False):
    df=ctx.spark.table(ctx.table(table)).where(F.col("dataset_id")==ctx.ids["dataset_id"])
    for key in ("batch_id","version_id") if batch else ("batch_id","version_id","run_id"):
        df=df.where(F.col(key)==baseline[key])
    return df


def compare_schema(ctx):
    baseline=ctx.manifest.get("baseline")
    events=[]
    if baseline:
        old=prior(ctx,"bronze.schema_snapshots",baseline,True).select("schema_json").first()
        new=ctx.scoped("bronze.schema_snapshots",batch=True).select("schema_json").first()
        events=schema_changes(json.loads(old.schema_json),json.loads(new.schema_json))
        for e in events:
            e["previous_batch_id"]=baseline["batch_id"]
            e["event_id"]=hashlib.sha256(json.dumps(e,sort_keys=True).encode()).hexdigest()
    report(ctx,"gold.schema_events",events)
    if any(e["breaking"] for e in events):
        raise ValueError("Breaking schema change. Review schema history before publishing this version.")


def compare_data(ctx):
    baseline=ctx.manifest.get("baseline")
    rows=[]
    if baseline:
        def profiles(frame):
            return {r.column_name:r.asDict(recursive=True) for r in frame.toLocalIterator()}
        rows=compare_profiles(profiles(prior(ctx,"gold.column_profiles",baseline)),
            profiles(ctx.scoped("gold.column_profiles")),
            prior(ctx,"gold.dataset_quality",baseline).select("total_records").first()[0],
            ctx.scoped("gold.dataset_quality").select("total_records").first()[0],
            {**DEFAULTS,**ctx.manifest.get("monitoring",{}).get("drift",{})})
        for row in rows:
            row["previous_run_id"]=baseline["run_id"]
    report(ctx,"gold.data_drift",rows)


def freshness(ctx):
    marker=ctx.scoped("bronze.records",batch=True).where("entry_kind='batch'").select("ingested_at").first()
    now=ctx.spark.sql("SELECT current_timestamp()").first()[0]
    interval=ctx.manifest.get("monitoring",{}).get("interval_minutes")
    due=marker.ingested_at+timedelta(minutes=interval) if interval else None
    status="unconfigured" if due is None else "stale" if now>due else "fresh"
    report(ctx,"gold.freshness_checks",[dict(check_id=ctx.ids["run_id"],checked_at=now,
        last_successful_ingestion=marker.ingested_at,interval_minutes=interval,next_expected_at=due,status=status)])
    # One scoped UPDATE avoids overwriting a table from its own read plan.
    score="NULL" if due is None else "0.0" if status=="stale" else "100.0"
    ctx.spark.sql(f"UPDATE {ctx.table('gold.dataset_quality')} SET freshness={score} WHERE run_id='{ctx.ids['run_id']}'")
