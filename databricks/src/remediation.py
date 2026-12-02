"""Read immutable Volume correction payloads, scoped to the current dataset."""
from uuid import UUID

from pyspark.sql import Window, functions as F


def changes(ctx):
    events = ctx.manifest.get("remediation",[])
    entries, paths = [], []
    for position,event in enumerate(events):
        event_id = str(UUID(event["id"]))
        action = event["action"]
        if action not in ("correct","exclude","resolve_duplicate"):
            raise ValueError("Unknown remediation action")
        if action=="correct":
            path = f"{ctx.root}/remediation/{event_id}.json"
            if path!=event["payload_path"]:
                raise ValueError("Correction path mismatch")
            paths.append(path)
        entries.append((position,event_id,str(UUID(event["record_id"])),action,event["source_run_id"],
                        event["actor_id"],event["proposed_at"]))
    schema = "position int,event_id string,record_id string,action string,source_run_id string,actor_id string,proposed_at string"
    df = ctx.spark.createDataFrame(entries,schema)
    if not paths:
        return df.withColumn("replacement",F.lit(None).cast("string"))
    files = ctx.spark.read.option("wholetext",True).text(paths).select(
        F.regexp_extract("_metadata.file_name",r"^([a-f0-9-]+)\.json$",1).alias("event_id"),
        F.col("value").alias("replacement"))
    return df.join(files,"event_id","left")


def candidates(ctx,frame,schema):
    if not ctx.manifest.get("remediation"):
        return frame
    order = Window.partitionBy("record_id").orderBy(F.desc("position"))
    latest = changes(ctx).withColumn("rank",F.row_number().over(order)).where("rank = 1")
    joined = frame.join(latest.select("record_id","action","replacement"),"record_id","left")
    result = joined.where("action IS NULL OR action = 'correct'")
    for key in ("malformed_text","parse_error"):
        result = result.withColumn(key,F.when(F.col("action").isNull(),F.col(key)))
    return result.withColumn("original_json",F.coalesce("replacement","original_json")).drop("action","replacement")


def audit(ctx,evaluated):
    events = changes(ctx)
    order = Window.partitionBy("record_id").orderBy(F.desc("position"))
    history = events.withColumn("rank",F.row_number().over(order)).join(
        evaluated.select("record_id","highest_severity"),"record_id","left")
    outcome = (F.when(F.col("rank")>1,F.lit("superseded"))
               .when(F.col("action")!="correct",F.lit("excluded"))
               .when(F.col("highest_severity").isin("error","critical"),F.lit("rejected"))
               .otherwise(F.lit("validated")))
    history = history.select("event_id","source_run_id","record_id","actor_id","action",
        F.col("replacement").alias("correction_json"),F.to_timestamp("proposed_at").alias("proposed_at"),
        F.lit(ctx.ids["run_id"]).alias("revalidation_run_id"),outcome.alias("outcome"))
    for key in ("dataset_id","version_id","batch_id"):
        history = history.withColumn(key,F.lit(ctx.ids[key]))
    table = ctx.table("quarantine.remediation_history")
    predicate = f"revalidation_run_id = '{ctx.ids['run_id']}'"
    history.select(*ctx.spark.table(table).columns).write.format("delta").mode("overwrite").option(
        "replaceWhere",predicate).saveAsTable(table)
    return events.groupBy("record_id").agg(F.sort_array(F.collect_list("event_id")).alias("history_ids"))
