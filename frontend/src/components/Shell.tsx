import { useState, type ReactNode } from "react";
import { useTrace } from "../api";
import { config } from "../config";
import { personaById, personas } from "../personas";
import { navigate } from "../router";
import { can, type Me } from "../scope";
import { AssistantPanel } from "./AssistantPanel";
import { IconActivity, IconChart, IconFlask, IconHome, IconKey, IconLock, IconLogout, IconSend, IconShield, IconSpark, IconSwap, IconUsers, IconWallet } from "./icons";
import { KestrelMark } from "./Kestrel";
import { ScopeRibbon } from "./ScopeRibbon";
import { TokenPanel } from "./TokenPanel";
import { TracePanel } from "./TracePanel";

const NAV = [
  { to: "/", label: "Overview", icon: IconHome, action: null },
  { to: "/customers", label: "Customers", icon: IconUsers, action: "customers.read" },
  { to: "/accounts", label: "Accounts", icon: IconWallet, action: "accounts.read" },
  { to: "/payments", label: "Payments", icon: IconSend, action: "payments.read" },
  { to: "/reports", label: "Reports", icon: IconChart, action: "reports.read" },
  { to: "/audit", label: "Audit log", icon: IconShield, action: "audit.read" },
  { to: "/lab", label: "Access lab", icon: IconFlask, action: null },
] as const;

interface Props {
  me: Me;
  path: string;
  onSwitch: (personaId: string) => void;
  onSignOut: () => void;
  children: ReactNode;
}

export function Shell({ me, path, onSwitch, onSignOut, children }: Props) {
  type Panel = "trace" | "assistant" | "token";
  const [panel, setPanel] = useState<Panel | null>(null);
  // Once opened, the assistant stays mounted (hidden when closed) so the conversation survives
  // switching panels. It lives in component state only.
  const [assistantMounted, setAssistantMounted] = useState(false);
  const toggle = (p: Panel) => {
    if (p === "assistant") setAssistantMounted(true);
    setPanel((cur) => (cur === p ? null : p));
  };
  const [menuOpen, setMenuOpen] = useState(false);
  const trace = useTrace();
  const denials = trace.filter((t) => t.status === 403).length;
  const persona = personaById(me.username);
  const active = (to: string) => (to === "/" ? path === "/" : path === to || path.startsWith(`${to}/`));

  return (
    <div className={`shell ${panel ? "has-trace" : ""} ${panel === "token" || panel === "assistant" ? "has-token" : ""}`}>
      <nav className="rail" aria-label="Main">
        <a className="rail__brand" href="/" onClick={(e) => { e.preventDefault(); navigate("/"); }}>
          <KestrelMark size={30} />
          <span>Kestrel<br /><small>Operations</small></span>
        </a>
        <ul className="rail__nav">
          {NAV.map(({ to, label, icon: Icon, action }) => {
            const locked = action !== null && !can(me, action);
            return (
              <li key={to}>
                <a href={to} className={`rail__link ${active(to) ? "is-active" : ""} ${locked ? "is-locked" : ""}`}
                  aria-current={active(to) ? "page" : undefined}
                  title={locked ? "Not permitted by your policy. Open it to see the denial." : undefined}
                  onClick={(e) => { e.preventDefault(); navigate(to); }}>
                  <Icon /> <span>{label}</span> {locked && <IconLock size={14} />}
                </a>
              </li>
            );
          })}
        </ul>
        <div className="rail__user">
          <button className="rail__me" onClick={() => setMenuOpen((o) => !o)} aria-expanded={menuOpen}>
            <span className="avatar">{(persona?.name ?? me.username).slice(0, 1).toUpperCase()}</span>
            <span className="rail__who">
              <strong>{persona?.name ?? me.username}</strong>
              <small>{persona?.title ?? me.scope.role ?? "No role"}</small>
            </span>
            <IconSwap size={16} />
          </button>
          {menuOpen && (
            <div className="persona-menu" role="menu">
              <p>Switch persona</p>
              {personas.filter((p) => p.id !== me.username).map((p) => (
                <button key={p.id} role="menuitem" onClick={() => onSwitch(p.id)}>
                  <strong>{p.name}</strong><small>{p.title}, {p.region}</small>
                </button>
              ))}
              <button role="menuitem" className="persona-menu__out" onClick={onSignOut}><IconLogout size={16} /> Sign out</button>
            </div>
          )}
        </div>
      </nav>

      <div className="main">
        <div className="topbar">
          <ScopeRibbon me={me} />
          <button className={`trace-btn ${denials ? "has-denials" : ""}`} onClick={() => toggle("trace")} aria-expanded={panel === "trace"}>
            <IconActivity size={16} /> Access trace
            <span className="trace-btn__count">{trace.length}</span>
            {denials > 0 && <span className="trace-btn__deny">{denials} denied</span>}
          </button>
          <button className={`trace-btn ${panel === "assistant" ? "is-on" : ""}`} onClick={() => toggle("assistant")} aria-expanded={panel === "assistant"}>
            <IconSpark size={16} /> Assistant
          </button>
          <button className={`trace-btn ${panel === "token" ? "is-on" : ""}`} onClick={() => toggle("token")} aria-expanded={panel === "token"}>
            <IconKey size={16} /> User token
          </button>
        </div>
        {config.environmentLabel && <div className="envbar">{config.environmentLabel}</div>}
        <main className="content">{children}</main>
      </div>

      {panel === "trace" && <TracePanel onClose={() => setPanel(null)} />}
      {assistantMounted && (
        <div className="panel-slot" hidden={panel !== "assistant"}>
          <AssistantPanel onClose={() => setPanel(null)} />
        </div>
      )}
      {panel === "token" && <TokenPanel onClose={() => setPanel(null)} />}
    </div>
  );
}
