from pyspark.sql import functions as F, types as T
from bronze import records


def report(ctx, key, rows):
    schema = T.StructType([f for f in ctx.spark.table(ctx.table(key)).schema if f.name not in ctx.ids])
    ctx.write(ctx.spark.createDataFrame(rows,schema),key)


def pct(part,total):
    return 100.0 * part / total if total else None


def profile(ctx):
    df,schema = records(ctx)
    total = df.count()
    results = []
    for field in schema:
        c = F.col("values").getField(field.name)
        numeric = isinstance(field.dataType,T.NumericType)
        string = isinstance(field.dataType,T.StringType)
        nested = isinstance(field.dataType,(T.ArrayType,T.MapType,T.StructType))
        vals = df.select((F.to_json(c) if nested else c).alias("v"))
        v = F.col("v")
        freq = vals.where(v.isNotNull()).groupBy("v").count()
        top = freq.orderBy(F.desc("count"),v).limit(10).collect()
        metrics = [F.count(v).alias("present"),F.approx_count_distinct(v).alias("distinct"),
                   F.min(v).alias("lo"),F.max(v).alias("hi")]
        if numeric:
            metrics += [F.avg(v).alias("mean"),F.stddev_samp(v).alias("sd")]
        if string:
            length = F.length(v)
            metrics += [F.min(length).alias("short"),F.max(length).alias("long"),F.avg(length).alias("avg"),
                        F.count(F.when(length==0,1)).alias("empty")]
        a = vals.agg(*metrics).first().asDict()
        hist = []
        if numeric and a["lo"] is not None:
            lo,hi = float(a["lo"]),float(a["hi"])
            width = (hi-lo)/10
            bucket = F.least(F.lit(9),F.floor((v-lo)/width)) if width else F.lit(0)
            for row in vals.where(v.isNotNull()).groupBy(bucket.alias("bin")).count().orderBy("bin").collect():
                hist.append((lo+width*row.bin,min(hi,lo+width*(row.bin+1)),row["count"]))
        missing = total-a["present"]
        results.append(dict(column_name=field.name,data_type=field.dataType.simpleString(),null_count=missing,
            null_pct=pct(missing,total),distinct_estimate=a["distinct"],unique_count=freq.where("count = 1").count(),
            empty_count=a.get("empty"),minimum=str(a["lo"]) if a["lo"] is not None else None,
            maximum=str(a["hi"]) if a["hi"] is not None else None,mean=float(a["mean"]) if a.get("mean") is not None else None,
            stddev=a.get("sd"),min_length=a.get("short"),max_length=a.get("long"),avg_length=a.get("avg"),
            frequent_values=[(str(x.v),x["count"]) for x in top],distribution=hist))
    report(ctx,"gold.column_profiles",results)


def gold(ctx):
    df = ctx.scoped("quarantine.evaluations")
    total = df.count()
    invalid = ctx.scoped("quarantine.records").count()
    rules = [r for r in ctx.manifest["rules"] if r.get("enabled",True)]
    failures = df.select("record_id",F.explode("failures").alias("f"))
    grouped = failures.groupBy("f.rule_id","f.severity").count().collect()
    counts = {row.rule_id:row["count"] for row in grouped}
    now = ctx.spark.sql("SELECT current_timestamp() AS ts").first().ts
    report(ctx,"gold.rule_results",[dict(rule_id=r["id"],severity=r["severity"],evaluated_records=total,
           failed_records=counts.get(r["id"],0),evaluated_at=now) for r in rules+[{"id":"parser","severity":"critical"}]])
    profiles = ctx.scoped("gold.column_profiles").agg(F.count("*"),F.sum("null_count")).first()
    columns,missing = profiles[0],profiles[1] or 0
    distinct = df.select("original_json").distinct().count()
    consistency_rules = [r["id"] for r in rules if r["rule_type"] in ("column_comparison","referential_integrity")]
    inconsistent = failures.where(F.col("f.rule_id").isin(consistency_rules)).select("record_id").distinct().count() if consistency_rules else 0
    marker = ctx.scoped("bronze.records",batch=True).where("entry_kind='batch'").first()
    score = pct(total-invalid,total)
    report(ctx,"gold.dataset_quality",[dict(total_records=total,valid_records=total-invalid,invalid_records=invalid,
        duplicate_records=total-distinct,total_columns=columns,missing_values=missing,size_bytes=ctx.manifest["size_bytes"],
        info_violations=sum(x["count"] for x in grouped if x.severity=="info"),
        warning_violations=sum(x["count"] for x in grouped if x.severity=="warning"),quality_score=score,
        completeness=pct(total*columns-missing,total*columns),validity=score,uniqueness=pct(distinct,total),
        consistency=pct(total-inconsistent,total) if consistency_rules else None,freshness=None,
        ingested_at=marker.ingested_at,processed_at=now)])
