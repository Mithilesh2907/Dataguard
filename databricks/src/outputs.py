from uuid import UUID
from pyspark.sql import functions as F, types as T
from bronze import records


def split(ctx):
    df, schema = records(ctx)
    evaluated = ctx.scoped("quarantine.evaluations")
    rejected = F.coalesce(F.col("highest_severity").isin("critical","error"),F.lit(False))
    bad = evaluated.where(rejected).withColumn("detected_at",F.current_timestamp()).withColumn(
        "resolution_status",F.lit("open")).withColumn("remediation_event_ids",F.array().cast("array<string>"))
    if ctx.manifest.get("remediation"):
        from remediation import audit
        history = audit(ctx,evaluated)
        originals = ctx.scoped("bronze.records",batch=True).where("entry_kind='record'").select(
            "record_id","original_json","malformed_text")
        bad = bad.drop("original_json","malformed_text").join(originals,"record_id").join(history,"record_id","left")
        bad = bad.withColumn("remediation_event_ids",F.coalesce("history_ids","remediation_event_ids")).drop("history_ids")
    ctx.write(bad,"quarantine.records")
    good = df.join(evaluated.where(~rejected).select("record_id","failures"),"record_id")
    conversions = {r["target_columns"][0]:r["parameters"]["type"] for r in ctx.manifest["rules"]
                   if r.get("enabled",True) and r["rule_type"]=="expected_type" and r["severity"] in ("error","critical")}
    fields = []
    for field in schema:
        c = F.col("values").getField(field.name)
        if field.name in conversions:
            c = c.cast(conversions[field.name])
        elif isinstance(field.dataType,T.StringType):
            c = F.trim(c)
        fields.append(c.alias(field.name))
    silver = good.select("record_id",F.struct(*fields).alias("values"),F.col("failures").alias("notices"),
                         F.current_timestamp().alias("processed_at"))
    ctx.write(silver,"silver.validated_"+UUID(ctx.ids["dataset_id"]).hex)
