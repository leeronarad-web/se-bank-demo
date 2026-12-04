import { useState, type FormEvent } from "react";
import { api, useApi, type ApiError } from "../api";
import { IconCheck, IconX } from "../components/icons";
import { Badge, Denied, Empty, Loading, Money, PageHeader } from "../components/ui";
import { date, relative } from "../format";
import { can, useScope } from "../scope";
import type { Account, Payment } from "../types";

export function Payments() {
  const { me } = useScope();
  const [tab, setTab] = useState<"pending_approval" | "">("pending_approval");
  const [creating, setCreating] = useState(false);
  const [feedback, setFeedback] = useState<{ id: string; ok: boolean; text: string } | null>(null);
  const list = useApi<{ items: Payment[] }>(`/api/payments${tab ? `?status=${tab}` : ""}`);
  const approver = can(me, "payments.approve");

  async function decide(p: Payment, approve: boolean) {
    setFeedback(null);
    try {
      const r = await api<Payment>(`/api/payments/${p.id}/${approve ? "approve" : "reject"}`, {
        method: "POST", body: JSON.stringify({ note: approve ? "Approved in Kestrel Operations" : "Rejected in Kestrel Operations" }),
      });
      setFeedback({ id: p.id, ok: true, text: `${p.id} ${r.status}.` });
      await list.reload();
    } catch (e) {
      setFeedback({ id: p.id, ok: false, text: `${p.id} not ${approve ? "approved" : "rejected"}: ${(e as ApiError).reason}` });
    }
  }

  return (
    <>
      <PageHeader title="Payments"
        lead="Every payment needs a second person to approve it, within their approval limit."
        actions={can(me, "payments.create") && <button className="btn" onClick={() => setCreating(true)}>New payment</button>} />
      <div className="toolbar">
        <div className="seg" role="group" aria-label="Status">
          <button className={tab === "pending_approval" ? "is-on" : ""} onClick={() => setTab("pending_approval")}>Waiting for approval</button>
          <button className={tab === "" ? "is-on" : ""} onClick={() => setTab("")}>All payments</button>
        </div>
      </div>
      {feedback && <p className={feedback.ok ? "inline-ok" : "inline-deny"}>{feedback.text}</p>}
      {list.error && <Denied error={list.error} what="payments" />}
      {list.loading && !list.data && <Loading />}
      {list.data && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Payment</th><th>From</th><th>Beneficiary</th><th>Raised</th><th>Status</th><th className="num">Amount</th>{approver && <th>Decision</th>}</tr></thead>
            <tbody>
              {list.data.items.map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.id}</strong><small className="block muted">{p.reference || "No reference"}</small></td>
                  <td>{p.from_account}<small className="block muted">{p.customer_name}</small></td>
                  <td>{p.beneficiary_name}<small className="block muted tabular">{p.beneficiary_iban}</small></td>
                  <td>{p.created_by}<small className="block muted">{relative(p.created_at)}</small></td>
                  <td><Badge value={p.status} />{p.decided_by && <small className="block muted">by {p.decided_by}, {date(p.decided_at)}</small>}</td>
                  <td className="num"><Money value={p.amount} currency={p.currency} /></td>
                  {approver && (
                    <td>
                      {p.status === "pending_approval" ? (
                        <div className="decide">
                          <button className="btn btn--sm" onClick={() => decide(p, true)}><IconCheck size={14} /> Approve</button>
                          <button className="btn btn--sm btn--ghost" onClick={() => decide(p, false)}><IconX size={14} /> Reject</button>
                          {!p.canApprove && <small className="decide__why">{p.approveBlockedReason}</small>}
                        </div>
                      ) : <span className="muted">–</span>}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          {list.data.items.length === 0 && <Empty>No payments here.</Empty>}
        </div>
      )}
      {creating && <NewPayment onClose={() => setCreating(false)} onCreated={(p) => { setCreating(false); setFeedback({ id: p.id, ok: true, text: `${p.id} created and waiting for a second approver.` }); void list.reload(); }} />}
    </>
  );
}

function NewPayment({ onClose, onCreated }: { onClose: () => void; onCreated: (p: Payment) => void }) {
  const accounts = useApi<{ items: Account[] }>("/api/accounts?type=checking&status=active");
  const [form, setForm] = useState({ from_account: "", beneficiary_name: "", beneficiary_iban: "", amount: "", reference: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onCreated(await api<Payment>("/api/payments", { method: "POST", body: JSON.stringify({ ...form, amount: Number(form.amount) }) }));
    } catch (err) {
      setError((err as ApiError).reason);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dialog-backdrop" onClick={onClose}>
      <form className="dialog" onClick={(e) => e.stopPropagation()} onSubmit={submit} aria-labelledby="np-title">
        <h2 id="np-title">New payment</h2>
        <p className="muted">payments-svc asks accounts-svc, as you, to confirm the account is in your scope and has funds.</p>
        <label>From account
          <select required value={form.from_account} onChange={set("from_account")}>
            <option value="">Choose an account</option>
            {accounts.data?.items.map((a) => <option key={a.id} value={a.id}>{a.id}, {a.customer_name} ({a.currency})</option>)}
          </select>
        </label>
        <label>Beneficiary name<input required minLength={2} value={form.beneficiary_name} onChange={set("beneficiary_name")} /></label>
        <label>Beneficiary IBAN<input required minLength={8} value={form.beneficiary_iban} onChange={set("beneficiary_iban")} placeholder="US44…" /></label>
        <div className="row-2">
          <label>Amount<input required type="number" min="0.01" step="0.01" value={form.amount} onChange={set("amount")} /></label>
          <label>Reference<input value={form.reference} onChange={set("reference")} maxLength={140} /></label>
        </div>
        {accounts.error && <p className="inline-deny">{accounts.error.reason}</p>}
        {error && <p className="inline-deny">{error}</p>}
        <div className="dialog__actions">
          <button type="button" className="btn btn--ghost" onClick={onClose}>Cancel</button>
          <button className="btn" disabled={busy}>{busy ? "Creating…" : "Create payment"}</button>
        </div>
      </form>
    </div>
  );
}
