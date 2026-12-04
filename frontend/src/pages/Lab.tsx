import { useState } from "react";
import { api, type ApiError } from "../api";
import { Badge, PageHeader } from "../components/ui";

interface Check { id: string; area: string; title: string; caller: string; target: string; path: string; user: boolean; edge: "allowed" | "blocked" }
interface Result { status: number; decision: string; latencyMs: number; reason?: string | null; decidedBy?: string | null }

// Mirrors bank/lab.py. Each check runs inside its caller service.
const CHECKS: Check[] = [
  { id: "payments-to-accounts", area: "payments", title: "Payments checks an account balance for you", caller: "payments-svc", target: "accounts-svc", path: "/internal/accounts/US-1001/balance-check", user: true, edge: "allowed" },
  { id: "payments-to-accounts-no-user", area: "payments", title: "Payments checks a balance without you", caller: "payments-svc", target: "accounts-svc", path: "/internal/accounts/US-1001/balance-check", user: false, edge: "allowed" },
  { id: "reporting-to-accounts", area: "reports", title: "Reporting reads account totals for you", caller: "reporting-svc", target: "accounts-svc", path: "/internal/accounts/summary", user: true, edge: "allowed" },
  { id: "customers-to-accounts", area: "customers", title: "Customers lists a customer's accounts for you", caller: "customers-svc", target: "accounts-svc", path: "/internal/customers/C-1001/accounts", user: true, edge: "allowed" },
  { id: "reporting-to-payments", area: "reports", title: "Reporting reads payments directly", caller: "reporting-svc", target: "payments-svc", path: "/internal/payments", user: true, edge: "blocked" },
  { id: "customers-to-payments", area: "customers", title: "Customers reads payments directly", caller: "customers-svc", target: "payments-svc", path: "/internal/payments", user: true, edge: "blocked" },
];

export function Lab() {
  const [results, setResults] = useState<Record<string, Result | { error: ApiError }>>({});
  const [running, setRunning] = useState<string | null>(null);

  async function run(c: Check) {
    setRunning(c.id);
    try {
      const r = await api<Result>(`/api/${c.area}/lab/${c.id}`, { method: "POST" });
      setResults((prev) => ({ ...prev, [c.id]: r }));
    } catch (e) {
      setResults((prev) => ({ ...prev, [c.id]: { error: e as ApiError } }));
    } finally {
      setRunning(null);
    }
  }
  async function runAll() { for (const c of CHECKS) await run(c); }

  return (
    <>
      <PageHeader title="Access lab"
        lead="Service-to-service calls through the mesh. The caller uses its own service identity; some calls also carry yours."
        actions={<button className="btn" onClick={runAll} disabled={running !== null}>Run all checks</button>} />
      <div className="lab">
        {CHECKS.map((c) => {
          const r = results[c.id];
          const res = r && !("error" in r) ? r : null;
          const err = r && "error" in r ? r.error : null;
          return (
            <article key={c.id} className={`lab__card ${res?.decision === "deny" ? "is-deny" : res?.decision === "permit" ? "is-permit" : ""}`}>
              <div className="lab__route">
                <span className="lab__svc">{c.caller}</span>
                <span className={`lab__edge lab__edge--${c.edge}`} title={`Edge ${c.edge} by policy`} />
                <span className="lab__svc">{c.target}</span>
              </div>
              <h3>{c.title}</h3>
              <p className="muted"><code>{c.path}</code>{c.user ? ", with your identity" : ", service identity only"}</p>
              <p className="lab__expect">Policy for this edge: <strong>{c.edge === "allowed" ? "allowed" : "blocked"}</strong></p>
              {res && (
                <div className="lab__result">
                  <Badge value={res.decision} label={res.decision === "permit" ? "Permitted" : res.decision === "deny" ? "Denied" : "Error"} />
                  <span className="muted">HTTP {res.status || "none"}, {res.latencyMs} ms</span>
                  {res.reason && <p>{res.reason}</p>}
                  {res.decidedBy && <small className="muted">Decided by {res.decidedBy}</small>}
                </div>
              )}
              {err && <p className="inline-deny">The lab call itself was refused: {err.reason}</p>}
              <button className="btn btn--ghost btn--sm" onClick={() => run(c)} disabled={running !== null}>
                {running === c.id ? "Running…" : r ? "Run again" : "Run check"}
              </button>
            </article>
          );
        })}
      </div>
    </>
  );
}
