import math
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str,Field(min_length=1,max_length=160)]
Identifier = Annotated[str,Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")]
Severity = Literal["critical","error","warning","info"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)


class Rule(Input):
    dataset_id: UUID
    name: Name
    description: str = Field("",max_length=2000)
    rule_type: str
    target_columns: list[Identifier] = Field(max_length=2)
    parameters: dict = Field(default_factory=dict)
    severity: Severity = "error"
    enabled: bool = True

    @model_validator(mode="after")
    def validate_parameters(self):
        kind,p = self.rule_type,self.parameters
        keys = {"range":["min","max"],"minimum":["min"],"maximum":["max"],"regex":["pattern"],
                "allowed_values":["values"],"disallowed_values":["values"],"date_format":["format"],
                "min_length":["length"],"max_length":["length"],"expected_type":["type"],
                "column_comparison":["operator"],"referential_integrity":["dataset_id","batch_id","run_id","column"],
                "not_null":[],"not_empty":[],"email":[],"unique":[],"required_column":[],"duplicate_record":[]}
        if kind not in keys or set(p)!=set(keys[kind]):
            raise ValueError("Invalid rule type or parameters")
        arity = 2 if kind=="column_comparison" else 0 if kind=="duplicate_record" else 1
        if len(self.target_columns)!=arity:
            raise ValueError("Invalid target count")
        for k in ("min","max"):
            if k in p and (type(p[k]) not in (float,int) or not math.isfinite(p[k])):
                raise ValueError("Expected finite numerical bound")
        if kind=="range" and p["min"]>p["max"]:
            raise ValueError("Invalid range")
        if "length" in p and (type(p["length"])!=int or p["length"]<0):
            raise ValueError("Invalid length")
        if "values" in p and (not isinstance(p["values"],list) or not 1<=len(p["values"])<=1000 or
                              any(type(x) not in (str,int,float,bool) for x in p["values"])):
            raise ValueError("Expected a bounded list of scalar values")
        choices = {"type":["string","bigint","int","double","boolean","date","timestamp"],
                   "operator":["eq","ne","lt","le","gt","ge"],"format":["yyyy-MM-dd","MM/dd/yyyy","dd/MM/yyyy"]}
        for key,values in choices.items():
            if key in p and p[key] not in values:
                raise ValueError("Unsupported rule parameter")
        if kind=="regex":
            if not isinstance(p["pattern"],str) or len(p["pattern"])>512:
                raise ValueError("Invalid regex")
            try:
                re.compile(p["pattern"])
            except re.error as exc:
                raise ValueError("Invalid regex") from exc
        if kind=="referential_integrity":
            for key in ("dataset_id","run_id","batch_id"):
                p[key] = str(UUID(str(p[key])))
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",str(p["column"])):
                raise ValueError("Invalid reference column")
        return self


class RunInput(Input):
    version_id: UUID


class DatasetEdit(Input):
    name: Name | None = None
    description: str | None = Field(None,max_length=2000)
    archive: bool | None = None
    confirm: bool = False


class PipelineInput(Input):
    dataset_id: UUID
    name: Name


class Correction(Input):
    source_run_id: UUID
    record_id: UUID
    action: Literal["correct","exclude","resolve_duplicate"]
    corrected_values: dict | None = None

    @model_validator(mode="after")
    def check_action(self):
        if (self.corrected_values is not None)!=(self.action=="correct"):
            raise ValueError("Supply a complete record only for correct")
        return self
