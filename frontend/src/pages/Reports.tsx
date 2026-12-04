import { useApi } from "../api";
import { FlowChart, HBars } from "../components/charts";
import { Denied, Loading, PageHeader } from "../components/ui";
import { money, titleCase } from "../format";
import type { Summary } from "../types";

export function Reports() {
  const { data, error, loading } = useApi<Summary>("/api/reports/summary");
  const usd = (v: number) => money(v, "USD", { compact: true });
  return (
    <>
      <PageHeader title="Reports" lead="reporting-svc builds these from accounts-svc, which filters to your scope. Totals in USD at fixed demo rates." />
      {error && <Denied error={error} what="reports" />}
      {loading && !data && <Loading />}
      {data && (
        <div className="grid-2">
          <section className="panel panel--wide">
            <header className="panel__head"><h2>Money in and out, by week</h2>
              <span className="legend"><i className="legend__in" /> In <i className="legend__out" /> Out</span></header>
            <FlowChart rows={data.weeklyFlow} currency="USD" />
          </section>
          <section className="panel">
            <header className="panel__head"><h2>Deposits by region</h2></header>
            <HBars rows={data.byRegion.map((r) => ({ label: r.region, value: Number(r.deposits_usd) }))} format={usd} />
          </section>
          <section className="panel">
            <header className="panel__head"><h2>Card and transfer spend, 30 days</h2></header>
            <HBars rows={data.spendByCategory.slice(0, 8).map((r) => ({ label: titleCase(r.category), value: Number(r.spend_usd) }))} format={usd} />
          </section>
          <section className="panel panel--wide">
            <header className="panel__head"><h2>Balances by product</h2></header>
            <HBars rows={data.byType.filter((t) => Number(t.balance_usd) > 0).map((t) => ({ label: `${titleCase(t.type)} (${t.accounts})`, value: Number(t.balance_usd) }))} format={usd} />
          </section>
        </div>
      )}
    </>
  );
}
