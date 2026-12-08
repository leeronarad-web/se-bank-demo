import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { config } from "./config";

export interface ApiError {
  status: number;
  reason: string;
  action?: string;
  decidedBy?: string;
}

export interface TraceEntry {
  id: number;
  at: number;
  method: string;
  path: string;
  status: number;
  ms: number;
  reason?: string;
  masked?: string[];
}

// ---- access trace: every API call, so you can see what policy decided ----
let traces: TraceEntry[] = [];
let traceSeq = 0;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

export function useTrace() {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l); },
    () => traces,
  );
}
export const clearTrace = () => { traces = []; emit(); };

/** Add a call made outside api() (the assistant's stream and its tool calls) to the trace. */
export function recordTrace(entry: Omit<TraceEntry, "id" | "at">) {
  traces = [{ id: ++traceSeq, at: Date.now(), ...entry }, ...traces].slice(0, 80);
  emit();
}

export const apiUrl = (path: string) => `${config.apiBaseUrl}${path}`;

// ---- token supplier (set by App once the user is signed in) ----
let getToken: () => string | undefined = () => undefined;
export const setTokenSupplier = (fn: () => string | undefined) => { getToken = fn; };

function collectMasked(body: unknown): string[] {
  const found = new Set<string>();
  const walk = (v: unknown) => {
    if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === "object") {
      const m = (v as Record<string, unknown>)._masked;
      if (Array.isArray(m)) m.forEach((f) => found.add(String(f)));
    }
  };
  walk((body as { items?: unknown })?.items ?? body);
  return [...found];
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const started = performance.now();
  const method = (init.method ?? "GET").toUpperCase();
  let status = 0;
  let body: unknown = null;
  try {
    const res = await fetch(`${config.apiBaseUrl}${path}`, {
      ...init,
      headers: {
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        Authorization: `Bearer ${getToken() ?? ""}`,
        ...init.headers,
      },
    });
    status = res.status;
    const text = await res.text();
    try { body = text ? JSON.parse(text) : null; } catch { body = { reason: text.slice(0, 200) }; }
  } catch (e) {
    body = { reason: `Network error: ${(e as Error).message}` };
  }
  const b = (body ?? {}) as Record<string, unknown>;
  const detail = (b.detail && typeof b.detail === "object" ? b.detail : b) as Record<string, unknown>;
  const reason = status >= 400 || status === 0
    ? String(detail.reason ?? detail.error ?? (status === 403 ? "Access denied" : `HTTP ${status}`))
    : undefined;
  recordTrace({
    method, path, status, ms: Math.round(performance.now() - started),
    reason, masked: status < 300 ? collectMasked(body) : undefined,
  });
  if (status >= 200 && status < 300) return body as T;
  throw {
    status,
    reason: status === 403 && !detail.reason ? "Denied before reaching the service (mesh / PlainID authorizer)" : reason ?? "Request failed",
    action: detail.action as string | undefined,
    decidedBy: detail.decidedBy as string | undefined,
  } satisfies ApiError;
}

// Last good response per path. Pages render it at once and refresh in the background
// (stale-while-revalidate), so going back to a page doesn't wait on the whole
// policy + service chain again. Cleared on a full reload, which a persona switch does.
const responseCache = new Map<string, unknown>();

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(() => (path ? (responseCache.get(path) as T | undefined) ?? null : null));
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const seq = useRef(0);

  const load = useCallback(async () => {
    if (!path) return;
    const mine = ++seq.current;
    if (responseCache.has(path)) setData(responseCache.get(path) as T);
    setLoading(true);
    try {
      const d = await api<T>(path);
      responseCache.set(path, d);
      if (mine === seq.current) { setData(d); setError(null); }
    } catch (e) {
      responseCache.delete(path);
      if (mine === seq.current) { setError(e as ApiError); setData(null); }
    } finally {
      if (mine === seq.current) setLoading(false);
    }
  }, [path]);

  useEffect(() => { void load(); }, [load]);
  return { data, error, loading, reload: load };
}
