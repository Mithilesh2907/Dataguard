"""Rule compilation uses typed Spark columns and a closed operator vocabulary."""
import math
import operator
import re
from uuid import UUID
from pyspark.sql import Window, functions as F
from bronze import records
from runtime import identifier

PARAMS = {
    "not_null": (), "not_empty": (), "unique": (), "range": ("min","max"),
    "minimum": ("min",), "maximum": ("max",), "allowed_values": ("values",),
    "disallowed_values": ("values",), "regex": ("pattern",), "email": (),
    "date_format": ("format",), "min_length": ("length",), "max_length": ("length",),
    "expected_type": ("type",), "column_comparison": ("operator",),
    "required_column": (), "duplicate_record": (), "referential_integrity": ("dataset_id","run_id","batch_id","column"),
}
TYPES = {"string","bigint","int","double","boolean","date","timestamp"}
OPS = {"eq":operator.eq,"ne":operator.ne,"lt":operator.lt,"le":operator.le,"gt":operator.gt,"ge":operator.ge}
LEVELS = ["critical","error","warning","info"]


def problem(rule_id, severity, reason):
    return F.struct(F.lit(rule_id).alias("rule_id"),F.lit(severity).alias("severity"),F.lit(reason).alias("reason"))


def validate_config(r, names):
    kind, targets, p = r["rule_type"], r["target_columns"], r["parameters"]
    if kind not in PARAMS or set(p) != set(PARAMS[kind]) or r["severity"] not in LEVELS:
        raise ValueError("Invalid rule type, severity or parameter keys")
    count = 2 if kind == "column_comparison" else 0 if kind == "duplicate_record" else 1
    if len(targets) != count or any(n not in names for n in targets if kind != "required_column"):
        raise ValueError("Invalid target columns")
    for n in targets:
        identifier(n)
    for key in ("min","max"):
        if key in p and (type(p[key]) not in (int,float) or not math.isfinite(p[key])):
            raise ValueError("Expected a finite bound")
    if kind == "range" and p["min"] > p["max"]:
        raise ValueError("Reversed range")
    if "length" in p and (type(p["length"]) != int or p["length"] < 0):
        raise ValueError("Invalid length")
    if "values" in p and (not isinstance(p["values"],list) or not p["values"] or
                           any(type(v) not in (int,float,bool,str) for v in p["values"])):
        raise ValueError("Expected a nonempty scalar list")
    if kind == "expected_type" and p["type"] not in TYPES:
        raise ValueError("Unknown type")
    if kind == "column_comparison" and p["operator"] not in OPS:
        raise ValueError("Unknown comparison")
    if kind == "date_format" and p["format"] not in {"yyyy-MM-dd","dd/MM/yyyy","MM/dd/yyyy"}:
        raise ValueError("Unsupported date format")
    if kind == "regex":
        re.compile(p["pattern"])


def evaluate(ctx):
    df, schema = records(ctx)
    rules = [r for r in ctx.manifest["rules"] if r.get("enabled",True)]
    ids = [str(UUID(r["id"])) for r in rules]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate rule IDs")
    failures = [F.when(F.col("parse_error").isNotNull(), problem("parser","critical","Malformed source record"))]
    for i,r in enumerate(rules):
        validate_config(r,schema.fieldNames())
        kind,p,names = r["rule_type"],r["parameters"],r["target_columns"]
        name = names[0] if names else None
        c = F.col("values").getField(name) if name and name in schema.fieldNames() else F.lit(None)
        if kind == "referential_integrity":
            dataset = UUID(p["dataset_id"])
            ref = ctx.spark.table(ctx.table("silver.validated_" + dataset.hex)).where(
                (F.col("dataset_id")==str(dataset)) & (F.col("run_id")==str(UUID(p["run_id"]))) &
                (F.col("batch_id")==str(UUID(p["batch_id"]))))
            key = "reference_" + str(i)
            ref = ref.select(F.col("values").getField(identifier(p["column"])).alias(key)).distinct()
            df = df.join(ref,c == ref[key],"left")
            passed = F.col(key).isNotNull()
        elif kind == "required_column":
            passed = F.lit(name in schema.fieldNames())
        elif kind == "duplicate_record":
            passed = F.count("*").over(Window.partitionBy("original_json")) == 1
        elif kind == "unique":
            passed = F.count("*").over(Window.partitionBy(c)) == 1
        elif kind == "not_null":
            passed = c.isNotNull()
        elif kind == "not_empty":
            passed = F.length(F.trim(c.cast("string"))) > 0
        elif kind in {"range","minimum","maximum"}:
            number = F.expr(f"try_cast(values.`{name}` as double)")
            passed = number.isNotNull() & ~F.isnan(number)
            if "min" in p:
                passed = passed & (number >= p["min"])
            if "max" in p:
                passed = passed & (number <= p["max"])
        elif kind in {"allowed_values","disallowed_values"}:
            passed = c.cast("string").isin([str(v).lower() if isinstance(v,bool) else str(v) for v in p["values"]])
            if kind == "disallowed_values":
                passed = ~passed
        elif kind in {"regex","email"}:
            passed = c.rlike(p.get("pattern",r"^[^@\s]+@[^@\s]+\.[^@\s]+$"))
        elif kind == "date_format":
            parsed = F.try_to_timestamp(c,F.lit(p["format"]))
            passed = F.date_format(parsed,p["format"]) == c
        elif kind in {"min_length","max_length"}:
            length = F.length(c.cast("string"))
            passed = length >= p["length"] if kind == "min_length" else length <= p["length"]
        elif kind == "expected_type":
            passed = F.expr(f"try_cast(values.`{name}` as {p['type']})").isNotNull()
        else:
            other = F.col("values").getField(names[1])
            passed = other.isNull() | OPS[p["operator"]](c,other)
        if kind not in {"required_column","duplicate_record","not_null","not_empty"}:
            passed = c.isNull() | passed
        failures.append(F.when(~F.coalesce(passed,F.lit(False)),problem(r["id"],r["severity"],r.get("name",kind))))
    df = df.withColumn("failures",F.filter(F.array(*failures),lambda f:f.isNotNull()))
    levels = F.transform("failures",lambda f:f.severity)
    highest = F.coalesce(*[F.when(F.array_contains(levels,lvl),F.lit(lvl)) for lvl in LEVELS])
    ctx.write(df.select("record_id","original_json","malformed_text","failures",highest.alias("highest_severity")),
              "quarantine.evaluations")
