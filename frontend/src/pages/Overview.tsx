import { Link } from "react-router-dom";
import {
  AreaChart,
  Area,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, useRead } from "../api/client";
import {
  Action,
  Badge,
  date,
  Empty,
  Grid,
  Heading,
  State,
  str,
  useWorkspace,
} from "../components/workspace";
import type { Dashboard, Dataset, Preferences, Run } from "../types/workspace";

function DatasetName({ id }: { id: string }) {
  const q = useRead<Dataset>("/datasets/" + id);
  return <Link to={"/datasets/" + id}>{q.data?.name ?? id}</Link>;
}
export function RunTable({ runs }: { runs: Run[] }) {
  return (
    <Grid
      columns={["Run", "Dataset", "Status", "Created"]}
      rows={runs.map((r) => [
        <Link to={"/runs/" + r.id}>{r.id.slice(0, 8)}</Link>,
        <DatasetName id={r.dataset_id} />,
        <Badge value={r.status} />,
        date(r.created_at),
      ])}
    />
  );
}
export function Overview() {
  const query = useRead<Dashboard>("/dashboard");
  return (
    <>
      <Heading title="Overview">
        <Link className="button primary" to="/datasets">
          Manage sources
        </Link>
      </Heading>
      <State query={query}>
        {(d) => (
          <>
            <div className="metrics">
              {Object.entries({
                "Registered datasets": d.registered_datasets,
                "Processed records": d.total_records,
                "Overall quality":
                  d.quality_score === null
                    ? "—"
                    : d.quality_score.toFixed(1) + "%",
                "Invalid records": d.invalid_records,
                  "Active alerts": d.active_alerts,
                "Pipeline success":
                  d.pipeline_success_rate === null
                    ? "—"
                    : d.pipeline_success_rate.toFixed(1) + "%",
              }).map(([label, value]) => (
                <div key={label}>
                  <small>{label}</small>
                  <strong>{value.toLocaleString()}</strong>
                </div>
              ))}
            </div>
            <section className="panel">
              <h2>Quality history</h2>
              {d.quality_trend.length ? (
                <div className="chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={d.quality_trend}>
                      <CartesianGrid strokeDasharray="3 4" vertical={false} />
                      <XAxis
                        dataKey="processed_at"
                        tickFormatter={(s) => new Date(s).toLocaleDateString()}
                      />
                      <YAxis domain={[0, 100]} unit="%" />
                      <Tooltip labelFormatter={(v) => date(String(v))} />
                      <Area
                        name="Quality (%)"
                        type="linear"
                        dataKey="quality_score"
                        stroke="#17715c"
                        fill="#79c3ad"
                        dot
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty>A successful validation run will appear here.</Empty>
              )}
              {!!d.quality_trend.length && (
                <details>
                  <summary>View chart data</summary>
                  <Grid
                    columns={["Published", "Run", "Quality"]}
                    rows={d.quality_trend.map((r) => [
                      date(r.processed_at),
                      <Link to={"/runs/" + r.run_id}>
                        {r.run_id.slice(0, 8)}
                      </Link>,
                      r.quality_score === null
                        ? "—"
                        : r.quality_score.toFixed(1) + "%",
                    ])}
                  />
                </details>
              )}
            </section>
            <section className="panel">
              <h2>Recent runs</h2>
              <RunTable runs={d.recent_runs} />
            </section>
            <section className="panel">
              <h2>Datasets requiring attention</h2>
              {d.datasets_requiring_attention.length ? (
                d.datasets_requiring_attention.map((id) => (
                  <p key={id}>
                    <DatasetName id={id} />
                  </p>
                ))
              ) : (
                <Empty>No published datasets with rejected records.</Empty>
              )}
            </section>
          </>
        )}
      </State>
    </>
  );
}

export function SettingsPage() {
  const q = useRead<Preferences>("/settings"),
    ctx = useWorkspace();
  return (
    <>
      <Heading title="Settings" />
      <State query={q}>
        {(p) => (
          <div className="twocol">
            <section className="panel">
              <h2>Workspace connection</h2>
              <p>
                <Badge value={ctx.connected ? "connected" : p.databricks} />
              </p>
              <p>
                Configure workspace credentials in the backend environment. See
                SETUP.md for the required fields.
              </p>
              <button disabled={ctx.checking} onClick={() => void ctx.check()}>
                {ctx.checking ? "Checking…" : "Check connection"}
              </button>
              <p>
                Interval scheduler ·{" "}
                {p.schedule_enabled ? "Enabled" : "Disabled"}
              </p>
            </section>
            <section className="panel">
              <h2>Table preferences</h2>
              <Action
                label="Save preferences"
                submit={async (f) => {
                  await api("/settings", "PATCH", {
                    page_size: Number(str(f, "size")),
                  });
                }}
              >
                <label>
                  Rows per page
                  <input
                    name="size"
                    type="number"
                    min={1}
                    max={200}
                    required
                    defaultValue={p.defaults.page_size}
                  />
                </label>
              </Action>
            </section>
          </div>
        )}
      </State>
    </>
  );
}
