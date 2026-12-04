import { fieldLabel, money } from "../format";
import type { Me } from "../scope";

function sourceLabel(src: string) {
  if (src === "plainid") return "PlainID";
  if (src === "plainid-unavailable") return "PlainID unreachable, access closed";
  return "Built-in demo rules";
}

export function ScopeRibbon({ me }: { me: Me }) {
  const s = me.scope;
  const regions = s.regions === null ? "All regions" : s.regions.length ? s.regions.join(", ") : "None";
  const privateBanking = s.classifications === null || s.classifications.includes("private");
  const masked = s.maskedFields;
  const pii = masked.length === 0 ? "Shown in full"
    : masked.length === 5 ? "Masked"
    : `Masked: ${masked.map((f) => fieldLabel[f]).join(", ")}`;
  const items: [string, string, boolean][] = [
    ["Regions", regions, s.regions === null || s.regions.length > 0],
    ["Private banking", privateBanking ? "Included" : "Not included", privateBanking],
    ["Personal data", pii, masked.length === 0],
    ["Approval limit", s.actions.includes("payments.approve") ? money(s.approvalLimit, "USD", { compact: s.approvalLimit >= 100000 }) : "Can't approve", s.actions.includes("payments.approve")],
  ];
  return (
    <section className="ribbon" aria-label="Your access">
      <span className="ribbon__title">Your access</span>
      {items.map(([k, v, open]) => (
        <span key={k} className={`ribbon__item ${open ? "" : "is-limited"}`}>
          <span className="ribbon__key">{k}</span> {v}
        </span>
      ))}
      <span className={`ribbon__source ${s.source === "plainid" ? "is-plainid" : ""}`}>Policy: {sourceLabel(s.source)}</span>
    </section>
  );
}
