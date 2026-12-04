import { useState } from "react";
import { useApi } from "../api";
import { IconBack, IconSearch } from "../components/icons";
import { Badge, Denied, Empty, Loading, Masked, Money, PageHeader } from "../components/ui";
import { date, fieldLabel, titleCase } from "../format";
import { navigate } from "../router";
import type { Customer, CustomerDetail as Detail } from "../types";

export function Customers() {
  const [q, setQ] = useState("");
  const [segment, setSegment] = useState("");
  const params = new URLSearchParams({ ...(q && { q }), ...(segment && { segment }) });
  const { data, error, loading } = useApi<{ items: Customer[] }>(`/api/customers?${params}`);

  return (
    <>
      <PageHeader title="Customers" lead="Customers in your scope. Personal data you aren't cleared for is masked by the service." />
      <div className="toolbar">
        <label className="search">
          <IconSearch size={16} />
          <input placeholder="Search by name or ID" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search customers" />
        </label>
        <div className="seg" role="group" aria-label="Segment">
          {["", "retail", "business", "private"].map((s) => (
            <button key={s} className={segment === s ? "is-on" : ""} onClick={() => setSegment(s)}>{s ? titleCase(s) : "All"}</button>
          ))}
        </div>
      </div>
      {error && <Denied error={error} what="customers" />}
      {loading && !data && <Loading />}
      {data && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Customer</th><th>Segment</th><th>Region</th><th>Email</th><th>Tax ID</th><th>KYC</th><th>Risk</th><th className="num">Accounts</th></tr></thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id} className="clickable" onClick={() => navigate(`/customers/${c.id}`)}>
                  <td><strong>{c.full_name}</strong><small className="block muted">{c.id}</small></td>
                  <td>{titleCase(c.segment)}</td>
                  <td>{c.region}</td>
                  <td><Masked field="email" value={c.email} masked={c._masked.includes("email")} /></td>
                  <td className="tabular"><Masked field="tax_id" value={c.tax_id} masked={c._masked.includes("tax_id")} /></td>
                  <td><Badge value={c.kyc_status} /></td>
                  <td><Badge value={c.risk_rating} /></td>
                  <td className="num">{c.account_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.items.length === 0 && <Empty>No customers match, or none are in your scope.</Empty>}
        </div>
      )}
    </>
  );
}

export function CustomerDetail({ id }: { id: string }) {
  const { data: c, error, loading } = useApi<Detail>(`/api/customers/${encodeURIComponent(id)}`);
  return (
    <>
      <button className="back" onClick={() => navigate("/customers")}><IconBack size={16} /> Customers</button>
      {error && <Denied error={error} what={`customer ${id}`} />}
      {loading && !c && <Loading />}
      {c && (
        <>
          <PageHeader title={c.full_name}
            lead={<>{c.id}, {titleCase(c.segment)} banking in {c.region}. Relationship manager {c.relationship_manager_name}.</>}
            actions={<><Badge value={c.kyc_status} label={`KYC ${c.kyc_status}`} /><Badge value={c.risk_rating} label={`${titleCase(c.risk_rating)} risk`} /></>} />
          <div className="grid-2">
            <section className="panel">
              <header className="panel__head"><h2>Personal details</h2>
                {c._masked.length > 0 && <small className="muted">{c._masked.length} of 5 fields masked by policy</small>}
              </header>
              <dl className="facts">
                {(["email", "phone", "address", "date_of_birth", "tax_id"] as const).map((f) => (
                  <div key={f}>
                    <dt>{fieldLabel[f]}</dt>
                    <dd><Masked field={f} value={f === "date_of_birth" && !c._masked.includes(f) ? date(c[f]) : c[f]} masked={c._masked.includes(f)} /></dd>
                  </div>
                ))}
              </dl>
            </section>
            <section className="panel">
              <header className="panel__head"><h2>Accounts</h2><small className="muted">From accounts-svc, called as you</small></header>
              {c.accountsError && (
                <p className="inline-deny">accounts-svc refused this call ({c.accountsError.status}): {c.accountsError.reason}</p>
              )}
              <ul className="list">
                {c.accounts.map((a) => (
                  <li key={a.id} className="clickable" onClick={() => navigate(`/accounts/${a.id}`)}>
                    <div><strong>{a.name}</strong><small>{a.id}, {titleCase(a.type)}</small></div>
                    <div className="list__end"><Money value={a.balance} currency={a.currency} />{a.status !== "active" && <Badge value={a.status} />}</div>
                  </li>
                ))}
              </ul>
              {!c.accountsError && c.accounts.length === 0 && <Empty>No accounts in your scope.</Empty>}
            </section>
          </div>
        </>
      )}
    </>
  );
}
