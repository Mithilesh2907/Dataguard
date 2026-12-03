import { useState } from "react";
import { api } from "../api/client";
import {
  Action,
  Badge,
  DataGrid,
  Grid,
  Heading,
  Paged,
  SourceScope,
  str,
} from "../components/workspace";
import type { Row, Rule } from "../types/workspace";

const operators: Record<string, string[]> = {
  not_null: [],
  not_empty: [],
  unique: [],
  range: ["min", "max"],
  minimum: ["min"],
  maximum: ["max"],
  allowed_values: ["values"],
  disallowed_values: ["values"],
  regex: ["pattern"],
  email: [],
  date_format: ["format"],
  min_length: ["length"],
  max_length: ["length"],
  expected_type: ["type"],
  column_comparison: ["operator"],
  required_column: [],
  duplicate_record: [],
  referential_integrity: ["dataset_id", "run_id", "batch_id", "column"],
};
const choices: Record<string, string[]> = {
  format: ["yyyy-MM-dd", "dd/MM/yyyy", "MM/dd/yyyy"],
  type: ["string", "bigint", "int", "double", "boolean", "date", "timestamp"],
  operator: ["eq", "ne", "lt", "le", "gt", "ge"],
};
const label = (v: string) => v.replaceAll("_", " ");

function Editor({
  id,
  rule,
  done,
}: {
  id: string;
  rule?: Rule;
  done: () => void;
}) {
  const [kind, setKind] = useState(rule?.rule_type ?? "not_null");
  return (
    <Action
      label={rule ? "Save rule" : "Create rule"}
      submit={async (f) => {
        const params: Row = {};
        for (const key of operators[kind]) {
          const v = str(f, "param_" + key);
          params[key] = ["min", "max", "length"].includes(key)
            ? Number(v)
            : key === "values"
              ? v
                  .split("\n")
                  .map((x) => x.trim())
                  .filter(Boolean)
              : v;
        }
        const targets = kind === "duplicate_record" ? [] : [str(f, "target")];
        if (kind === "column_comparison") targets.push(str(f, "other"));
        const data = {
          name: str(f, "name"),
          description: str(f, "description"),
          enabled: f.has("enabled"),
          severity: str(f, "severity"),
          rule_type: kind,
          target_columns: targets,
          parameters: params,
        };
        if (rule) await api("/rules/" + rule.id, "PATCH", data);
        else await api("/rules", "POST", { ...data, dataset_id: id });
        done();
      }}
    >
      <div className="filters">
        <label>
          Rule name
          <input
            name="name"
            defaultValue={rule?.name}
            required
            maxLength={160}
          />
        </label>
        <label>
          Severity
          <select name="severity" defaultValue={rule?.severity ?? "error"}>
            {["info", "warning", "error", "critical"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Description
        <input
          name="description"
          defaultValue={rule?.description}
          maxLength={2000}
        />
      </label>
      <label>
        Rule type
        <select value={kind} onChange={(e) => setKind(e.target.value)}>
          {Object.keys(operators).map((v) => (
            <option key={v} value={v}>
              {label(v)}
            </option>
          ))}
        </select>
      </label>
      {kind !== "duplicate_record" && (
        <label>
          Target column
          <input
            required
            name="target"
            defaultValue={rule?.target_columns[0]}
          />
        </label>
      )}
      {kind === "column_comparison" && (
        <label>
          Compare with column
          <input required name="other" defaultValue={rule?.target_columns[1]} />
        </label>
      )}
      <div key={kind}>
        {operators[kind].map((k) => {
          const val = rule?.rule_type === kind ? rule.parameters[k] : undefined;
          return (
            <label key={k}>
              {kind === "referential_integrity" ? "Reference " : ""}
              {label(k)}
              {k === "values" ? " (one per line)" : ""}
              {choices[k] ? (
                <select
                  name={"param_" + k}
                  defaultValue={String(val ?? choices[k][0])}
                >
                  {choices[k].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              ) : k === "values" ? (
                <textarea
                  name="param_values"
                  required
                  defaultValue={Array.isArray(val) ? val.join("\n") : ""}
                />
              ) : (
                <input
                  name={"param_" + k}
                  required
                  type={
                    ["min", "max", "length"].includes(k) ? "number" : "text"
                  }
                  step={k === "length" ? 1 : "any"}
                  min={k === "length" ? 0 : undefined}
                  defaultValue={String(val ?? "")}
                />
              )}
            </label>
          );
        })}
      </div>
      <label className="inline">
        <input
          name="enabled"
          type="checkbox"
          defaultChecked={rule?.enabled ?? true}
        />
        Enabled
      </label>
    </Action>
  );
}
function DatasetRules({ id }: { id: string }) {
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  return (
    <>
      <section className="panel">
        <div className="sectionhead">
          <h2>Configured rules</h2>
          <button onClick={() => setEditing("new")}>Add rule</button>
        </div>
        {editing && (
          <div className="editor">
            <h3>{editing === "new" ? "New rule" : "Edit rule"}</h3>
            <Editor
              key={editing === "new" ? editing : editing.id}
              id={id}
              rule={editing === "new" ? undefined : editing}
              done={() => setEditing(null)}
            />
            <button onClick={() => setEditing(null)}>Close editor</button>
          </div>
        )}
        <Paged<Rule> path="/rules" params={{ dataset_id: id }}>
          {(p) => (
            <Grid
              columns={[
                "Name",
                "Type",
                "Columns",
                "Severity",
                "State",
                "Actions",
              ]}
              rows={p.items.map((r) => [
                r.name,
                label(r.rule_type),
                r.target_columns.join(", "),
                <Badge value={r.severity} />,
                r.enabled ? "Enabled" : "Disabled",
                <div className="actions">
                  <button onClick={() => setEditing(r)}>Edit</button>
                  <Action
                    label={r.enabled ? "Disable" : "Enable"}
                    submit={async () => {
                      await api("/rules/" + r.id, "PATCH", {
                        enabled: !r.enabled,
                      });
                    }}
                  />
                  <Action
                    label="Delete"
                    confirm={"Delete rule " + r.name + "?"}
                    submit={async () => {
                      await api("/rules/" + r.id + "?confirm=true", "DELETE");
                    }}
                  />
                </div>,
              ])}
            />
          )}
        </Paged>
      </section>
      <section className="panel">
        <h2>Published rule results</h2>
        <Paged<Row> path={"/datasets/" + id + "/violations"}>
          {(p) => (
            <DataGrid
              items={p.items}
              fields={[
                "rule_id",
                "severity",
                "evaluated_records",
                "failed_records",
              ]}
            />
          )}
        </Paged>
      </section>
    </>
  );
}
export function Rules() {
  return (
    <>
      <Heading title="Validation rules" />
      <SourceScope>{(id) => <DatasetRules id={id} />}</SourceScope>
    </>
  );
}
