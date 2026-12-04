import { useState } from "react";
import { useApi } from "../api";
import { Badge, Denied, Empty, Loading, PageHeader } from "../components/ui";
import { date } from "../format";
import type { AuditEvent } from "../types";

export function Audit() {
  const [outcome, setOutcome] = useState("");
  const { data, error, loading } = useApi<{ items: AuditEvent[] }>(`/api/reports/audit?limit=200${outcome ? `&outcome=${outcome}` : ""}`);
  return (
    <>
      <PageHeader title="Audit log" lead="Decisions the services recorded, including service-to-service calls they refused." />
      <div className="toolbar">
        <div className="seg" role="group" aria-label="Outcome">
          {[["", "All"], ["permit", "Permitted"], ["deny", "Denied"]].map(([v, l]) => (
            <button key={v} className={outcome === v ? "is-on" : ""} onClick={() => setOutcome(v)}>{l}</button>
          ))}
        </div>
      </div>
      {error && <Denied error={error} what="the audit log" />}
      {loading && !data && <Loading />}
      {data && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>When</th><th>Who</th><th>Service</th><th>Action</th><th>Resource</th><th>Outcome</th><th>Details</th></tr></thead>
            <tbody>
              {data.items.map((e) => (
                <tr key={e.id}>
                  <td className="tabular">{date(e.at, true)}</td>
                  <td>{e.actor}<small className="block muted">{e.actor_type}</small></td>
                  <td>{e.service}</td>
                  <td><code>{e.action}</code></td>
                  <td>{e.resource}</td>
                  <td><Badge value={e.outcome} label={e.outcome === "permit" ? "Permitted" : "Denied"} /></td>
                  <td className="details">{Object.entries(e.details).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : String(v)}`).join("; ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.items.length === 0 && <Empty>No events.</Empty>}
        </div>
      )}
    </>
  );
}
