import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useAuth } from "react-oidc-context";
import { apiUrl, recordTrace } from "../api";
import { IconLock, IconSend, IconX } from "./icons";

interface ToolEvent {
  name: string;
  status: "ok" | "denied" | "error" | "limit";
  layer?: "gateway" | "tool" | "api";   // gateway/tool: PlainID tool policy; api: data access
  reason?: string;
}

interface Turn {
  role: "user" | "assistant";
  text: string;
  tools: ToolEvent[];
  error?: string;
  pending?: boolean;
}

const EXAMPLES = [
  "What am I allowed to see and do?",
  "Which payments are waiting for approval, and can I approve them?",
  "Summarize deposits and lending by region.",
  "Show the latest denied actions in the audit log.",
];

const TOOL_STATUS: Record<ToolEvent["status"], number> = { ok: 200, denied: 403, error: 500, limit: 429 };

function chipTitle(t: ToolEvent) {
  if (t.status === "denied") return `${t.layer === "api" ? "Data access denied" : "Tool not permitted by PlainID policy"}: ${t.reason ?? ""}`;
  if (t.status === "ok") return "Permitted by PlainID tool policy and called as you";
  return t.reason ?? t.status;
}

export function AssistantPanel({ onClose }: { onClose: () => void }) {
  const auth = useAuth();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns]);

  // Update the assistant turn being streamed (always the last one).
  const patchLast = (fn: (t: Turn) => Turn) =>
    setTurns((all) => all.map((t, i) => (i === all.length - 1 ? fn(t) : t)));

  async function ask(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    const history = [...turns.filter((t) => !t.error && t.text), { role: "user" as const, text: q, tools: [] }];
    setTurns([...turns, { role: "user", text: q, tools: [] }, { role: "assistant", text: "", tools: [], pending: true }]);
    setDraft("");
    setBusy(true);
    const controller = new AbortController();
    abort.current = controller;
    const started = performance.now();
    const path = "/api/assistant/chat";
    let status = 0;
    try {
      // The current access token, read per message and never stored.
      const res = await fetch(apiUrl(path), {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${auth.user?.access_token ?? ""}` },
        body: JSON.stringify({ messages: history.map((t) => ({ role: t.role, content: t.text })) }),
      });
      status = res.status;
      if (!res.ok || !res.body) {
        let reason = `HTTP ${res.status}`;
        try {
          const b = await res.json();
          const d = b?.detail && typeof b.detail === "object" ? b.detail : b;
          reason = d?.reason ?? d?.error ?? reason;
        } catch { /* not JSON */ }
        if (res.status === 403 && reason === `HTTP 403`) reason = "Denied before reaching the assistant (mesh / PlainID authorizer)";
        recordTrace({ method: "POST", path, status, ms: Math.round(performance.now() - started), reason });
        patchLast((t) => ({ ...t, pending: false, error: reason }));
        return;
      }
      recordTrace({ method: "POST", path, status, ms: Math.round(performance.now() - started) });

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let cut;
        while ((cut = buffer.indexOf("\n\n")) >= 0) {
          const chunk = buffer.slice(0, cut);
          buffer = buffer.slice(cut + 2);
          const event = /^event: (.*)$/m.exec(chunk)?.[1];
          const data = /^data: (.*)$/m.exec(chunk)?.[1];
          if (!event || !data) continue;
          const d = JSON.parse(data);
          if (event === "text") patchLast((t) => ({ ...t, text: t.text + d.delta }));
          else if (event === "tool") {
            const tool: ToolEvent = { name: d.name, status: d.status, layer: d.layer, reason: d.reason };
            patchLast((t) => ({ ...t, tools: [...t.tools, tool] }));
            recordTrace({ method: "TOOL", path: d.name, status: TOOL_STATUS[tool.status] ?? 0, ms: 0,
              reason: tool.status === "ok" ? undefined : chipTitle(tool) });
          } else if (event === "error") patchLast((t) => ({ ...t, error: d.reason }));
        }
      }
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        recordTrace({ method: "POST", path, status, ms: Math.round(performance.now() - started), reason: (e as Error).message });
        patchLast((t) => ({ ...t, error: `Network error: ${(e as Error).message}` }));
      }
    } finally {
      patchLast((t) => ({ ...t, pending: false }));
      setBusy(false);
      abort.current = null;
    }
  }

  const submit = (e: FormEvent) => { e.preventDefault(); void ask(draft); };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void ask(draft); }
  };

  return (
    <aside className="trace assistant" aria-label="Assistant">
      <header className="trace__head">
        <div>
          <h2>Assistant</h2>
          <p>Answers from the bank data you're allowed to see. PlainID decides which tools it may use.</p>
        </div>
        <div className="assistant__head-actions">
          {turns.length > 0 && !busy && <button className="btn btn--ghost btn--sm" onClick={() => setTurns([])}>Clear</button>}
          <button className="icon-btn" onClick={onClose} aria-label="Close assistant"><IconX /></button>
        </div>
      </header>

      <div className="assistant__log" aria-live="polite">
        {turns.length === 0 && (
          <div className="assistant__examples">
            <p>Try asking:</p>
            {EXAMPLES.map((q) => <button key={q} onClick={() => void ask(q)}>{q}</button>)}
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className={`assistant__turn assistant__turn--${t.role}`}>
            {t.tools.length > 0 && (
              <div className="assistant__tools">
                {t.tools.map((tool, j) => (
                  <span key={j} className={`chip chip--${tool.status}`} title={chipTitle(tool)}>
                    {tool.status === "denied" && <IconLock size={12} />}
                    {tool.name}
                    {tool.status === "denied" && <small>{tool.layer === "api" ? "data denied" : "not permitted"}</small>}
                  </span>
                ))}
              </div>
            )}
            {t.text && <div className="assistant__text">{t.text}</div>}
            {t.pending && !t.text && <div className="assistant__thinking"><span className="loading__bar" />Working…</div>}
            {t.error && <div className="assistant__error">{t.error}</div>}
          </div>
        ))}
        <div ref={end} />
      </div>

      <form className="assistant__form" onSubmit={submit}>
        <textarea value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={onKey} rows={2} maxLength={4000}
          placeholder="Ask about customers, accounts, payments…" aria-label="Your question" disabled={busy} />
        <button className="btn" type="submit" disabled={busy || !draft.trim()} aria-label="Send"><IconSend size={16} /></button>
      </form>
    </aside>
  );
}
