import { lazy, Suspense, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, useRead } from "../api/client";
import {
  Action,
  Badge,
  DataGrid,
  date,
  Empty,
  Grid,
  Heading,
  Paged,
  SourceScope,
  State,
  str,
  useWorkspace,
} from "../components/workspace";
import { RunTable } from "./Overview";
import type { Pipeline, Run, Submission, Version } from "../types/workspace";

const terminal = ["failed", "canceled", "skipped", "succeeded"];
const TaskGraph = lazy(() => import("../components/TaskGraph"));
function PipelineControls({ pipeline }: { pipeline: Pipeline }) {
  const [showGraph, setShowGraph] = useState(false);
  const ctx = useWorkspace(),
    nav = useNavigate(),
    details = useRead<Pipeline>("/pipelines/" + pipeline.id);
  return (
    <section className="panel">
      <div className="sectionhead">
        <h2>{pipeline.name}</h2>
        <small>Lakeflow job {pipeline.job_id}</small>
      </div>
      <State query={details}>
        {(d) => (
          <>
            <ol className="steps" aria-label="Task execution order">
              {d.tasks?.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ol>
            <button
              aria-expanded={showGraph}
              onClick={() => setShowGraph(!showGraph)}
            >
              {showGraph ? "Hide dependencies" : "View dependencies"}
            </button>
            {showGraph && d.tasks && (
              <Suspense fallback={<p role="status">Loading graph…</p>}>
                <TaskGraph tasks={d.tasks} />
              </Suspense>
            )}
          </>
        )}
      </State>
      <details>
        <summary>Configure pipeline</summary>
        <Action
          label="Save configuration"
          submit={async (f) => {
            const interval = str(f, "interval");
            await api("/pipelines/" + pipeline.id, "PATCH", {
              name: str(f, "name"),
              ...(ctx.schedule
                ? { interval_minutes: interval ? Number(interval) : null }
                : {}),
            });
          }}
        >
          <label>
            Name
            <input name="name" required defaultValue={pipeline.name} />
          </label>
          <label>
            Schedule interval in minutes (blank for manual)
            <input
              type="number"
              name="interval"
              disabled={!ctx.schedule}
              min={1}
              max={525600}
              defaultValue={pipeline.schedule?.interval_minutes}
            />
          </label>
        </Action>
      </details>
      <h3>Run a version</h3>
      <Paged<Version> path={"/datasets/" + pipeline.dataset_id + "/versions"}>
        {(p) => (
          <Grid
            columns={["Version", "Source", "Execution"]}
            rows={p.items.map((v) => [
              v.version_number,
              v.source_name,
              <Action
                identity={pipeline.id + v.id}
                disabled={!ctx.connected}
                label="Run pipeline"
                submit={async (_, key) => {
                  const r = await api<Submission>(
                    "/pipelines/" + pipeline.id + "/run",
                    "POST",
                    { version_id: v.id },
                    key,
                  );
                  nav("/runs/" + r.run_id);
                }}
              />,
            ])}
          />
        )}
      </Paged>
    </section>
  );
}

function SourcePipelines({ id }: { id: string }) {
  const [filter, setFilter] = useState("");
  return (
    <>
      <details className="panel">
        <summary>Create pipeline</summary>
        <Action
          label="Create pipeline"
          submit={async (f) => {
            await api("/pipelines", "POST", {
              dataset_id: id,
              name: str(f, "name"),
            });
          }}
        >
          <label>
            Pipeline name
            <input name="name" required maxLength={160} />
          </label>
        </Action>
      </details>
      <Paged<Pipeline> path="/pipelines" params={{ dataset_id: id }}>
        {(p) =>
          p.items.length ? (
            p.items.map((v) => <PipelineControls key={v.id} pipeline={v} />)
          ) : (
            <Empty>No pipelines registered.</Empty>
          )
        }
      </Paged>
      <section className="panel">
        <div className="sectionhead">
          <h2>Run history</h2>
          <label>
            Status
            <select value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="">All statuses</option>
              {["pending", "queued", "running", ...terminal].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        </div>
        <Paged<Run> path="/runs" params={{ dataset_id: id, status: filter }}>
          {(p) => <RunTable runs={p.items} />}
        </Paged>
      </section>
    </>
  );
}
export function Pipelines() {
  return (
    <>
      <Heading title="Pipelines" />
      <SourceScope>{(id) => <SourcePipelines id={id} />}</SourceScope>
    </>
  );
}
export function RunDetail() {
  const id = useParams().id!,
    nav = useNavigate(),
    ctx = useWorkspace(),
    cache = useQueryClient();
  const q = useQuery({
    queryKey: ["run", id],
    queryFn: ({ signal }) =>
      api<Run>("/runs/" + id, "GET", undefined, undefined, signal),
    retry: false,
    refetchInterval: (query) =>
      query.state.status === "error" ||
      terminal.includes(query.state.data?.status ?? "")
        ? false
        : 5000,
  });
  useEffect(() => {
    if (q.data && terminal.includes(q.data.status))
      void cache.invalidateQueries({ queryKey: ["api"] });
  }, [q.data?.status, id, cache]);
  return (
    <>
      <Heading title="Run details">
        <Link to="/pipelines">Pipeline history</Link>
      </Heading>
      <State query={q}>
        {(r) => (
          <>
            <section className="panel">
              <div className="sectionhead">
                <h2>Execution</h2>
                <Badge value={r.status} />
              </div>
              <dl className="facts">
                {Object.entries({
                  "Run ID": r.id,
                  Created: date(r.created_at),
                  "Remote run": r.remote_run_id ?? "Awaiting submission",
                  Duration:
                    r.duration_seconds == null
                      ? "—"
                      : r.duration_seconds + " s",
                }).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
              {r.error_message && <p role="alert">{r.error_message}</p>}
              <div className="actions">
                <Link
                  to={
                    "/datasets/" +
                    r.dataset_id +
                    (r.status === "succeeded"
                      ? "?version=" + r.version_id + "&run=" + r.id
                      : "")
                  }
                >
                  Dataset reports
                </Link>
                {r.workspace_run_url && (
                  <a
                    target="_blank"
                    rel="noreferrer"
                    href={r.workspace_run_url}
                  >
                    Lakeflow logs
                  </a>
                )}
                {!terminal.includes(r.status) && (
                  <Action
                    label="Cancel run"
                    disabled={!ctx.connected}
                    confirm="Request cancellation of this run?"
                    submit={async () => {
                      await api("/runs/" + id + "/cancel", "POST");
                      await q.refetch();
                    }}
                  />
                )}
                {["failed", "canceled", "skipped"].includes(r.status) && (
                  <Action
                    label="Retry run"
                    disabled={!ctx.connected}
                    identity={id}
                    submit={async (_, key) => {
                      const retry = await api<Submission>(
                        "/runs/" + id + "/retry",
                        "POST",
                        undefined,
                        key,
                      );
                      nav("/runs/" + retry.run_id);
                    }}
                  />
                )}
              </div>
            </section>
            <section className="panel">
              <h2>Task attempts</h2>
              <DataGrid
                items={r.tasks ?? []}
                fields={[
                  "task_key",
                  "attempt",
                  "status",
                  "started_at",
                  "ended_at",
                  "error_message",
                ]}
              />
            </section>
          </>
        )}
      </State>
    </>
  );
}
