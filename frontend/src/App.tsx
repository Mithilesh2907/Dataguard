import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BrowserRouter, Link, NavLink, Route, Routes } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Boxes,
  Database,
  FileDown,
  GitBranch,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Moon,
  Settings,
  Sun,
  ShieldAlert,
  Bell,
  History,
  Network,
  Clock,
  TrendingUp,
} from "lucide-react";
import { api, sessionToken, setSession, useRead } from "./api/client";
import { apiBase, getHealth } from "./api/health";
import {
  Brand,
  Heading,
  Notice,
  State,
  Toast,
  Workspace,
} from "./components/workspace";
import { Overview, SettingsPage } from "./pages/Overview";
import { Datasets, DatasetDetail, Profiling } from "./pages/Datasets";
import { Rules } from "./pages/Rules";
import { Pipelines, RunDetail } from "./pages/Pipelines";
import { Quarantine, Exports } from "./pages/Quarantine";
import { Alerts, ObservationPage } from "./pages/Observability";
import type { Preferences } from "./types/workspace";

function Access() {
  const [register, setRegister] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(
      sessionStorage.getItem("dg.expired")
        ? "Your session expired. Sign in again to continue."
        : "",
    );
  const health = useQuery({
    queryKey: ["health", apiBase],
    queryFn: ({ signal }) => getHealth(signal),
    retry: false,
  });
  return (
    <main className="access">
      <aside className="access-side">
        <Brand />
        <div>
          <h2>
            Data quality
            <br />
            workspace
          </h2>
          <div className="architecture">
            {[
              { icon: Database, name: "Bronze", detail: "Raw records" },
              {
                icon: ListChecks,
                name: "Validation",
                detail: "Configured rules",
              },
              {
                icon: Boxes,
                name: "Silver & quarantine",
                detail: "Validated and rejected records",
              },
              { icon: BarChart3, name: "Gold", detail: "Quality reports" },
            ].map(({ icon: Glyph, name, detail }) => {
              return (
                <div key={name}>
                  <Glyph />
                  <span>
                    <strong>{name}</strong>
                    <small>{detail}</small>
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </aside>
      <section className="access-main">
        <div className="login">
          <h1>{register ? "Create account" : "Sign in"}</h1>
          <p>Use your local DataGuard account.</p>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (busy) return;
              const data = new FormData(e.currentTarget);
              const body = {
                email: data.get("email"),
                password: data.get("password"),
              };
              setBusy(true);
              setError("");
              try {
                if (register) {
                  await api("/auth/register", "POST", body);
                  setRegister(false);
                }
                const result = await api<{ access_token: string }>(
                  "/auth/login",
                  "POST",
                  body,
                );
                sessionStorage.removeItem("dg.expired");
                setSession(result.access_token);
              } catch (err) {
                setError((err as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <label>
              Email
              <input
                name="email"
                type="email"
                autoComplete="username"
                required
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                minLength={10}
                maxLength={256}
                autoComplete={register ? "new-password" : "current-password"}
                required
              />
            </label>
            {error && <Notice>{error}</Notice>}
            <button className="primary" disabled={busy}>
              {busy ? "Working…" : register ? "Create account" : "Sign in"}
            </button>
          </form>
          <button
            className="linkbtn"
            onClick={() => {
              setRegister(!register);
              setError("");
            }}
          >
            {register
              ? "Sign in to an existing account"
              : "Create a local account"}
          </button>
          <details className="servicecheck">
            <summary>Connection status</summary>
            <State query={health}>
              {(h) => (
                <p>
                  Local API · Responding
                  <br />
                  Databricks · {h.databricks}
                </p>
              )}
            </State>
            <button onClick={() => void health.refetch()}>Check again</button>
          </details>
        </div>
      </section>
    </main>
  );
}

const links = [
  { to: "/", name: "Overview", icon: LayoutDashboard },
  { to: "/datasets", name: "Data sources", icon: Database },
  { to: "/profiling", name: "Data profiling", icon: BarChart3 },
  { to: "/rules", name: "Validation rules", icon: ListChecks },
  { to: "/pipelines", name: "Pipelines", icon: GitBranch },
  { to: "/quarantine", name: "Quarantine", icon: ShieldAlert },
  { to: "/schema-history", name: "Schema history", icon: History },
  { to: "/drift", name: "Data drift", icon: TrendingUp },
  { to: "/freshness", name: "Freshness", icon: Clock },
  { to: "/lineage", name: "Data lineage", icon: Network },
  { to: "/alerts", name: "Alerts", icon: Bell },
  { to: "/exports", name: "Exports", icon: FileDown },
  { to: "/settings", name: "Settings", icon: Settings },
];

function Shell() {
  const [collapsed, setCollapsed] = useState(false),
    [mobile, setMobile] = useState(false);
  const [dark, setDark] = useState(
    () => localStorage.getItem("dg.theme") === "dark",
  );
  const [notice, setNotice] = useState(""),
    [connected, setConnected] = useState(false),
    [checking, setChecking] = useState(false);
  const [connectionError, setConnectionError] = useState("");
  const me = useRead<{ email: string }>("/auth/me"),
    prefs = useRead<Preferences>("/settings");
  const cache = useQueryClient();
  const notifications = useQuery({
    queryKey: ["notification-sync"],
    enabled: connected,
    retry: false,
    refetchInterval: 60000,
    refetchOnWindowFocus: false,
    queryFn: async ({ signal }) => {
      const result = await api<{ processed: number; open: number }>(
        "/alerts/sync",
        "POST",
        undefined,
        undefined,
        signal,
      );
      const previous = cache.getQueryData<{ open: number }>([
        "notification-sync",
      ]);
      if (result.processed || previous?.open !== result.open) {
        void cache.invalidateQueries({
          predicate: (q) =>
            q.queryKey[0] === "api" &&
            (q.queryKey[1] === "/dashboard" ||
              String(q.queryKey[1]).startsWith("/alerts?")),
        });
      }
      return result;
    },
  });
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => setNotice(""), 4000);
      return () => clearTimeout(t);
    }
  }, [notice]);
  useEffect(() => {
    const disconnect = () => setConnected(false);
    window.addEventListener("dg-disconnected", disconnect);
    return () => window.removeEventListener("dg-disconnected", disconnect);
  }, []);
  async function check() {
    setChecking(true);
    setConnectionError("");
    try {
      await api("/settings/connection-check", "POST");
      setConnected(true);
      setNotice("Workspace connection verified");
    } catch (err) {
      setConnected(false);
      setConnectionError((err as Error).message);
    } finally {
      setChecking(false);
    }
  }
  const ctx = {
    connected,
    pageSize: prefs.data?.defaults.page_size ?? 50,
    schedule: prefs.data?.schedule_enabled ?? false,
    notify: setNotice,
    check,
    checking,
  };
  return (
    <Workspace.Provider value={ctx}>
      <div
        className={
          "shell " +
          (collapsed ? "compact " : "") +
          (mobile ? "mobile-open" : "")
        }
        data-theme={dark ? "dark" : "light"}
      >
        <a className="skip" href="#content">
          Skip to content
        </a>
        <aside className="sidebar">
          <Brand />
          <nav aria-label="Workspace">
            {links.map(({ to, name, icon: Icon }) => (
              <NavLink
                end={to === "/"}
                key={to}
                to={to}
                title={name}
                onClick={() => setMobile(false)}
              >
                <Icon size={19} />
                <span>{name}</span>
              </NavLink>
            ))}
          </nav>
          <button
            className="signout"
            title="Sign out"
            onClick={() => setSession(null)}
          >
            <LogOut size={18} />
            <span>Sign out</span>
          </button>
        </aside>
        {mobile && (
          <button
            className="scrim"
            aria-label="Close navigation"
            onClick={() => setMobile(false)}
          />
        )}
        <div className="workspace">
          <header className="topbar">
            <button
              aria-label="Toggle navigation"
              onClick={() =>
                window.matchMedia("(max-width: 760px)").matches
                  ? setMobile(!mobile)
                  : setCollapsed(!collapsed)
              }
            >
              <Menu size={19} />
            </button>
            <strong>Workspace</strong>
            <div className="topright">
              {connected && notifications.data && (
                <Link
                  to="/alerts"
                  aria-label={notifications.data.open + " open alerts"}
                >
                  <Bell size={16} />
                  {notifications.data.open}
                </Link>
              )}
              <span>{me.data?.email}</span>
              <button
                aria-label="Switch color theme"
                onClick={() => {
                  localStorage.setItem("dg.theme", dark ? "light" : "dark");
                  setDark(!dark);
                }}
              >
                {dark ? <Sun size={17} /> : <Moon size={17} />}
              </button>
            </div>
          </header>
          <main id="content">
            {!connected && (
              <div className="connection">
                <Activity size={16} />
                <span>
                  {connectionError ||
                    (prefs.data?.databricks === "unconfigured"
                      ? "Databricks is unconfigured. See SETUP.md."
                      : "Verify the workspace connection to enable processing.")}
                </span>
                <button disabled={checking} onClick={() => void check()}>
                  {checking ? "Checking…" : "Check connection"}
                </button>
              </div>
            )}
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/datasets" element={<Datasets />} />
              <Route path="/datasets/:id" element={<DatasetDetail />} />
              <Route path="/profiling" element={<Profiling />} />
              <Route path="/rules" element={<Rules />} />
              <Route path="/pipelines" element={<Pipelines />} />
              <Route path="/runs/:id" element={<RunDetail />} />
              <Route path="/quarantine" element={<Quarantine />} />
              <Route
                path="/schema-history"
                element={<ObservationPage mode="schema" />}
              />
              <Route path="/drift" element={<ObservationPage mode="drift" />} />
              <Route
                path="/freshness"
                element={<ObservationPage mode="freshness" />}
              />
              <Route
                path="/lineage"
                element={<ObservationPage mode="lineage" />}
              />
              <Route path="/alerts" element={<Alerts />} />
              <Route path="/exports" element={<Exports />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route
                path="*"
                element={
                  <>
                    <Heading title="Page unavailable" />
                    <Link to="/">Return to overview</Link>
                  </>
                }
              />
            </Routes>
          </main>
        </div>
        <Toast text={notice} />
      </div>
    </Workspace.Provider>
  );
}

export function App() {
  const [token, update] = useState(sessionToken);
  const cache = useQueryClient();
  useEffect(() => {
    const change = () => {
      cache.clear();
      update(sessionToken());
    };
    window.addEventListener("dg-session", change);
    return () => window.removeEventListener("dg-session", change);
  }, [cache]);
  return (
    <BrowserRouter>{token ? <Shell key={token} /> : <Access />}</BrowserRouter>
  );
}
