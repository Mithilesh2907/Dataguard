"""Run on a Python environment with PySpark 3.5+ and pytest."""
import sys
from pathlib import Path

import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "src"))
from rules import PARAMS, validate_config
from reports import pct


def test_operator_count():
    assert len(PARAMS) == 18


@pytest.mark.parametrize("valid,total,expected",[(0,0,None),(2,5,40),(5,5,100)])
def test_quality(valid,total,expected):
    assert pct(valid,total) == expected


@pytest.mark.parametrize("params",[{"min":5,"max":3},{"min":"0","max":100},{"min":0}])
def test_reject_invalid_range(params):
    with pytest.raises(ValueError):
        validate_config(dict(rule_type="range",parameters=params,severity="error",target_columns=["age"]),["age"])
