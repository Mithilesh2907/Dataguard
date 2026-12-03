import { useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { api, useRead } from "../api/client";
import {
  Action,
  Badge,
  DataGrid,
  date,
  display,
  Empty,
  Grid,
  Heading,
  Paged,
  SourceScope,
  State,
  str,
  useWorkspace,
} from "../components/workspace";
import type { Dataset, Row, Submission, Version } from "../types/workspace";

function Upload({ dataset }: { dataset?: Dataset }) {
  const nav = useNavigate(),
    ctx = useWorkspace(),
    [ext, setExt] = useState("");
  return (
    <Action
      label={dataset ? "Upload version" : "Register and upload"}
      disabled={!ctx.connected || !!dataset?.archived_at}
      submit={async (f, key) => {
        const file = f.get("file") as File;
        if (!file.size || file.size > 50 * 1024 * 1024)
          throw new Error("Choose a nonempty file up to 50 MiB.");
        const opts =
          ext === "csv"
            ? {
                header: f.has("header"),
                delimiter: str(f, "delimiter"),
                encoding: str(f, "encoding"),
              }
            : ext === "json"
              ? { multiLine: f.has("multiLine") }
              : {};
        const body = new FormData();
        body.set("file", file);
        body.set("reader_options", JSON.stringify(opts));
        if (!dataset) {
          body.set("name", str(f, "name"));
          body.set("description", str(f, "description"));
        }
        const result = await api<Submission>(
          dataset ? "/datasets/" + dataset.id + "/versions" : "/datasets",
          "POST",
          body,
          key,
        );
        nav("/runs/" + result.run_id);
      }}
    >
      {!dataset && (
        <>
          <label>
            Dataset name
            <input required maxLength={160} name="name" />
          </label>
          <label>
            Description
            <input name="description" maxLength={2000} />
          </label>
        </>
      )}
      <label>
        Source file
        <input
          name="file"
          type="file"
          accept=".csv,.json,.parquet"
          required
          onChange={(e) =>
            setExt(
              e.target.files?.[0]?.name.split(".").pop()?.toLowerCase() || "",
            )
          }
        />
      </label>
      {ext === "csv" && (
        <div className="filters">
          <label>
            Delimiter
            <select name="delimiter">
              {[
                [",", "Comma"],
                [";", "Semicolon"],
                ["|", "Pipe"],
                ["\t", "Tab"],
              ].map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          <label>
            Encoding
            <select name="encoding" defaultValue="utf-8-sig">
              {["utf-8", "utf-8-sig", "utf-16", "latin-1", "cp1252"].map(
                (v) => (
                  <option key={v}>{v}</option>
                ),
              )}
            </select>
          </label>
          <label className="inline">
            <input name="header" type="checkbox" defaultChecked />
            Header row
          </label>
        </div>
      )}
      {ext === "json" && (
        <label className="inline">
          <input name="multiLine" type="checkbox" />
          Multiline JSON
        </label>
      )}
    </Action>
  );
}

export function Datasets() {
  const [search, setSearch] = useState(""),
    [archived, setArchived] = useState(false);
  return (
    <>
      <Heading title="Data sources" />
      <details className="panel">
        <summary>Register dataset</summary>
        <Upload />
      </details>
      <section className="panel">
        <div className="filters">
          <label>
            Search datasets
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <label className="inline">
            <input
              type="checkbox"
              checked={archived}
              onChange={(e) => setArchived(e.target.checked)}
            />
            Archived
          </label>
        </div>
        <Paged<Dataset> path="/datasets" params={{ search, archived }}>
          {(p) => (
            <Grid
              columns={["Dataset", "Description", "Registered"]}
              rows={p.items.map((d) => [
                <Link to={"/datasets/" + d.id}>{d.name}</Link>,
                d.description || "—",
                date(d.created_at),
              ])}
            />
          )}
        </Paged>
      </section>
    </>
  );
}

export function Profiles({
  id,
  version,
  run,
}: {
  id: string;
  version?: string;
  run?: string;
}) {
  return (
    <Paged<Row>
      path={"/datasets/" + id + "/profile"}
      params={{ version_id: version, run_id: run }}
    >
      {(p) => (
        <Grid
          columns={["Column", "Type", "Nulls", "Distinct (est.)", "Statistics"]}
          rows={p.items.map((r) => [
            String(r.column_name),
            String(r.data_type),
            display(r.null_count),
            display(r.distinct_estimate),
            <details>
              <summary>Inspect profile</summary>
              <dl className="facts">
                {[
                  "null_pct",
                  "unique_count",
                  "empty_count",
                  "minimum",
                  "maximum",
                  "mean",
                  "stddev",
                  "min_length",
                  "max_length",
                  "avg_length",
                ].map((k) => (
                  <div key={k}>
                    <dt>{k.replaceAll("_", " ")}</dt>
                    <dd>{display(r[k])}</dd>
                  </div>
                ))}
              </dl>
              <h3>Frequent values</h3>
              <DataGrid
                items={
                  Array.isArray(r.frequent_values) ? r.frequent_values : []
                }
                fields={["value", "count"]}
              />
              <h3>Numeric distribution</h3>
              <DataGrid
                items={Array.isArray(r.distribution) ? r.distribution : []}
                fields={["lower", "upper", "count"]}
              />
            </details>,
          ])}
        />
      )}
    </Paged>
  );
}
export function Profiling() {
  return (
    <>
      <Heading title="Data profiling" />
      <SourceScope>
        {(id) => (
          <section className="panel">
            <h2>Column statistics</h2>
            <Profiles id={id} />
          </section>
        )}
      </SourceScope>
    </>
  );
}

function Report({
  id,
  version,
  run,
  tab,
}: {
  id: string;
  version: string;
  run?: string;
  tab: string;
}) {
  const [layer, setLayer] = useState("bronze");
  if (tab === "profile")
    return <Profiles id={id} version={version} run={run} />;
  return (
    <>
      {tab === "preview" && (
        <label>
          Layer
          <select value={layer} onChange={(e) => setLayer(e.target.value)}>
            <option>bronze</option>
            <option>silver</option>
          </select>
        </label>
      )}
      <Paged<Row>
        path={"/datasets/" + id + "/" + tab}
        params={{
          version_id: version,
          run_id: run,
          layer: tab === "preview" ? layer : undefined,
        }}
      >
        {(p) => {
          if (tab === "schema") {
            const fields = p.items.flatMap(
              (r) => JSON.parse(String(r.schema_json)).fields as Row[],
            );
            return (
              <DataGrid items={fields} fields={["name", "type", "nullable"]} />
            );
          }
          if (tab === "quality")
            return (
              <Grid
                columns={["Metric", "Value"]}
                rows={Object.entries(p.items[0] ?? {})
                  .filter(([k]) => !k.endsWith("_id"))
                  .map(([k, v]) => [k.replaceAll("_", " "), display(v)])}
              />
            );
          if (tab === "preview")
            return (
              <DataGrid
                items={p.items.map((r) =>
                  layer === "silver"
                    ? (r.values as Row)
                    : r.malformed_text
                      ? { malformed_text: r.malformed_text }
                      : (JSON.parse(String(r.original_json)) as Row),
                )}
              />
            );
          return (
            <DataGrid
              items={p.items}
              fields={[
                "rule_id",
                "severity",
                "evaluated_records",
                "failed_records",
              ]}
            />
          );
        }}
      </Paged>
    </>
  );
}

export function DatasetDetail() {
  const id = useParams().id!;
  return <DatasetView key={id} id={id} />;
}
function DatasetView({ id }: { id: string }) {
  const q = useRead<Dataset>("/datasets/" + id),
    nav = useNavigate();
  const [params, setParams] = useSearchParams(),
    [tab, setTab] = useState("quality");
  const version = params.get("version") ?? "",
    run = params.get("run") ?? undefined;
  const setVersion = (v: string) => setParams(v ? { version: v } : {});
  return (
    <State query={q}>
      {(d) => (
        <>
          <Heading title={d.name}>
            <Link to="/datasets">All sources</Link>
          </Heading>
          {d.description && <p>{d.description}</p>}
          <div className="actions">
            <Badge value={d.archived_at ? "archived" : "active"} />
            <code>{d.id}</code>
          </div>
          <details className="panel">
            <summary>Dataset settings</summary>
            <Action
              label="Save metadata"
              submit={async (f) => {
                await api("/datasets/" + id, "PATCH", {
                  name: str(f, "name"),
                  description: str(f, "description"),
                });
              }}
            >
              <label>
                Name
                <input
                  name="name"
                  defaultValue={d.name}
                  required
                  maxLength={160}
                />
              </label>
              <label>
                Description
                <input name="description" defaultValue={d.description} />
              </label>
            </Action>
            <Action
              label={d.archived_at ? "Restore dataset" : "Archive dataset"}
              confirm="Change the archive status of this dataset?"
              submit={async () => {
                await api("/datasets/" + id, "PATCH", {
                  archive: !d.archived_at,
                  confirm: true,
                });
              }}
            />
            <Action
              label="Delete dataset"
              confirm={
                "Delete " + d.name + "? Retained versions may prevent deletion."
              }
              submit={async () => {
                await api("/datasets/" + id + "?confirm=true", "DELETE");
                nav("/datasets");
              }}
            />
          </details>
          <details className="panel">
            <summary>Upload new version</summary>
            <Upload dataset={d} />
          </details>
          <section className="panel">
            <h2>Version history</h2>
            <Paged<Version> path={"/datasets/" + id + "/versions"}>
              {(p) => (
                <Grid
                  columns={["Version", "File", "Bytes", "Uploaded"]}
                  rows={p.items.map((v) => [
                    <div>
                      <button onClick={() => setVersion(v.id)}>
                        Version {v.version_number}
                      </button>
                      <details>
                        <summary>Identifiers</summary>
                        <p>
                          Version <code>{v.id}</code>
                        </p>
                        <p>
                          Batch <code>{v.batch_id}</code>
                        </p>
                      </details>
                    </div>,
                    v.source_name,
                    v.size_bytes.toLocaleString(),
                    date(v.created_at),
                  ])}
                />
              )}
            </Paged>
          </section>
          <section className="panel">
            <div className="sectionhead">
              <h2>Dataset reports</h2>
              <span>
                {version
                  ? "Selected version · " + version.slice(0, 8)
                  : "Latest successful run"}
              </span>
              {version && (
                <button onClick={() => setVersion("")}>Use latest</button>
              )}
            </div>
            <div className="tabs">
              {["quality", "schema", "preview", "profile", "violations"].map(
                (t) => (
                  <button
                    key={t}
                    aria-pressed={tab === t}
                    onClick={() => setTab(t)}
                  >
                    {t}
                  </button>
                ),
              )}
            </div>
            {run && (
              <p>
                Published run <code>{run}</code>
              </p>
            )}
            <Report id={id} version={version} run={run} tab={tab} />
          </section>
        </>
      )}
    </State>
  );
}
