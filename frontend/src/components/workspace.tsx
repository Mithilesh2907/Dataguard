import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Database,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { pathWith, response, useRead } from "../api/client";
import type { Dataset, Page, Row } from "../types/workspace";

export const Workspace = createContext({
  connected: false,
  pageSize: 50,
  schedule: false,
  notify: (_message: string) => {},
  check: async () => {},
  checking: false,
});
export const useWorkspace = () => useContext(Workspace);
export const pretty = (text: string) => text.replaceAll("_", " ");
export function display(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "object") return JSON.stringify(value, null, 2);
  return String(value);
}
export const date = (s: string) => new Date(s).toLocaleString();
export function Brand() {
  return (
    <div className="brand">
      <span className="brandmark">
        <ShieldCheck />
      </span>
      DataGuard
    </div>
  );
}
export function Heading({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="heading">
      <h1>{title}</h1>
      <div className="actions">{children}</div>
    </div>
  );
}
export function Badge({ value }: { value: string }) {
  return (
    <span className="badge" data-state={value}>
      {pretty(value)}
    </span>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Database size={20} />
      <p>{children}</p>
    </div>
  );
}
export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="notice" role="alert">
      <AlertCircle size={17} />
      <span>{children}</span>
    </div>
  );
}
export function State<T>({
  query,
  children,
}: {
  query: UseQueryResult<T, Error>;
  children: (data: T) => ReactNode;
}) {
  if (query.isError)
    return (
      <Notice>
        {query.error.message}{" "}
        <button type="button" onClick={() => void query.refetch()}>
          Retry
        </button>
      </Notice>
    );
  if (query.data === undefined)
    return (
      <div className="skeleton" role="status">
        Loading…
      </div>
    );
  return <>{children(query.data)}</>;
}
export function Grid({
  columns,
  rows,
}: {
  columns: string[];
  rows: ReactNode[][];
}) {
  if (!rows.length) return <Empty>No records for this selection.</Empty>;
  return (
    <div className="tablewrap" tabIndex={0} aria-label="Scrollable results">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{pretty(c)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((cell, j) => (
                <td key={j}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function DataGrid({
  items,
  fields,
}: {
  items: Row[];
  fields?: string[];
}) {
  const keys = fields ?? Array.from(new Set(items.flatMap(Object.keys)));
  return (
    <Grid
      columns={keys}
      rows={items.map((row) =>
        keys.map((k) =>
          typeof row[k] === "object" && row[k] !== null ? (
            <details>
              <summary>Inspect</summary>
              <pre>{display(row[k])}</pre>
            </details>
          ) : (
            display(row[k])
          ),
        ),
      )}
    />
  );
}
export function Pager({
  offset,
  size,
  more,
  change,
  count,
}: {
  offset: number;
  size: number;
  more: boolean;
  change: (v: number) => void;
  count: number;
}) {
  return (
    <div className="pager">
      <span>{count ? offset + 1 + "–" + (offset + count) : "0 results"}</span>
      <button
        aria-label="Previous page"
        disabled={!offset}
        onClick={() => change(Math.max(0, offset - size))}
      >
        <ChevronLeft size={16} />
      </button>
      <button
        aria-label="Next page"
        disabled={!more}
        onClick={() => change(offset + size)}
      >
        <ChevronRight size={16} />
      </button>
    </div>
  );
}
export function Paged<T>({
  path,
  params = {},
  children,
}: {
  path: string;
  params?: Record<string, string | number | boolean | undefined>;
  children: (page: Page<T>) => ReactNode;
}) {
  const size = useWorkspace().pageSize;
  const identity = pathWith(path, params) + ":" + size;
  return (
    <PageBody key={identity} path={path} params={params} size={size}>
      {children}
    </PageBody>
  );
}
function PageBody<T>({
  path,
  params,
  size,
  children,
}: {
  path: string;
  params: Record<string, string | number | boolean | undefined>;
  size: number;
  children: (page: Page<T>) => ReactNode;
}) {
  const [offset, setOffset] = useState(0);
  const [pinned, setPinned] = useState<string>();
  const query = useRead<Page<T>>(
    pathWith(path, {
      ...params,
      run_id: params.run_id ?? pinned,
      limit: size,
      offset,
    }),
  );
  return (
    <State query={query}>
      {(p) => (
        <>
          {children(p)}
          <Pager
            count={p.items.length}
            size={size}
            offset={offset}
            more={p.has_more}
            change={(n) => {
              setPinned(n ? p.run_id : undefined);
              setOffset(n);
            }}
          />
        </>
      )}
    </State>
  );
}

export function Action({
  submit,
  children,
  label,
  disabled = false,
  confirm,
  identity = "",
}: {
  submit: (data: FormData, key: string) => Promise<void>;
  children?: ReactNode;
  label: string;
  disabled?: boolean;
  confirm?: string;
  identity?: string;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const key = useRef(""),
    guard = useRef(false);
  const cache = useQueryClient();
  const { notify } = useWorkspace();
  useEffect(() => {
    key.current = "";
    setError("");
  }, [identity]);
  return (
    <form
      className="actionform"
      onChange={() => {
        key.current = "";
        setError("");
      }}
      onSubmit={async (e) => {
        e.preventDefault();
        if (guard.current || disabled || (confirm && !window.confirm(confirm)))
          return;
        guard.current = true;
        setBusy(true);
        setError("");
        key.current ||= crypto.randomUUID();
        try {
          await submit(new FormData(e.currentTarget), key.current);
          key.current = "";
          notify(label + " · complete");
          void cache.invalidateQueries({ queryKey: ["api"] });
        } catch (err) {
          setError(err instanceof Error ? err.message : "Request failed.");
        } finally {
          guard.current = false;
          setBusy(false);
        }
      }}
    >
      <fieldset disabled={busy}>{children}</fieldset>
      {error && <Notice>{error}</Notice>}
      <button className="primary" type="submit" disabled={disabled || busy}>
        {busy ? "Working…" : label}
      </button>
    </form>
  );
}
export const str = (data: FormData, key: string) => String(data.get(key) ?? "");
export function SourceScope({
  children,
}: {
  children: (id: string) => ReactNode;
}) {
  const [selected, setSelected] = useState(""),
    [offset, setOffset] = useState(0);
  const query = useRead<Page<Dataset>>(
    pathWith("/datasets", { limit: 50, offset }),
  );
  return (
    <State query={query}>
      {(page) => {
        const id = page.items.some((d) => d.id === selected)
          ? selected
          : page.items[0]?.id;
        if (!id)
          return (
            <Empty>
              Register a dataset in <Link to="/datasets">Data sources</Link> to
              get started.
            </Empty>
          );
        return (
          <>
            <div className="filters">
              <label>
                Dataset
                <select
                  value={id}
                  onChange={(e) => setSelected(e.target.value)}
                >
                  {page.items.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </label>
              {(offset > 0 || page.has_more) && (
                <Pager
                  offset={offset}
                  size={50}
                  count={page.items.length}
                  more={page.has_more}
                  change={setOffset}
                />
              )}
            </div>
            <div key={id}>{children(id)}</div>
          </>
        );
      }}
    </State>
  );
}
export function Toast({ text }: { text: string }) {
  return text ? (
    <div role="status" className="toast">
      <CheckCircle2 size={18} />
      {text}
    </div>
  ) : null;
}
export async function downloadReport(path: string, filename: string) {
  const result = await response(path);
  const url = URL.createObjectURL(await result.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}
