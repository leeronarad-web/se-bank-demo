import { useApi } from "../api";
import { FlowChart } from "../components/charts";
import { IconFlag } from "../components/icons";
import { Badge, Empty, Loading, Money, PageHeader } from "../components/ui";
import { date, number, relative } from "../format";
import { personaById } from "../personas";
import { navigate } from "../router";
import { can, useScope } from "../scope";
import type { Payment, Summary } from "../types";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export function Overview() {
  const { me } = useScope();
  const reports = can(me, "reports.read");
  const payments = can(me, "payments.read");
  const summary = useApi<Summary>(reports ? "/api/reports/summary" : null);
  const pending = useApi<{ items: Payment[] }>(payments ? "/api/payments?status=pending_approval" : null);
  const accounts = useApi<{ items: unknown[] }>(!reports && can(me, "accounts.read") ? "/api/accounts" : null);
  const name = personaById(me?.username)?.name.split(" ")[0] ?? me?.username;
  const nothing = !me?.scope.actions.length;

  return (
    <>
      <PageHeader title={`${greeting()}, ${name}`}
        lead={date(new Date().toISOString())} />

      {nothing && (
        <div className="callout">
          <h2>Your account has no banking role</h2>
          <p>Every page will refuse you, which is exactly what policy should do. Try the menu anyway to see each
            denial, or open the Access lab.</p>
        </div>
      )}

      {[summary, pending, accounts].some((r) => r.loading && !r.data) && <Loading label="Loading your book" />}

      {summary.data && (
        <section className="kpis" aria-label="Book in your scope">
          {summary.data.byRegion.map((r) => (
            <article key={r.region} className="kpi">
              <span className="kpi__label">{r.region} deposits</span>
              <Money value={r.deposits} currency={r.currency} compact serif />
              <span className="kpi__sub">{number(r.accounts)} accounts, <Money value={r.lending} currency={r.currency} compact /> lending</span>
            </article>
          ))}
          <article className="kpi kpi--alert">
            <span className="kpi__label">Flagged transactions</span>
            <span className="money money--serif">{number(summary.data.flaggedCount)}</span>
            <span className="kpi__sub">Awaiting fraud review</span>
          </article>
        </section>
      )}

      {!reports && accounts.data && (
        <section className="kpis">
          <article className="kpi">
            <span className="kpi__label">Accounts you can see</span>
            <span className="money money--serif">{number(accounts.data.items.length)}</span>
            <span className="kpi__sub">Reports aren't part of your role</span>
          </article>
        </section>
      )}

      <div className="grid-2">
        {summary.data && (
          <section className="panel panel--wide">
            <header className="panel__head">
              <h2>Money in and out, last 12 weeks</h2>
              <span className="legend"><i className="legend__in" /> In <i className="legend__out" /> Out <small>USD at demo rates</small></span>
            </header>
            <FlowChart rows={summary.data.weeklyFlow} currency="USD" />
          </section>
        )}

        {payments && (
          <section className="panel">
            <header className="panel__head">
              <h2>Waiting for approval</h2>
              <button className="link" onClick={() => navigate("/payments")}>All payments</button>
            </header>
            {pending.data && pending.data.items.length === 0 && <Empty>Nothing waiting.</Empty>}
            <ul className="list">
              {pending.data?.items.slice(0, 5).map((p) => (
                <li key={p.id}>
                  <div>
                    <strong>{p.beneficiary_name}</strong>
                    <small>{p.id} from {p.from_account}, raised by {p.created_by} {relative(p.created_at)}</small>
                  </div>
                  <div className="list__end">
                    <Money value={p.amount} currency={p.currency} />
                    {p.canApprove ? <Badge value="active" label="You can approve" /> : <small className="muted">{p.approveBlockedReason}</small>}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}

        {summary.data && summary.data.flagged.length > 0 && (
          <section className="panel">
            <header className="panel__head"><h2>Latest flagged</h2></header>
            <ul className="list">
              {summary.data.flagged.slice(0, 5).map((t) => (
                <li key={t.id}>
                  <div>
                    <strong><IconFlag size={14} /> {t.description}</strong>
                    <small>
                      <button className="link" onClick={() => navigate(`/accounts/${t.account_id}`)}>{t.account_id}</button>, {date(t.posted_at)}
                    </small>
                  </div>
                  <Money value={t.amount} currency={t.currency} signed />
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </>
  );
}
