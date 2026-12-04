import type { ReactNode } from "react";
import type { ApiError } from "../api";
import { fieldLabel, money, titleCase } from "../format";
import { IconLock } from "./icons";

export function Money({ value, currency, compact, signed, serif }: {
  value: number | string | null | undefined; currency?: string; compact?: boolean; signed?: boolean; serif?: boolean;
}) {
  const n = Number(value ?? 0);
  const cls = ["money", serif ? "money--serif" : "", signed ? (n < 0 ? "is-debit" : "is-credit") : ""].join(" ");
  const text = money(Math.abs(n), currency, { compact });
  return <span className={cls}>{signed ? (n < 0 ? "−" : "+") : n < 0 ? "−" : ""}{text}</span>;
}

const STATUS_TONE: Record<string, string> = {
  active: "ok", verified: "ok", approved: "ok", low: "ok", permit: "ok",
  pending_approval: "warn", pending: "warn", medium: "warn",
  frozen: "cold", private: "brass", rejected: "bad", expired: "bad", high: "bad", deny: "bad", closed: "muted",
};

export function Badge({ value, label }: { value: string; label?: string }) {
  return <span className={`badge badge--${STATUS_TONE[value] ?? "muted"}`}>{label ?? titleCase(value)}</span>;
}

export function Masked({ field, value, masked }: { field: string; value: ReactNode; masked: boolean }) {
  if (!masked) return <>{value}</>;
  return (
    <span className="masked" title={`${fieldLabel[field] ?? field} is masked by policy`}>
      <IconLock size={13} /> {value}
    </span>
  );
}

export function Denied({ error, what }: { error: ApiError; what: string }) {
  if (error.status === 403) {
    return (
      <div className="denied" role="status">
        <span className="denied__icon"><IconLock size={22} /></span>
        <div>
          <h2>You don't have access to {what}</h2>
          <p>{error.reason}</p>
          <dl className="denied__facts">
            {error.action && (<><dt>Action</dt><dd><code>{error.action}</code></dd></>)}
            <dt>Decided by</dt><dd>{error.decidedBy ?? "Mesh / PlainID authorizer"}</dd>
            <dt>HTTP status</dt><dd>403</dd>
          </dl>
        </div>
      </div>
    );
  }
  return (
    <div className="denied denied--error" role="alert">
      <div>
        <h2>{what[0].toUpperCase() + what.slice(1)} couldn't be loaded</h2>
        <p>{error.reason} {error.status ? `(HTTP ${error.status})` : ""}</p>
      </div>
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return <div className="loading" aria-live="polite"><span className="loading__bar" />{label}…</div>;
}

export function PageHeader({ title, lead, actions }: { title: string; lead?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {lead && <p className="page-head__lead">{lead}</p>}
      </div>
      {actions && <div className="page-head__actions">{actions}</div>}
    </header>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}
