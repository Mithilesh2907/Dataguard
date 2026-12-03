"""Pure comparisons. No workspace or Spark session needed."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from comparisons import compare_profiles, histogram_psi, schema_changes

POLICY=dict(relative_change=.25,percentage_points=10,min_sample=30,psi=.25)


def field(name,dtype="string",nullable=True):
    return dict(name=name,type=dtype,nullable=nullable)


def struct(*fields):
    return dict(type="struct",fields=list(fields))


def test_nested_schema_and_rename_suggestion():
    before=struct(field("customer",struct(field("name"),field("age","integer"))))
    after=struct(field("customer",struct(field("alias"),field("age","double",False))))
    events=schema_changes(before,after)
    assert {e["change_kind"] for e in events}=={"removed","added","type_changed","nullability_changed","rename_candidate"}
    assert all(e["breaking"] for e in events if e["change_kind"] in {"removed","type_changed","nullability_changed"})
    assert not next(e for e in events if e["change_kind"]=="rename_candidate")["breaking"]


def test_additions_and_ambiguous_renames():
    old=struct(field("a"))
    new=struct(field("b"),field("c"))
    assert "rename_candidate" not in {e["change_kind"] for e in schema_changes(old,new)}
    assert schema_changes(old,old)==[]
    assert schema_changes(old,struct(field("a"),field("b")))[0]["breaking"] is False


def test_histograms_share_a_baseline_and_handle_constant_values():
    bins=[dict(lower=0.,upper=1.,count=50),dict(lower=1.,upper=2.,count=50)]
    assert histogram_psi(bins,bins)==pytest.approx(0)
    assert histogram_psi(bins,[dict(lower=10.,upper=10.,count=100)])>.25
    assert histogram_psi([],bins) is None


def test_sample_floor_and_threshold_equality():
    old=dict(data_type="string",null_pct=0.,null_count=0,mean=None,stddev=None,
             distribution=[],frequent_values=[dict(value="a",count=5)])
    new=dict(old,null_pct=50.,null_count=1)
    rows=compare_profiles({"a":old},{"a":new},5,2,POLICY)
    by_metric={r["metric"]:r for r in rows}
    assert by_metric["row_count"]["outcome"]=="drift"
    assert by_metric["null_percentage"]["outcome"]=="insufficient"
    assert by_metric["category_share_change"]["outcome"]=="insufficient"
    assert compare_profiles({}, {}, 100,125,POLICY)[0]["outcome"]=="stable"


def test_numeric_changes_use_non_null_sample():
    old=dict(data_type="double",null_pct=10.,null_count=10,mean=10.,stddev=1.,
             distribution=[dict(lower=1.,upper=15.,count=90)],frequent_values=[])
    new=dict(old,mean=20.,stddev=2.,null_pct=25.,null_count=25)
    rows=compare_profiles({"n":old},{"n":new},100,100,POLICY)
    flagged={r["metric"] for r in rows if r["outcome"]=="drift"}
    assert flagged=={"mean","stddev","null_percentage"}
