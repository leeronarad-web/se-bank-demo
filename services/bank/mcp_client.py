"""A small synchronous MCP client (streamable HTTP, JSON-RPC 2.0) for assistant-svc.

It talks to the PlainID MCP Gateway with the headers assistant-svc gives it
(the user's own token as Bearer and X-End-User-Token, and the agent's X-Agent-Token when
one is configured), and accepts both plain JSON and
server-sent-event responses, since a gateway may answer either way.
"""
import itertools
import json

import httpx

PROTOCOL_VERSION = "2025-06-18"   # an initialize-handshake version both the SDK and gateways speak


class McpError(Exception):
    """A JSON-RPC error or an unusable response."""

    def __init__(self, message: str, code: int | None = None, http_status: int | None = None):
        super().__init__(message)
        self.message, self.code, self.http_status = message, code, http_status


class McpDenied(McpError):
    """The gateway refused the request at the HTTP level (401/403)."""


def _sse_messages(text: str):
    data: list[str] = []
    for line in text.splitlines() + [""]:
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        elif line == "" and data:
            try:
                yield json.loads("\n".join(data))
            except ValueError:
                pass
            data = []


class McpClient:
    def __init__(self, url: str, headers: dict[str, str], http: httpx.Client):
        self.url, self.http = url, http
        self.headers = {**headers, "Accept": "application/json, text/event-stream"}
        self.session_id: str | None = None
        self.protocol_version = PROTOCOL_VERSION
        self._ids = itertools.count(1)

    def _post(self, method: str, params: dict | None = None, notify: bool = False):
        payload = {"jsonrpc": "2.0", "method": method, **({"params": params} if params is not None else {})}
        msg_id = None if notify else next(self._ids)
        if msg_id is not None:
            payload["id"] = msg_id
        headers = dict(self.headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if method != "initialize":
            headers["MCP-Protocol-Version"] = self.protocol_version
        r = self.http.post(self.url, json=payload, headers=headers)
        if r.status_code in (401, 403):
            raise McpDenied(_reason(r) or f"HTTP {r.status_code}", http_status=r.status_code)
        if r.status_code >= 400:
            raise McpError(_reason(r) or f"HTTP {r.status_code}", http_status=r.status_code)
        if r.headers.get("mcp-session-id"):
            self.session_id = r.headers["mcp-session-id"]
        if notify:
            return None
        if r.headers.get("content-type", "").startswith("text/event-stream"):
            messages = list(_sse_messages(r.text))
        else:
            messages = [r.json()] if r.content else []
        msg = next((m for m in messages if isinstance(m, dict) and m.get("id") == msg_id), None)
        if msg is None:
            raise McpError(f"No response to {method}")
        if "error" in msg:
            err = msg["error"] or {}
            raise McpError(str(err.get("message", "error")), code=err.get("code"))
        return msg.get("result") or {}

    def initialize(self) -> None:
        result = self._post("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "kestrel-assistant", "version": "1.2.2"},
        })
        self.protocol_version = result.get("protocolVersion") or PROTOCOL_VERSION
        self._post("notifications/initialized", notify=True)

    def list_tools(self) -> list[dict]:
        tools, cursor = [], None
        for _ in range(20):   # pages
            result = self._post("tools/list", {"cursor": cursor} if cursor else {})
            tools += result.get("tools") or []
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools

    def call_tool(self, name: str, arguments: dict) -> dict:
        return self._post("tools/call", {"name": name, "arguments": arguments})

    def close(self) -> None:
        if self.session_id:
            try:
                self.http.delete(self.url, headers={**self.headers, "Mcp-Session-Id": self.session_id})
            except httpx.HTTPError:
                pass


def _reason(r: httpx.Response) -> str | None:
    try:
        body = r.json()
    except ValueError:
        return r.text[:200] or None
    if isinstance(body, dict):
        detail = body.get("detail") if isinstance(body.get("detail"), dict) else body
        err = detail.get("error")
        return detail.get("reason") or detail.get("message") or (err.get("message") if isinstance(err, dict) else err)
    return None


def result_payload(result: dict) -> tuple[object, bool]:
    """(payload, is_error) from a tools/call result: structured content if present, else the text parsed as JSON."""
    is_error = bool(result.get("isError"))
    if isinstance(result.get("structuredContent"), dict):
        payload = result["structuredContent"]
        # The SDK wraps non-object return types as {"result": ...}; ours are objects, but unwrap if needed.
        if set(payload) == {"result"} and isinstance(payload["result"], dict):
            payload = payload["result"]
        return payload, is_error
    texts = [c.get("text", "") for c in result.get("content") or [] if c.get("type") == "text"]
    text = "\n".join(texts)
    try:
        return json.loads(text), is_error
    except ValueError:
        return {"text": text}, is_error
