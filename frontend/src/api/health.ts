import type { Health } from "../types/health";

export const apiBase = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1")
  .replace(/\/+$/, "");

export async function getHealth(signal: AbortSignal): Promise<Health> {
  const response = await fetch(`${apiBase}/health`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
    cache: "no-store",
  });
  if (!response.ok) throw new Error(`API returned HTTP ${response.status}.`);
  const data: unknown = await response.json();
  if (
    !data || typeof data !== "object" ||
    !("status" in data) || data.status !== "ok" ||
    !("databricks" in data) ||
    (data.databricks !== "unconfigured" && data.databricks !== "unverified")
  ) throw new Error("Unexpected health response.");
  return { status: data.status, databricks: data.databricks };
}
