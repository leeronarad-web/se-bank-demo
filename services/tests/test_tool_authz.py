"""ASSISTANT_TOOL_AUTHZ=plainid: assistant-svc prepares the eligible toolset per question (token/v3),
rechecks every call (permit-deny/v3) and executes only on PERMIT. Fake PlainID runtime, fake Bedrock,
the real kestrel-mcp (called directly) and a fake REST backend."""
import dataclasses
import json
import logging
from dataclasses import dataclass, field

import httpx
import pytest
from fastapi.testclient import TestClient

from bank import tool_authz
from bank.services import assistant
from conftest import FakeBedrock, text_turn, tool_turn, user_token
from test_assistant import events, of, tool_results

RUNTIME = "http://plainid-plainid-paa-runtime.plainid/api"
ALL_TOOLS = sorted(assistant.KNOWN_TOOLS)


@dataclass
class FakeRuntime:
    """The PlainID runtime's token/v3 and permit-deny/v3 endpoints."""
    eligible: set = field(default_factory=set)      # tools listed by token/v3
    permit: set = field(default_factory=set)        # tools that get PERMIT from permit-deny/v3
    fail: str | None = None                         # None | "prepare" | "check" | "both"
    how: str = "http500"                            # "http500" | "connect" | "garbage"
    requests: list = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        kind = "prepare" if request.url.path.endswith("/runtime/token/v3") else \
            "check" if request.url.path.endswith("/runtime/permit-deny/v3") else "other"
        self.requests.append({"kind": kind, "path": request.url.path, "body": body,
                              "authorization": request.headers.get("authorization")})
        if self.fail in (kind, "both"):
            if self.how == "connect":
                raise httpx.ConnectError("refused")
            if self.how == "garbage":
                return httpx.Response(200, json={"unexpected": True})
            return httpx.Response(500, json={"error": "boom"})
        if kind == "prepare":
            access = [{"resourceType": "tools", "path": t, "actions": [{"action": "call"}]} for t in sorted(self.eligible)]
            access.append({"resourceType": "bank_action", "path": "payments.approve"})   # other asset types ignored
            return httpx.Response(200, json={"response": [{"access": access}]})
        if kind == "check":
            tool = body["listOfResources"][0]["resources"][0]["path"]
            return httpx.Response(200, json={"result": "PERMIT" if tool in self.permit else "DENY"})
        return httpx.Response(404)

    def of(self, kind):
        return [r for r in self.requests if r["kind"] == kind]


@dataclass
class Recorder:
    """Passes assistant-svc's MCP requests straight to the real kestrel-mcp and records them."""
    upstream: str
    requests: list = field(default_factory=list)

    def __post_init__(self):
        self.http = httpx.Client(timeout=10)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content).get("method"))
        r = self.http.post(self.upstream, content=request.content,
                           headers={k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")})
        return httpx.Response(r.status_code, content=r.content,
                              headers={"content-type": r.headers.get("content-type", "application/json")})


@pytest.fixture
def setup(monkeypatch, mcp_url, rest, audit_rows):
    runtime = FakeRuntime()
    mcp = Recorder(mcp_url)
    monkeypatch.setattr(tool_authz, "http", httpx.Client(transport=httpx.MockTransport(runtime.handler)))
    monkeypatch.setattr(assistant, "mcp_http", httpx.Client(transport=httpx.MockTransport(mcp.handler)))
    monkeypatch.setattr(assistant, "settings", dataclasses.replace(
        assistant.settings, tool_authz="plainid", mcp_url=mcp_url, bedrock_model_id="test-model", agent_token="",
        plainid_tools_runtime_url=RUNTIME, plainid_client_id="scope-client-id",
        assistant_tools_asset="tools", assistant_tools_action="call"))
    assistant._calls.clear()

    def run(turns, token=None, expect=200):
        fake = FakeBedrock(turns)
        monkeypatch.setattr(assistant, "_bedrock", fake)
        r = TestClient(assistant.app).post("/api/assistant/chat",
                                           json={"messages": [{"role": "user", "content": "What payments are waiting?"}]},
                                           headers={"Authorization": f"Bearer {token or user_token()}"})
        assert r.status_code == expect, r.text
        return fake, events(r.text) if expect == 200 else r
    return runtime, mcp, rest, run


def offered(bedrock_call: dict) -> list[str]:
    return sorted(t["toolSpec"]["name"] for t in (bedrock_call.get("toolConfig") or {}).get("tools", []))


# ---------- prepare: the eligible toolset ----------

def test_only_eligible_tools_are_offered(setup):
    runtime, mcp, rest, run = setup
    runtime.eligible = {"list_payments", "get_my_access", "not_a_kestrel_tool"}
    token = user_token("carol_support")
    fake, evts = run([text_turn("ok")], token=token)
    start = of(evts, "start")[0]
    assert start["tools"] == ["get_my_access", "list_payments"]
    assert start["notPermitted"] == [t for t in assistant.KNOWN_TOOLS if t not in {"get_my_access", "list_payments"}]
    assert offered(fake.calls[0]) == ["get_my_access", "list_payments"]          # no "NOT PERMITTED" stubs
    prep = runtime.of("prepare")
    assert len(prep) == 1 and prep[0]["path"] == "/api/runtime/token/v3"
    assert prep[0]["body"] == {"clientId": "scope-client-id", "clientSecret": ""}
    assert prep[0]["authorization"] == f"Bearer {token}"


def test_prepared_per_question(setup):
    runtime, _, _, run = setup
    runtime.eligible = {"list_payments"}
    run([text_turn("ok")])
    run([text_turn("ok")])
    assert len(runtime.of("prepare")) == 2


@pytest.mark.parametrize("prepare_fails", [False, True])
def test_empty_toolset_is_plain_chat(setup, prepare_fails):
    runtime, mcp, rest, run = setup
    runtime.eligible = set()
    if prepare_fails:
        runtime.fail = "prepare"          # a runtime error at prepare = no tools (fail closed)
    fake, evts = run([text_turn("I can answer, but without bank data.")])
    assert of(evts, "start")[0] == {"tools": [], "notPermitted": list(assistant.KNOWN_TOOLS)}
    assert "toolConfig" not in fake.calls[0]                                       # no tools offered at all
    assert of(evts, "error") == [] and of(evts, "tool") == []
    assert "".join(d["delta"] for d in of(evts, "text")) == "I can answer, but without bank data."
    assert of(evts, "done") == [{"toolsUsed": [], "deniedTools": []}]
    assert "tools/call" not in mcp.requests and rest.calls == []


# ---------- recheck: every invocation ----------

def test_permit_executes(setup):
    runtime, mcp, rest, run = setup
    runtime.eligible = runtime.permit = {"list_payments"}
    token = user_token()
    fake, evts = run([tool_turn(("list_payments", {"status": "pending_approval"})),
                      text_turn("One payment is waiting.")], token=token)
    assert of(evts, "tool") == [{"name": "list_payments", "input": {"status": "pending_approval"}, "status": "ok"}]
    check = runtime.of("check")
    assert len(check) == 1 and check[0]["path"] == "/api/runtime/permit-deny/v3"
    assert check[0]["authorization"] == f"Bearer {token}"
    assert check[0]["body"] == {"clientId": "scope-client-id", "clientSecret": "", "listOfResources": [
        {"resourceType": "tools", "resources": [{"path": "list_payments", "actions": [{"action": "call"}]}]}]}
    assert mcp.requests.count("tools/call") == 1
    assert [c["path"] for c in rest.calls] == ["/api/payments"]
    assert {c["authorization"] for c in rest.calls} == {f"Bearer {token}"}       # still the user's own token
    assert tool_results(fake.calls[1])[0]["status"] == "success"


def test_every_call_is_rechecked(setup):
    runtime, _, rest, run = setup
    runtime.eligible = runtime.permit = {"get_my_access"}
    run([tool_turn(("get_my_access", {}), ("get_my_access", {})), tool_turn(("get_my_access", {})), text_turn("ok")])
    assert len(runtime.of("check")) == 3 and len(rest.calls) == 3


def test_deny_does_not_execute_and_chat_continues(setup):
    runtime, mcp, rest, run = setup
    runtime.eligible = {"get_reports_summary", "list_payments"}   # listed at prepare...
    runtime.permit = {"list_payments"}                            # ...but the recheck denies reports
    fake, evts = run([tool_turn(("get_reports_summary", {}), ("list_payments", {})),
                      text_turn("Policy denied the reports; one payment is waiting.")])
    tools = of(evts, "tool")
    assert tools[0]["name"] == "get_reports_summary" and tools[0]["status"] == "denied"
    assert tools[0]["layer"] == "tool" and "not permitted by policy" in tools[0]["reason"]
    assert tools[1]["status"] == "ok"
    results = tool_results(fake.calls[1])
    assert results[0]["status"] == "error"
    assert results[0]["content"][0]["json"] == {"denied": True, "reason": "get_reports_summary: not permitted by policy."}
    assert [c["path"] for c in rest.calls] == ["/api/payments"]   # no backend call for the denied tool
    assert mcp.requests.count("tools/call") == 1
    assert len(fake.calls) == 2 and of(evts, "error") == []
    assert of(evts, "done")[0]["deniedTools"][0]["name"] == "get_reports_summary"


@pytest.mark.parametrize("how", ["http500", "connect", "garbage"])
def test_runtime_error_at_check_is_deny(setup, how):
    runtime, mcp, rest, run = setup
    runtime.eligible = runtime.permit = {"list_payments"}
    runtime.fail, runtime.how = "check", how
    fake, evts = run([tool_turn(("list_payments", {})), text_turn("I couldn't check that.")])
    tool = of(evts, "tool")[0]
    assert tool["status"] == "denied" and tool["layer"] == "tool"
    assert rest.calls == [] and "tools/call" not in mcp.requests
    assert tool_results(fake.calls[1])[0]["content"][0]["json"]["denied"] is True
    assert of(evts, "done")


def test_tool_not_offered_is_denied_without_a_call(setup):
    runtime, mcp, rest, run = setup
    runtime.eligible = runtime.permit = {"list_payments"}
    fake, evts = run([tool_turn(("get_audit_events", {})), text_turn("Not permitted.")])
    tool = of(evts, "tool")[0]
    assert tool["status"] == "denied" and tool["layer"] == "tool"
    assert runtime.of("check") == [] and rest.calls == [] and "tools/call" not in mcp.requests


def test_decisions_are_logged_without_tokens(setup, caplog):
    runtime, _, _, run = setup
    runtime.eligible = {"list_payments", "get_my_access"}
    runtime.permit = {"list_payments"}
    token = user_token("carol_support")
    with caplog.at_level(logging.INFO, logger="bank.tool_authz"):
        run([tool_turn(("list_payments", {}), ("get_my_access", {})), text_turn("ok")], token=token)
    lines = [r.getMessage() for r in caplog.records if r.name == "bank.tool_authz"]
    assert any("tool=list_payments decision=PERMIT user=carol_support" in m for m in lines)
    assert any("tool=get_my_access decision=DENY user=carol_support" in m for m in lines)
    assert all(token not in m and "Bearer" not in m for m in lines)


def test_not_configured_without_runtime_url(setup, monkeypatch):
    *_, run = setup
    monkeypatch.setattr(assistant, "settings", dataclasses.replace(assistant.settings, plainid_tools_runtime_url=""))
    assert run([], expect=503)[1].json()["detail"]["reason"] == "assistant not configured"


def test_asset_type_and_action_are_settings(setup, monkeypatch):
    runtime, _, _, run = setup
    monkeypatch.setattr(assistant, "settings", dataclasses.replace(
        assistant.settings, assistant_tools_asset="tools", assistant_tools_action="invoke"))
    runtime.eligible = runtime.permit = {"get_my_access"}
    run([tool_turn(("get_my_access", {})), text_turn("ok")])
    assert runtime.of("check")[0]["body"]["listOfResources"][0]["resources"][0]["actions"] == [{"action": "invoke"}]
