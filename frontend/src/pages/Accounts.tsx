import { useState } from "react";
import { api, useApi, type ApiError } from "../api";
import { IconBack, IconFlag, IconSearch, IconSnow } from "../components/icons";
import { Badge, Denied, Empty, Loading, Money, PageHeader } from "../components/ui";
import { date, number, titleCase } from "../format";
import { navigate } from "../router";
import type { Account, AccountDetail as Detail, Transaction } from "../types";

export function Accounts() {
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const params = new URLSearchParams({ ...(q && { q }), ...(type && { type }) });
  const { data, error, loading } = useApi<{ items: Account[] }>(`/api/accounts?${params}`);
  return (
    <>
      <PageHeader title="Accounts" lead="Rows outside your regions or banking tier are filtered out by the service before they leave the database." />
      <div className="toolbar">
        <label className="search">
          <IconSearch size={16} />
          <input placeholder="Search by account or customer" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search accounts" />
        </label>
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Account type">
          <option value="">All types</option>
          {["checking", "savings", "credit_card", "mortgage", "brokerage"].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}
        </select>
      </div>
      {error && <Denied error={error} what="accounts" />}
      {loading && !data && <Loading />}
      {data && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Account</th><th>Customer</th><th>Type</th><th>Region</th><th>Tier</th><th>Status</th><th className="num">Balance</th></tr></thead>
            <tbody>
              {data.items.map((a) => (
                <tr key={a.id} className="clickable" onClick={() => navigate(`/accounts/${a.id}`)}>
                  <td><strong>{a.id}</strong><small className="block muted">{a.name}</small></td>
                  <td>{a.customer_name}</td>
                  <td>{titleCase(a.type)}</td>
                  <td>{a.region}</td>
                  <td>{a.classification === "private" ? <Badge value="private" label="Private" /> : "Standard"}</td>
                  <td><Badge value={a.status} /></td>
                  <td className="num"><Money value={a.balance} currency={a.currency} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.items.length === 0 && <Empty>No accounts match, or none are in your scope.</Empty>}
          <p className="table-foot">{number(data.items.length)} accounts</p>
        </div>
      )}
    </>
  );
}

export function AccountDetail({ id }: { id: string }) {
  const acct = useApi<Detail>(`/api/accounts/${encodeURIComponent(id)}`);
  const tx = useApi<{ items: Transaction[] }>(acct.data ? `/api/accounts/${encodeURIComponent(id)}/transactions?limit=60` : null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const a = acct.data;

  async function toggleFreeze() {
    if (!a) return;
    setBusy(true);
    setActionError(null);
    try {
      await api(`/api/accounts/${a.id}/${a.status === "frozen" ? "unfreeze" : "freeze"}`, { method: "POST" });
      await acct.reload();
    } catch (e) {
      setActionError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button className="back" onClick={() => history.back()}><IconBack size={16} /> Back</button>
      {acct.error && <Denied error={acct.error} what={`account ${id}`} />}
      {acct.loading && !a && <Loading />}
      {a && (
        <>
          <section className="hero">
            <div>
              <p className="hero__eyebrow">{a.name}, {a.region}{a.classification === "private" ? ", private banking" : ""}</p>
              <h1 className="hero__balance"><Money value={a.balance} currency={a.currency} serif /></h1>
              <p className="hero__meta">
                <button className="link link--light" onClick={() => navigate(`/customers/${a.customer_id}`)}>{a.customer_name}</button>
                <span>{a.id}</span><span className="tabular">{a.iban}</span>
              </p>
            </div>
            <div className="hero__side">
              <Badge value={a.status} />
              <button className="btn btn--light" onClick={toggleFreeze} disabled={busy}
                title={a.canFreeze ? undefined : "Your policy doesn't allow this. Try it to see the denial."}>
                <IconSnow size={16} /> {a.status === "frozen" ? "Unfreeze account" : "Freeze account"}
              </button>
            </div>
          </section>
          {actionError && <p className="inline-deny">Not done: {actionError.reason}</p>}
          <section className="stats">
            <div><span>Money in, 30 days</span><Money value={a.stats.inflow_30d} currency={a.currency} /></div>
            <div><span>Money out, 30 days</span><Money value={a.stats.outflow_30d} currency={a.currency} /></div>
            <div><span>Transactions</span><strong>{number(a.stats.tx_count)}</strong></div>
            <div><span>Flagged</span><strong>{number(a.stats.flagged)}</strong></div>
            <div><span>Opened</span><strong>{date(a.opened_at)}</strong></div>
          </section>
          <section className="panel">
            <header className="panel__head"><h2>Transactions</h2></header>
            {tx.error && <Denied error={tx.error} what="transactions" />}
            {tx.data && (
              <table className="table table--flush">
                <thead><tr><th>Date</th><th>Description</th><th>Category</th><th>Channel</th><th className="num">Amount</th></tr></thead>
                <tbody>
                  {tx.data.items.map((t) => (
                    <tr key={t.id} className={t.flagged ? "is-flagged" : ""}>
                      <td className="tabular">{date(t.posted_at)}</td>
                      <td>{t.flagged && <IconFlag size={14} />} {t.description}<small className="block muted">{t.counterparty}</small></td>
                      <td>{titleCase(t.category)}</td>
                      <td>{titleCase(t.channel)}</td>
                      <td className="num"><Money value={t.amount} currency={t.currency} signed /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {tx.data && tx.data.items.length === 0 && <Empty>No transactions.</Empty>}
          </section>
        </>
      )}
    </>
  );
}
