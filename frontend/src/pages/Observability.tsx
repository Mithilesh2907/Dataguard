import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Background,
  Controls,
  MarkerType,
  Position,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api, pathWith, useRead } from "../api/client";
import {
  Action,
  Badge,
  DataGrid,
  Empty,
  Grid,
  Heading,
  Paged,
  SourceScope,
  State,
  str,
  useWorkspace,
} from "../components/workspace";
import type { Row } from "../types/workspace";

type History = {
  run_id: string;
  version_number: number;
  source_name: string;
  status: string;
  baseline: { run_id: string; batch_id: string } | null;
};
type Mode = "schema" | "drift" | "freshness" | "lineage";
const labels: Record<Mode, string> = {
  schema: "Schema history",
  drift: "Data drift",
  freshness: "Data freshness",
  lineage: "Data lineage",
};
const kinds = [
  "pipeline_failure",
  "critical_validation",
  "low_quality",
  "schema_change",
  "data_drift",
  "stale",
];
type Policy = {
  interval_minutes: number | null;
  quality_floor: number;
  enabled_kinds: string[];
  drift: {
    min_sample: number;
    relative_change: number;
    percentage_points: number;
    psi: number;
  };
};
type Freshness = {
  status: string;
  interval_minutes: number | null;
  last_successful_ingestion: string | null;
  next_expected_at: string | null;
  checked_at: string;
};
type Graph = {
  run_id: string | null;
  run_status: string | null;
  nodes: {
    id: string;
    label: string;
    detail: string;
    level: number;
    state: string;
  }[];
  edges: { source: string; target: string }[];
};

function PolicyEditor({ id }: { id: string }) {
  const path = pathWith("/alerts/configurations", { dataset_id: id }),
    q = useRead<Policy>(path);
  return (
    <details className="panel">
      <summary>Monitoring thresholds and notifications</summary>
      <State query={q}>
        {(p) => (
          <Action
            key={JSON.stringify(p)}
            label="Save monitoring settings"
            submit={async (f) => {
              const interval = str(f, "interval");
              await api(path, "PUT", {
                interval_minutes: interval ? Number(interval) : null,
                quality_floor: Number(str(f, "quality")),
                enabled_kinds: f.getAll("kinds"),
                drift: {
                  min_sample: Number(str(f, "min_sample")),
                  relative_change: Number(str(f, "relative_change")),
                  percentage_points: Number(str(f, "percentage_points")),
                  psi: Number(str(f, "psi")),
                },
              });
            }}
          >
            <div className="filters">
              <label>
                Expected update interval (minutes)
                <input
                  type="number"
                  min={1}
                  max={525600}
                  name="interval"
                  defaultValue={p.interval_minutes ?? ""}
                  placeholder="Unconfigured"
                />
              </label>
              <label>
                Quality alert below (%)
                <input
                  required
                  type="number"
                  min={0}
                  max={100}
                  step="any"
                  name="quality"
                  defaultValue={p.quality_floor}
                />
              </label>
            </div>
            <div className="filters">
              {Object.entries({
                min_sample: "Minimum sample per version",
                relative_change: "Relative change (fraction)",
                percentage_points: "Percentage-point change",
                psi: "Histogram PSI",
              }).map(([k, label]) => (
                <label key={k}>
                  {label}
                  <input
                    required
                    type="number"
                    min={k === "min_sample" ? 1 : 0}
                    max={k === "min_sample" ? 1000000 : 100}
                    step={k === "min_sample" ? 1 : "any"}
                    name={k}
                    defaultValue={p.drift[k as keyof Policy["drift"]]}
                  />
                </label>
              ))}
            </div>
            <h3>Notify me about</h3>
            <div className="filters">
              {kinds.map((k) => (
                <label className="inline" key={k}>
                  <input
                    type="checkbox"
                    name="kinds"
                    value={k}
                    defaultChecked={p.enabled_kinds.includes(k)}
                  />
                  {k.replaceAll("_", " ")}
                </label>
              ))}
            </div>
          </Action>
        )}
      </State>
    </details>
  );
}

function Lineage({ id, run }: { id: string; run?: string }) {
  const q = useRead<Graph>(
    pathWith("/lineage", { dataset_id: id, run_id: run }),
  );
  return (
    <State query={q}>
      {(graph) => {
        const counts: Record<number, number> = {};
        const nodes = graph.nodes.map((n) => {
          const row = counts[n.level] ?? 0;
          counts[n.level] = row + 1;
          return {
            id: n.id,
            data: { label: n.label },
            position: { x: n.level * 195, y: row * 85 },
            type:
              n.level === 0 ? "input" : n.id === "gold" ? "output" : "default",
            sourcePosition: Position.Right,
            targetPosition: Position.Left,
          };
        });
        return (
          <>
            <h2>Application-generated lineage</h2>
            {graph.run_id && (
              <p>
                <Link to={"/runs/" + graph.run_id}>Run {graph.run_id}</Link> ·{" "}
                {graph.run_status}
              </p>
            )}
            <div className="taskgraph" aria-label="Application lineage graph">
              <ReactFlow
                key={graph.run_id ?? id}
                nodes={nodes}
                edges={graph.edges.map((e) => ({
                  ...e,
                  id: e.source + "-" + e.target,
                  markerEnd: { type: MarkerType.ArrowClosed },
                }))}
                nodesDraggable={false}
                nodesConnectable={false}
                elementsSelectable={false}
                fitView
                zoomOnScroll={false}
              >
                <Background />
                <Controls showInteractive={false} />
              </ReactFlow>
            </div>
            <Grid
              columns={["Object", "Evidence", "State"]}
              rows={graph.nodes.map((n) => [
                n.label,
                n.detail,
                <Badge value={n.state} />,
              ])}
            />
          </>
        );
      }}
    </State>
  );
}

function Fresh({ id }: { id: string }) {
  const q = useRead<Freshness>("/datasets/" + id + "/freshness");
  return (
    <>
      <section className="panel">
        <div className="sectionhead">
          <h2>Current freshness</h2>
          <button disabled={q.isFetching} onClick={() => void q.refetch()}>
            Check now
          </button>
        </div>
        <State query={q}>
          {(f) => (
            <>
              <Badge value={f.status} />
              <dl className="facts">
                {Object.entries({
                  "Expected interval": f.interval_minutes
                    ? f.interval_minutes + " min"
                    : "Unconfigured",
                  "Last successful ingestion (UTC)":
                    f.last_successful_ingestion,
                  "Next expected update (UTC)": f.next_expected_at,
                  "Checked (UTC)": f.checked_at,
                }).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v ?? "—"}</dd>
                  </div>
                ))}
              </dl>
            </>
          )}
        </State>
      </section>
      <PolicyEditor id={id} />
    </>
  );
}

function HistoryView({ mode, id }: { mode: Mode; id: string }) {
  const [choice, select] = useState<History | null>(null);
  const run = choice?.run_id;
  return (
    <>
      {mode === "freshness" && <Fresh id={id} />}
      <section className="panel">
        <h2>Execution history</h2>
        <Paged<History> path={"/datasets/" + id + "/schema-history"}>
          {(p) => (
            <Grid
              columns={["Publication", "Source", "Run", "State", "Baseline"]}
              rows={p.items.map((h) => [
                <button
                  onClick={() => select(h)}
                  aria-pressed={run === h.run_id}
                >
                  Version {h.version_number}
                </button>,
                h.source_name,
                <Link to={"/runs/" + h.run_id}>{h.run_id.slice(0, 8)}</Link>,
                <Badge value={h.status} />,
                h.baseline
                  ? h.baseline.run_id.slice(0, 8)
                  : "No recorded baseline",
              ])}
            />
          )}
        </Paged>
      </section>
      <section className="panel">
        <div className="sectionhead">
          <h2>
            {choice
              ? "Version " + choice.version_number + " · " + run?.slice(0, 8)
              : mode === "lineage"
                ? "Latest execution"
                : "Latest publication"}
          </h2>
          {choice && <button onClick={() => select(null)}>Use latest</button>}
        </div>
        {mode === "lineage" ? (
          <Lineage id={id} run={run} />
        ) : mode === "schema" ? (
          <>
            <h3>Snapshot</h3>
            <Paged<Row>
              path={"/datasets/" + id + "/schema"}
              params={{ run_id: run }}
            >
              {(p) => (
                <DataGrid
                  items={p.items.flatMap(
                    (r) => JSON.parse(String(r.schema_json)).fields as Row[],
                  )}
                  fields={["name", "type", "nullable"]}
                />
              )}
            </Paged>
            <h3>Changes against baseline</h3>
            <Paged<Row>
              path={"/datasets/" + id + "/schema_events"}
              params={{ run_id: run }}
            >
              {(p) => (
                <Grid
                  columns={[
                    "Change",
                    "Field path",
                    "Previous",
                    "Current",
                    "Impact",
                  ]}
                  rows={p.items.map((e) => [
                    String(e.change_kind),
                    String(e.column_path),
                    String(e.previous_type ?? "—"),
                    String(e.current_type ?? "—"),
                    <Badge value={e.breaking ? "critical" : "info"} />,
                  ])}
                />
              )}
            </Paged>
          </>
        ) : choice && choice.status !== "succeeded" ? (
          <Empty>
            Select a successful publication to inspect these observations.
          </Empty>
        ) : (
          <Paged<Row>
            path={
              "/datasets/" +
              id +
              "/" +
              (mode === "drift" ? "drift" : "freshness_checks")
            }
            params={{ run_id: run }}
          >
            {(p) =>
              p.items.length ? (
                <DataGrid
                  items={p.items}
                  fields={
                    mode === "drift"
                      ? [
                          "metric",
                          "column_name",
                          "previous_value",
                          "current_value",
                          "threshold",
                          "sample_size",
                          "outcome",
                          "details_json",
                          "previous_run_id",
                        ]
                      : [
                          "checked_at",
                          "last_successful_ingestion",
                          "next_expected_at",
                          "interval_minutes",
                          "status",
                        ]
                  }
                />
              ) : (
                <Empty>
                  {mode === "drift"
                    ? "No comparisons recorded. Comparisons begin with a published baseline version."
                    : "No freshness observations recorded for this run."}
                </Empty>
              )
            }
          </Paged>
        )}
      </section>
      {mode === "drift" && <PolicyEditor id={id} />}
    </>
  );
}

export function ObservationPage({ mode }: { mode: Mode }) {
  return (
    <>
      <Heading title={labels[mode]} />
      <SourceScope>
        {(id) => <HistoryView key={mode + id} mode={mode} id={id} />}
      </SourceScope>
    </>
  );
}

type AlertItem = {
  id: string;
  dataset_id: string;
  kind: string;
  severity: string;
  message: string;
  created_at: string;
  acknowledged_at: string | null;
};
export function Alerts() {
  const [status, setStatus] = useState("open"),
    [severity, setSeverity] = useState(""),
    [kind, setKind] = useState("");
  const ctx = useWorkspace();
  return (
    <>
      <Heading title="Alerts" />
      <section className="panel">
        <div className="filters">
          <label>
            Status
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              {["open", "acknowledged", "all"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            Severity
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
            >
              <option value="">All</option>
              {["critical", "error", "warning", "info"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            Alert kind
            <select value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">All</option>
              {kinds.map((v) => (
                <option key={v} value={v}>
                  {v.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          </label>
        </div>
        <Action
          label="Refresh notifications"
          disabled={!ctx.connected}
          submit={async () => {
            await api("/alerts/sync", "POST");
          }}
        />
        <Paged<AlertItem> path="/alerts" params={{ status, kind, severity }}>
          {(p) => (
            <Grid
              columns={[
                "Message",
                "Severity",
                "Dataset",
                "Created",
                "Acknowledgement",
              ]}
              rows={p.items.map((a) => [
                a.message,
                <Badge value={a.severity} />,
                <Link to={"/datasets/" + a.dataset_id}>
                  {a.dataset_id.slice(0, 8)}
                </Link>,
                a.created_at,
                a.acknowledged_at ? (
                  a.acknowledged_at
                ) : (
                  <Action
                    label="Acknowledge"
                    submit={async () => {
                      await api("/alerts/" + a.id, "PATCH", {
                        acknowledged: true,
                      });
                    }}
                  />
                ),
              ])}
            />
          )}
        </Paged>
      </section>
      <h2>Dataset notification settings</h2>
      <SourceScope>{(id) => <PolicyEditor id={id} />}</SourceScope>
    </>
  );
}
