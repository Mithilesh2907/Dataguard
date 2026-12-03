import { useQuery } from "@tanstack/react-query";
import { apiBase } from "./health";

const storageKey = "dg.session." + apiBase;
export const sessionToken = () => sessionStorage.getItem(storageKey);
export function setSession(token: string | null) {
  if (token) sessionStorage.setItem(storageKey, token);
  else sessionStorage.removeItem(storageKey);
  window.dispatchEvent(new Event("dg-session"));
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export function pathWith(
  path: string,
  params: Record<string, string | number | boolean | undefined>,
) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  return search.size ? path + "?" + search : path;
}

export async function response(
  path: string,
  method = "GET",
  body?: unknown,
  key?: string,
  signal?: AbortSignal,
) {
  const token = sessionToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", "Bearer " + token);
  if (key) headers.set("Idempotency-Key", key);
  const multipart = body instanceof FormData;
  if (body !== undefined && !multipart)
    headers.set("Content-Type", "application/json");
  const timeout = AbortSignal.timeout(120000);
  let result: Response;
  try {
    result = await fetch(apiBase + path, {
      method,
      headers,
      cache: "no-store",
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      body: multipart
        ? body
        : body === undefined
          ? undefined
          : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    window.dispatchEvent(new Event("dg-disconnected"));
    throw new Error(
      "The API did not respond. Check the backend connection and retry.",
    );
  }
  if (!result.ok) {
    const problem = await result.json().catch(() => null);
    if (result.status === 401 && token && token === sessionToken()) {
      sessionStorage.setItem("dg.expired", "1");
      setSession(null);
    }
    if (result.status === 503 && problem?.error?.code?.startsWith("remote_")) {
      window.dispatchEvent(new Event("dg-disconnected"));
    }
    throw new ApiError(
      result.status,
      problem?.error?.message || "Request failed (HTTP " + result.status + ").",
    );
  }
  return result;
}

export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  key?: string,
  signal?: AbortSignal,
): Promise<T> {
  const result = await response(path, method, body, key, signal);
  return result.status === 204 ? (undefined as T) : result.json();
}

export function useRead<T>(path: string, enabled = true) {
  return useQuery({
    queryKey: ["api", path],
    enabled,
    retry: false,
    staleTime: 15000,
    queryFn: ({ signal }) => api<T>(path, "GET", undefined, undefined, signal),
  });
}
