"""kestrel-mcp: thin, read-only tools that call the REST API as the user."""
import json

import httpx
import pytest

from bank.mcp_client import McpClient, McpDenied, result_payload
from bank.services.mcp_server import user_token as user_token_from
from conftest import FakeMcpGateway, user_token

TOOLS = {"get_my_access", "search_customers", "get_customer", "list_accounts", "get_account_transactions",
         "list_payments", "get_reports_summary", "get_audit_events"}


def client(url: str, token: str | None = None) -> McpClient:
    c = McpClient(url, {"Authorization": f"Bearer {token or user_token()}"}, httpx.Client(timeout=10))
    c.initialize()
    return c


def call(c: McpClient, name: str, args: dict | None = None):
    return result_payload(c.call_tool(name, args or {}))


def test_lists_the_eight_read_only_tools_with_typed_parameters(mcp_url, rest):
    tools = {t["name"]: t for t in client(mcp_url).list_tools()}
    assert set(tools) == TOOLS
    for t in tools.values():
        assert t["annotations"]["readOnlyHint"] is True
        assert t["description"]
    assert tools["get_customer"]["inputSchema"]["properties"]["customer_id"]["pattern"]
    assert "enum" in str(tools["list_payments"]["inputSchema"])   # status is a closed set
    assert rest.calls == []                                         # listing touches no backend


NO_TOKEN = [
    {},                                                  # nothing
    {"Authorization": "Basic dXNlcjpwYXNz"},             # not a Bearer token
    {"Authorization": "Bearer"},                         # Bearer with no token
    {"X-End-User-Token": "Bearer"},                      # end-user header with no token
]
ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.mark.parametrize("headers", NO_TOKEN)
def test_initialize_and_tools_list_work_without_a_user_token(mcp_url, rest, headers):
    """The PlainID MCP Gateway lists tools at startup, with no user."""
    c = McpClient(mcp_url, headers, httpx.Client(timeout=10))
    c.initialize()
    assert {t["name"] for t in c.list_tools()} == TOOLS
    assert rest.calls == []


@pytest.mark.parametrize("headers", NO_TOKEN)
def test_refuses_tool_calls_without_a_user_token(mcp_url, rest, headers):
    call_body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_payments", "arguments": {}}}
    r = httpx.post(mcp_url, json=call_body, headers={**headers, **ACCEPT})
    assert r.status_code == 401 and r.json()["error"] == "missing_token"
    c = McpClient(mcp_url, headers, httpx.Client(timeout=10))
    c.initialize()
    with pytest.raises(McpDenied):
        c.call_tool("list_payments", {})
    assert rest.calls == []                              # the REST services are never called without a user token


@pytest.mark.parametrize("body", [
    [{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},                       # a batch hiding a call
     {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_payments", "arguments": {}}}],
    {"jsonrpc": "2.0", "id": 1, "method": "resources/list"},                    # anything else needs a token
    "not json",
])
def test_only_handshake_and_listing_skip_the_token(mcp_url, rest, body):
    content = body if isinstance(body, str) else json.dumps(body)
    r = httpx.post(mcp_url, content=content, headers={"Content-Type": "application/json", **ACCEPT})
    assert r.status_code == 401
    assert rest.calls == []


def test_gateway_startup_listing_then_user_call(mcp_url, rest):
    """The fake gateway lists without a user, then forwards a user's call with the token."""
    gateway = FakeMcpGateway(upstream=mcp_url)
    assert {t["name"] for t in gateway.list_at_startup()} == TOOLS
    user = user_token("erin_manager")
    c = McpClient("http://gateway.test/mcp", {"Authorization": f"Bearer {user}", "X-End-User-Token": user},
                  httpx.Client(transport=httpx.MockTransport(gateway.handler)))
    c.initialize()
    result_payload(c.call_tool("list_payments", {}))
    assert [x["authorization"] for x in rest.calls] == [f"Bearer {user}"]


def test_prefers_x_end_user_token_over_authorization(mcp_url, rest):
    """X-End-User-Token carries the user's token; it wins over Authorization."""
    user, other = user_token("dave_auditor"), user_token("gateway_identity")
    c = McpClient(mcp_url, {"Authorization": f"Bearer {other}", "X-End-User-Token": user}, httpx.Client(timeout=10))
    c.initialize()
    result_payload(c.call_tool("get_my_access", {}))
    assert [x["authorization"] for x in rest.calls] == [f"Bearer {user}"]


def test_x_end_user_token_alone_is_enough(mcp_url, rest):
    user = user_token("erin_manager")
    c = McpClient(mcp_url, {"X-End-User-Token": f"Bearer {user}"}, httpx.Client(timeout=10))
    c.initialize()
    result_payload(c.call_tool("list_payments", {}))
    assert [x["authorization"] for x in rest.calls] == [f"Bearer {user}"]


def test_user_token_rules():
    assert user_token_from({"x-end-user-token": "abc", "authorization": "Bearer xyz"}) == "abc"
    assert user_token_from({"X-End-User-Token": "Bearer abc"}) == "abc"
    assert user_token_from({"Authorization": "Bearer xyz"}) == "xyz"
    assert user_token_from({"Authorization": "xyz"}) is None
    assert user_token_from({"X-End-User-Token": "Bearer"}) is None
    assert user_token_from({"Authorization": "bearer"}) is None
    assert user_token_from({"Authorization": "BEARER   xyz"}) == "xyz"
    assert user_token_from({}) is None and user_token_from(None) is None


def test_forwards_the_user_token_and_routes_by_cluster_dns(mcp_url, rest):
    token = user_token("bob_manager")
    payload, is_error = call(client(mcp_url, token), "list_payments", {"status": "pending_approval"})
    assert not is_error
    assert payload["items"][0]["id"] == "PAY-000901"
    assert "scope" not in payload
    assert rest.calls == [{"host": "payments.test", "path": "/api/payments", "query": {"status": "pending_approval"},
                           "authorization": f"Bearer {token}"}]


def test_api_403_becomes_denied_and_is_not_retried(mcp_url, rest):
    rest.deny["/api/reports/audit"] = (403, {"error": "forbidden", "reason": "Your role doesn't allow audit.read.",
                                             "decidedBy": "reporting-svc (plainid policy)"})
    payload, is_error = call(client(mcp_url), "get_audit_events", {"outcome": "deny"})
    assert not is_error
    assert payload == {"denied": True, "status": 403, "reason": "Your role doesn't allow audit.read.",
                       "decidedBy": "reporting-svc (plainid policy)"}
    assert len(rest.calls) == 1


def test_mesh_403_without_body_still_denied(mcp_url, rest):
    rest.deny["/api/reports/summary"] = (403, {})
    payload, _ = call(client(mcp_url), "get_reports_summary")
    assert payload["denied"] is True and payload["decidedBy"] == "mesh / PlainID authorizer"


def test_lists_are_capped_at_50_and_say_so(mcp_url, rest):
    rest.accounts = 120
    payload, _ = call(client(mcp_url), "list_accounts")
    assert len(payload["items"]) == 50
    assert payload["truncated"] is True and "50 of 120" in payload["note"]


def test_bad_ids_never_reach_the_api(mcp_url, rest):
    _, is_error = call(client(mcp_url), "get_customer", {"customer_id": "../../internal/payments"})
    assert is_error
    assert rest.calls == []


def test_in_cluster_host_is_accepted(mcp_url, rest):
    """The default allowed hosts include the in-cluster name; the chart adds the namespace-qualified names."""
    r = httpx.post(mcp_url, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        headers={"Authorization": f"Bearer {user_token()}", "Host": "kestrel-mcp:8000",
                 "Accept": "application/json, text/event-stream"})
    assert r.status_code == 200


def test_unknown_host_header_is_refused(mcp_url):
    r = httpx.post(mcp_url, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                   headers={"Authorization": f"Bearer {user_token()}", "Host": "evil.example",
                            "Accept": "application/json, text/event-stream"})
    assert r.status_code >= 400
