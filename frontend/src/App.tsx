import { useQuery } from "@tanstack/react-query";
import { Activity, Database, RefreshCw, ShieldCheck } from "lucide-react";
import { apiBase, getHealth } from "./api/health";

export function App() {
  const health = useQuery({
    queryKey: ["health", apiBase],
    queryFn: ({ signal }) => getHealth(signal),
    retry: false,
    refetchOnWindowFocus: false,
  });
  const response = health.isSuccess ? health.data : undefined;
  const apiStatus = health.isError ? "Unavailable" : response ? "Responding" : "Checking…";
  const workspaceStatus = response?.databricks === "unverified"
    ? "Host supplied · unverified"
    : response ? "Unconfigured" : "Unknown";

  return (
    <>
      <header className="masthead"><div className="brand"><ShieldCheck aria-hidden="true" />DataGuard</div></header>
      <main>
        <div className="section-heading">
          <h1>Connection status</h1>
          <button disabled={health.isFetching} onClick={() => void health.refetch()}>
            <RefreshCw size={15} aria-hidden="true" />{health.isFetching ? "Checking…" : "Check again"}
          </button>
        </div>
        <section aria-label="Service status" aria-live="polite" aria-busy={health.isFetching}>
          <dl>
            <div className="service">
              <dt><Activity aria-hidden="true" />Local API</dt>
              <dd data-tone={health.isError ? "error" : response ? "ok" : "neutral"}>{apiStatus}</dd>
            </div>
            <div className="service">
              <dt><Database aria-hidden="true" />Databricks workspace</dt>
              <dd>{workspaceStatus}</dd>
            </div>
          </dl>
          <p className="note">{health.isError
            ? "The health request failed. Check the API address and the backend startup steps in SETUP.md."
            : "Workspace status reflects local configuration. Live connection checks arrive with the Databricks integration."}</p>
        </section>
        <p className="endpoint">API endpoint <code>{apiBase}/health</code></p>
      </main>
    </>
  );
}
