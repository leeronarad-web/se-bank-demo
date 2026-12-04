import { money } from "../format";

// Inflow vs outflow per week: paired columns on a shared zero line.
export function FlowChart({ rows, currency }: { rows: { week: string; inflow: number | null; outflow: number | null }[]; currency: string }) {
  const W = 980, H = 250, pad = { l: 60, r: 12, t: 12, b: 28 };
  const max = Math.max(1, ...rows.flatMap((r) => [Number(r.inflow ?? 0), Number(r.outflow ?? 0)]));
  const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
  const band = iw / Math.max(rows.length, 1);
  const bw = Math.min(18, band / 3);
  const y = (v: number) => pad.t + ih - (v / max) * ih;
  const ticks = [0, 0.5, 1].map((f) => f * max);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Weekly money in and out">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} className="chart__grid" />
          <text x={pad.l - 8} y={y(t) + 4} className="chart__tick" textAnchor="end">{money(t, currency, { compact: true })}</text>
        </g>
      ))}
      {rows.map((r, i) => {
        const x = pad.l + i * band + band / 2;
        const inV = Number(r.inflow ?? 0), outV = Number(r.outflow ?? 0);
        const label = new Date(r.week).toLocaleDateString("en-US", { month: "short", day: "numeric" });
        return (
          <g key={r.week}>
            <rect x={x - bw - 1} y={y(inV)} width={bw} height={pad.t + ih - y(inV)} className="chart__in" rx="2">
              <title>{`Week of ${label}: in ${money(inV, currency)}`}</title>
            </rect>
            <rect x={x + 1} y={y(outV)} width={bw} height={pad.t + ih - y(outV)} className="chart__out" rx="2">
              <title>{`Week of ${label}: out ${money(outV, currency)}`}</title>
            </rect>
            {i % 2 === 0 && <text x={x} y={H - 8} className="chart__tick" textAnchor="middle">{label}</text>}
          </g>
        );
      })}
    </svg>
  );
}

// Horizontal bars with the value at the end: for categories and regions.
export function HBars({ rows, format }: { rows: { label: string; value: number }[]; format: (v: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="hbars">
      {rows.map((r) => (
        <li key={r.label}>
          <span className="hbars__label">{r.label}</span>
          <span className="hbars__track"><span className="hbars__fill" style={{ width: `${(r.value / max) * 100}%` }} /></span>
          <span className="hbars__value">{format(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}
