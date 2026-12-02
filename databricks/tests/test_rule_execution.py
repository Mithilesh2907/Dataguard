"""Local Spark integration cases for manual execution with Spark 3.5+ and Java."""
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "src"))
from pyspark.sql import SparkSession, functions as F
import rules


@pytest.fixture(scope="module")
def spark():
    session = SparkSession.builder.master("local[1]").appName("dataguard-tests").getOrCreate()
    yield session
    session.stop()


@pytest.mark.parametrize("kind,targets,params,failed", [
    ("not_null",["a"],{},[3]), ("not_empty",["a"],{},[3]),
    ("unique",["a"],{},[1,2]), ("range",["a"],{"min":3,"max":5},[1,2]),
    ("minimum",["a"],{"min":3},[1,2]), ("maximum",["a"],{"max":1},[1,2]),
    ("allowed_values",["a"],{"values":["2"]},[]), ("disallowed_values",["a"],{"values":["2"]},[1,2]),
    ("regex",["a"],{"pattern":"^[a-z]+$"},[1,2]), ("email",["a"],{},[1,2]),
    ("date_format",["a"],{"format":"yyyy-MM-dd"},[1,2]), ("min_length",["a"],{"length":2},[1,2]),
    ("max_length",["a"],{"length":1},[]), ("expected_type",["a"],{"type":"int"},[]),
    ("column_comparison",["a","b"],{"operator":"eq"},[1,2]),
    ("required_column",["missing"],{},[1,2,3]), ("duplicate_record",[],{},[1,2]),
    ("referential_integrity",["a"],{"dataset_id":str(UUID(int=1)),"run_id":str(UUID(int=2)),
     "batch_id":str(UUID(int=3)),"column":"a"},[1,2]),
])
def test_row_failures(spark,monkeypatch,kind,targets,params,failed):
    data = spark.createDataFrame([(1,"2","3"),(2,"2","3"),(3,None,None)],"record_id int,a string,b string")
    values = F.struct("a","b")
    df = data.select("record_id",values.alias("values"),F.to_json(values).alias("original_json"),
                     F.lit(None).cast("string").alias("malformed_text"),F.lit(None).cast("string").alias("parse_error"))
    monkeypatch.setattr(rules,"records",lambda ctx:(df,df.schema["values"].dataType))
    ref = spark.range(1).select(F.struct(F.lit("9").alias("a")).alias("values"),
          *[F.lit(str(UUID(int=i))).alias(key) for i,key in enumerate(("dataset_id","run_id","batch_id"),1)])
    ref.createOrReplaceTempView("rule_reference")
    outputs = {}
    rule = dict(id=str(UUID(int=4)),rule_type=kind,target_columns=targets,parameters=params,severity="error")
    ctx = SimpleNamespace(spark=spark,manifest={"rules":[rule]},table=lambda key:"rule_reference",
                          write=lambda frame,key:outputs.update({key:frame}))
    rules.evaluate(ctx)
    actual = outputs["quarantine.evaluations"].where("size(failures)>0").select("record_id").collect()
    assert sorted(r.record_id for r in actual) == failed
