import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, pathWith } from "../api/client";
import {
  Action,
  Badge,
  DataGrid,
  display,
  downloadReport,
  Grid,
  Heading,
  Paged,
  SourceScope,
  str,
  useWorkspace,
} from "../components/workspace";
import type { Row, Submission } from "../types/workspace";

function Remediate({ row, run }: { row: Row; run: string }) {
  const [action, setAction] = useState("correct"),
    ctx = useWorkspace(),
    nav = useNavigate();
  return (
    <details>
      <summary>Review record</summary>
      <p>Original values</p>
      <pre>{display(row.original_json ?? row.malformed_text)}</pre>
      <p>Rule failures</p>
      <pre>{display(row.failures)}</pre>
      <Action
        identity={run + String(row.record_id)}
        label="Submit for revalidation"
        disabled={!ctx.connected}
        confirm={
          action === "correct"
            ? undefined
            : "Exclude this record from the next evaluated population?"
        }
        submit={async (f, key) => {
          const body: Row = {
            source_run_id: run,
            record_id: row.record_id,
            action,
          };
          if (action === "correct") {
            let value: unknown;
            try {
              value = JSON.parse(str(f, "record"));
            } catch {
              throw new Error(
                "Enter a valid JSON object with every source field.",
              );
            }
            if (!value || Array.isArray(value) || typeof value !== "object")
              throw new Error("A complete JSON object is required.");
            body.corrected_values = value;
          }
          const r = await api<Submission>("/remediation", "POST", body, key);
          nav("/runs/" + r.run_id);
        }}
      >
        <label>
          Resolution
          <select value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="correct">Correct values</option>
            <option value="exclude">Exclude record</option>
            <option value="resolve_duplicate">
              Resolve duplicate by exclusion
            </option>
          </select>
        </label>
        {action === "correct" && (
          <label>
            Corrected record (JSON)
            <textarea
              name="record"
              required
              rows={5}
              defaultValue={String(row.original_json ?? "{}")}
            />
          </label>
        )}
      </Action>
    </details>
  );
}
function Rejections({ id }: { id: string }) {
  const [severity, setSeverity] = useState(""),
    [rule, setRule] = useState(""),
    [run, setRun] = useState("");
  return (
    <section className="panel">
      <div className="filters">
        <label>
          Highest severity
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
          >
            <option value="">All severities</option>
            <option>error</option>
            <option>critical</option>
          </select>
        </label>
        <label>
          Failed rule ID
          <input
            value={rule}
            onChange={(e) => setRule(e.target.value.trim())}
          />
        </label>
        <label>
          Published run ID (blank for latest)
          <input value={run} onChange={(e) => setRun(e.target.value.trim())} />
        </label>
      </div>
      <Paged<Row>
        path="/quarantine"
        params={{
          dataset_id: id,
          severity,
          rule_id: rule,
          run_id: run || undefined,
        }}
      >
        {(p) => (
          <>
            <Grid
              columns={["Record", "Severity", "Status", "Remediation"]}
              rows={p.items.map((r) => [
                <code>{String(r.record_id)}</code>,
                <Badge value={String(r.highest_severity)} />,
                String(r.resolution_status),
                <Remediate key={String(r.record_id)} row={r} run={p.run_id!} />,
              ])}
            />
            {p.run_id && (
              <details>
                <summary>Export records from this run</summary>
                <Download
                  id={id}
                  initialReport="quarantine"
                  initialRun={p.run_id}
                />
              </details>
            )}
            {p.run_id && (
              <details>
                <summary>Remediation events for this source run</summary>
                <Paged<Row>
                  path="/remediation"
                  params={{ source_run_id: p.run_id }}
                >
                  {(h) => (
                    <DataGrid
                      items={h.items}
                      fields={[
                        "record_id",
                        "action",
                        "created_at",
                        "revalidation_run_id",
                      ]}
                    />
                  )}
                </Paged>
              </details>
            )}
          </>
        )}
      </Paged>
    </section>
  );
}
export function Quarantine() {
  return (
    <>
      <Heading title="Quarantine explorer" />
      <SourceScope>{(id) => <Rejections id={id} />}</SourceScope>
    </>
  );
}
function Download({
  id,
  initialReport = "silver",
  initialRun = "",
}: {
  id: string;
  initialReport?: string;
  initialRun?: string;
}) {
  const [report, setReport] = useState(initialReport),
    ctx = useWorkspace();
  return (
    <section className="panel narrow">
      <h2>Download report</h2>
      <Action
        label="Download export"
        disabled={
          !["runs", "alerts", "lineage"].includes(report) && !ctx.connected
        }
        submit={async (f) => {
          const format = str(f, "format");
          const path = pathWith("/exports", {
            dataset_id: id,
            report,
            format,
            run_id: ["runs", "alerts"].includes(report)
              ? undefined
              : str(f, "run"),
            offset: Number(str(f, "offset")),
            limit: Number(str(f, "limit")),
          });
          await downloadReport(path, id + "-" + report + "." + format);
        }}
      >
        <label>
          Report
          <select value={report} onChange={(e) => setReport(e.target.value)}>
            {Object.entries({
              silver: "Cleaned dataset",
              quarantine: "Quarantined records",
              quality: "Dataset quality",
              profile: "Column profiles",
              violations: "Rule results",
              runs: "Pipeline history",
              schema: "Schema snapshot",
              schema_events: "Schema changes",
              drift: "Data drift comparisons",
              freshness_checks: "Freshness observations",
              task_metrics: "Pipeline task metrics",
              alerts: "Dataset alerts",
              lineage: "Application lineage",
              remediation_history: "Correction audit",
            }).map(([v, name]) => (
              <option key={v} value={v}>
                {name}
              </option>
            ))}
          </select>
        </label>
        {!["runs", "alerts"].includes(report) && (
          <label>
            Published run ID (blank for latest)
            <input name="run" key={initialRun} defaultValue={initialRun} />
          </label>
        )}
        <label>
          File format
          <select name="format">
            <option>csv</option>
            <option>json</option>
          </select>
        </label>
        <div className="filters">
          <label>
            Starting offset
            <input
              type="number"
              name="offset"
              defaultValue={0}
              min={0}
              required
            />
          </label>
          <label>
            Maximum rows
            <input
              type="number"
              name="limit"
              defaultValue={1000}
              min={1}
              max={5000}
              required
            />
          </label>
        </div>
      </Action>
    </section>
  );
}
export function Exports() {
  return (
    <>
      <Heading title="Exports" />
      <SourceScope>{(id) => <Download id={id} />}</SourceScope>
    </>
  );
}
