import { useState } from "react";
import { useAuth } from "react-oidc-context";
import { IconCheck, IconX } from "./icons";

type Kind = "access" | "id";
type Json = Record<string, unknown>;

const TIME_CLAIMS = new Set(["exp", "iat", "nbf", "auth_time"]);

function b64url(part: string): string {
  const b64 = part.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(part.length / 4) * 4, "=");
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function decode(jwt: string | undefined): { header: Json; payload: Json } | null {
  const parts = jwt?.split(".");
  if (!parts || parts.length < 2) return null;
  try {
    return { header: JSON.parse(b64url(parts[0])), payload: JSON.parse(b64url(parts[1])) };
  } catch {
    return null;
  }
}

function showTime(v: unknown) {
  if (typeof v !== "number") return null;
  const d = new Date(v * 1000);
  const mins = Math.round((d.getTime() - Date.now()) / 60000);
  const rel = mins === 0 ? "now" : mins > 0 ? `in ${mins} min` : `${-mins} min ago`;
  return `${d.toLocaleString()} (${rel})`;
}

function Claims({ data }: { data: Json }) {
  return (
    <dl className="token__claims">
      {Object.entries(data).map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>
            <code>{typeof v === "string" ? v : JSON.stringify(v)}</code>
            {TIME_CLAIMS.has(k) && <small>{showTime(v)}</small>}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function TokenPanel({ onClose }: { onClose: () => void }) {
  const { user } = useAuth();
  const [kind, setKind] = useState<Kind>("access");
  const [copied, setCopied] = useState(false);
  const raw = kind === "access" ? user?.access_token : user?.id_token;
  const jwt = decode(raw);
  const exp = typeof jwt?.payload.exp === "number" ? jwt.payload.exp * 1000 : null;
  const expired = exp !== null && exp < Date.now();

  const copy = async () => {
    if (!raw) return;
    await navigator.clipboard.writeText(raw);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <aside className="trace token" aria-label="User token">
      <header className="trace__head">
        <div>
          <h2>User token</h2>
          <p>What Cognito issued for this session. The access token is what the API, the mesh and PlainID receive.</p>
        </div>
        <button className="icon-btn" onClick={onClose} aria-label="Close user token"><IconX /></button>
      </header>

      <div className="token__body">
        <div className="token__bar">
          <div className="seg">
            <button className={kind === "access" ? "is-on" : ""} onClick={() => setKind("access")}>Access token</button>
            <button className={kind === "id" ? "is-on" : ""} onClick={() => setKind("id")}>ID token</button>
          </div>
          {exp !== null && <span className={`token__state ${expired ? "is-expired" : ""}`}>{expired ? "Expired" : "Valid"}</span>}
        </div>

        {!raw && <p className="empty">No {kind === "access" ? "access" : "ID"} token in this session.</p>}
        {raw && !jwt && <p className="empty">This token isn't a readable JWT.</p>}

        {jwt && (
          <>
            <h3>Claims</h3>
            <Claims data={jwt.payload} />
            <h3>Header</h3>
            <Claims data={jwt.header} />
            <h3>
              Encoded
              <button className="btn btn--ghost btn--sm" onClick={copy}>
                {copied ? <><IconCheck size={14} /> Copied</> : "Copy"}
              </button>
            </h3>
            <code className="token__raw">{raw}</code>
          </>
        )}
      </div>
    </aside>
  );
}
