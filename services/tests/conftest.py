"""Shared fakes: a REST backend, the real kestrel-mcp server, a PlainID MCP Gateway stand-in, and Bedrock.

    cd services && pip install -r requirements-dev.txt && pytest
"""
import copy
import json
import os
import socket
import sys
import threading
import time
from dataclasses import dataclass, field

# Settings are read at import time: configure before importing the bank package.
os.environ.update({
    "JWT_VERIFY": "false",
    "SERVICE_AUTH_MODE": "header",
    "DATABASE_URL": "postgresql://nobody@127.0.0.1:1/none",
    "SERVICE_URLS": json.dumps({
        "accounts-svc": "http://accounts.test", "customers-svc": "http://customers.test",
        "payments-svc": "http://payments.test", "reporting-svc": "http://reporting.test"}),
})
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402

from bank import audit  # noqa: E402
from bank.services import mcp_server  # noqa: E402


def user_token(username: str = "alice_analyst") -> str:
    return jwt.encode({"username": username, "token_use": "access", "cognito:groups": ["analyst"]},
                      "test-only", algorithm="HS256")


# ---------- fake REST backend (the /api services behind kestrel-mcp) ----------

@dataclass
class FakeRest:
    calls: list = field(default_factory=list)
    deny: dict = field(default_factory=dict)       # path -> (status, body)
    accounts: int = 3

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append({"host": request.url.host, "path": request.url.path,
                           "query": dict(request.url.params), "authorization": request.headers.get("authorization")})
        path = request.url.path
        if path in self.deny:
            status, body = self.deny[path]
            return httpx.Response(status, json=body)
        if path == "/api/me":
            return httpx.Response(200, json={"username": "alice_analyst", "scope": {"role": "analyst", "regions": ["US"]}})
        if path == "/api/payments":
            return httpx.Response(200, json={"items": [{"id": "PAY-000901", "amount": 2400.0, "currency": "USD",
                                                        "status": "pending_approval"}], "scope": {}})
        if path == "/api/accounts":
            return httpx.Response(200, json={"items": [{"id": f"US-{1000 + i}"} for i in range(self.accounts)], "scope": {}})
        if path == "/api/reports/summary":
            return httpx.Response(200, json={"byRegion": [{"region": "US", "deposits": 1000}], "flaggedCount": 2, "scope": {}})
        if path.startswith("/api/customers/"):
            return httpx.Response(200, json={"id": path.rsplit("/", 1)[1], "full_name": "Ada Park", "email": "a***@x",
                                             "_masked": ["email"], "accounts": []})
        if path == "/api/reports/audit":
            return httpx.Response(200, json={"items": []})
        return httpx.Response(404, json={"error": "not_found", "reason": f"{path} not found"})


@pytest.fixture
def rest(monkeypatch):
    fake = FakeRest()
    monkeypatch.setattr(mcp_server, "transport", httpx.MockTransport(fake.handler))
    return fake


# ---------- the real kestrel-mcp server, on a local port ----------

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def mcp_url():
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(mcp_server.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "kestrel-mcp did not start"
    yield f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    thread.join(timeout=5)


# ---------- PlainID MCP Gateway stand-in ----------

@dataclass
class FakeMcpGateway:
    """Behaves like the PlainID MCP Gateway in front of kestrel-mcp:
    - tools keep their names (no prefix); policy drops the hidden ones from tools/list;
    - a refused tools/call is a JSON-RPC error, an HTTP 403 or an isError result (all three are handled);
    - forwards Authorization, X-End-User-Token and X-Agent-Token to kestrel-mcp (its headersToForward);
    - lists tools from kestrel-mcp without a user token at startup (list_at_startup)."""
    upstream: str
    hidden: set = field(default_factory=set)        # tool names dropped from tools/list
    refuse: dict = field(default_factory=dict)      # tool -> "jsonrpc" | "http403" | "iserror"
    requests: list = field(default_factory=list)

    FORWARD = ("authorization", "x-end-user-token", "x-agent-token", "content-type", "accept",
               "mcp-protocol-version", "mcp-session-id")

    def __post_init__(self):
        self.http = httpx.Client(timeout=10)

    def list_at_startup(self) -> list:
        """What the real gateway does on start: initialize and tools/list, with no user."""
        from bank.mcp_client import McpClient
        c = McpClient(self.upstream, {}, self.http)
        c.initialize()
        return c.list_tools()

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append({"method": body.get("method"), "params": copy.deepcopy(body.get("params")),
                              "authorization": request.headers.get("authorization"),
                              "end_user_token": request.headers.get("x-end-user-token"),
                              "agent_token": request.headers.get("x-agent-token")})
        if body.get("method") == "tools/call":
            name = body["params"]["name"]
            how = self.refuse.get(name)
            if name in self.hidden or how == "jsonrpc":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "error": {
                    "code": -32603, "message": "Access Denied: tool not permitted by policy"}})
            if how == "http403":
                return httpx.Response(403, json={"error": "forbidden", "reason": "PlainID denied the tool call"})
            if how == "iserror":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
                    "isError": True, "content": [{"type": "text", "text": "Unauthorized: tool not permitted"}]}})
        forward = {k: v for k, v in request.headers.items() if k.lower() in self.FORWARD}
        r = self.http.post(self.upstream, content=json.dumps(body), headers=forward)
        if body.get("method") == "tools/list" and r.status_code == 200:
            msg = r.json()
            msg["result"]["tools"] = [t for t in msg["result"]["tools"] if t["name"] not in self.hidden]
            return httpx.Response(200, json=msg)
        return httpx.Response(r.status_code, content=r.content, headers={"content-type": r.headers.get("content-type", "application/json")})

    def calls(self, method: str = "tools/call") -> list:
        return [r for r in self.requests if r["method"] == method]

# ---------- Bedrock stand-in ----------

def tool_turn(*tools, reasoning: bool = False) -> list:
    """A model turn that calls tools: (name, input) pairs."""
    events, i = [{"messageStart": {"role": "assistant"}}], 0
    if reasoning:
        events += [{"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoningContent": {"text": "thinking"}}}},
                   {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoningContent": {"signature": "sig-1"}}}},
                   {"contentBlockStop": {"contentBlockIndex": 0}}]
        i = 1
    for n, (name, args) in enumerate(tools):
        idx = i + n
        events += [{"contentBlockStart": {"contentBlockIndex": idx, "start": {"toolUse": {"toolUseId": f"t{idx}-{name}", "name": name}}}},
                   {"contentBlockDelta": {"contentBlockIndex": idx, "delta": {"toolUse": {"input": json.dumps(args)}}}},
                   {"contentBlockStop": {"contentBlockIndex": idx}}]
    return events + [{"messageStop": {"stopReason": "tool_use"}}]


def text_turn(text: str) -> list:
    half = len(text) // 2
    return [{"messageStart": {"role": "assistant"}},
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": text[:half]}}},
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": text[half:]}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            {"messageStop": {"stopReason": "end_turn"}}]


class FakeBedrock:
    def __init__(self, turns):
        self.turns = turns   # list of turns, or a callable(call_index) -> turn
        self.calls: list = []

    def converse_stream(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        n = len(self.calls) - 1
        turn = self.turns(n) if callable(self.turns) else self.turns[n]
        return {"stream": iter(turn)}


@pytest.fixture
def audit_rows(monkeypatch):
    rows = []
    monkeypatch.setattr(audit, "record", lambda *a, **kw: rows.append({"args": a, "kw": kw}))
    return rows
