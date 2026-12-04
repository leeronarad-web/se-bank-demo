import { clearTrace, useTrace } from "../api";
import { fieldLabel } from "../format";
import { IconX } from "./icons";

export function TracePanel({ onClose }: { onClose: () => void }) {
  const trace = useTrace();
  return (
    <aside className="trace" aria-label="Access trace">
      <header className="trace__head">
        <div>
          <h2>Access trace</h2>
          <p>Every API call this session and what policy decided.</p>
        </div>
        <button className="icon-btn" onClick={onClose} aria-label="Close access trace"><IconX /></button>
      </header>
      <div className="trace__list">
        {trace.length === 0 && <p className="empty">No calls yet.</p>}
        {trace.map((t) => (
          <div key={t.id} className={`trace__row ${t.status === 403 ? "is-deny" : t.status >= 400 || t.status === 0 ? "is-error" : ""}`}>
            <span className="trace__status">{t.status || "ERR"}</span>
            <div className="trace__what">
              <code>{t.method} {t.path}</code>
              {t.reason && <span className="trace__reason">{t.reason}</span>}
              {t.masked && t.masked.length > 0 && (
                <span className="trace__masked">Masked: {t.masked.map((f) => fieldLabel[f] ?? f).join(", ")}</span>
              )}
            </div>
            <span className="trace__ms">{t.ms} ms</span>
          </div>
        ))}
      </div>
      {trace.length > 0 && <button className="btn btn--ghost trace__clear" onClick={clearTrace}>Clear trace</button>}
    </aside>
  );
}
