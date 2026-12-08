"""kestrel-mcp: read-only MCP tools over the Kestrel REST API, acting as the calling user.

Only the PlainID MCP Gateway calls this server, in-cluster (Istio AuthorizationPolicy: the
gateway's service account). The gateway decides which tools a user's agent may list and call
(PlainID "MCP Control"); this server does no tool-level checks.

initialize and tools/list work without a user token (the gateway lists tools at startup).
tools/call needs the end user's token, from X-End-User-Token or, failing that, Authorization,
both forwarded by the gateway. Every tool is a thin call to an existing /api endpoint with that
token as the Bearer token, by cluster DNS, so the request passes the Istio sidecar and the
PlainID sidecar, and each service validates the token and applies its data scope (rows,
PII masking, limits) exactly as it does for the website. No user token, no call. No
database access, no identity of its own.

Built on the official MCP Python SDK (2.x, where FastMCP is called MCPServer), served
as stateless streamable HTTP on port 8000 at /mcp.
"""
import json
import logging
import re
from typing import Annotated, Any, Literal
from urllib.parse import quote

import httpx
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from ..settings import settings

log = logging.getLogger("bank.mcp")

MAX_ROWS = 50
BEARER_PREFIX = re.compile(r"^bearer(\s+|$)", re.I)
# /api/<area>/... -> the service that owns it (same split as the Istio VirtualService).
SERVICE_FOR_AREA = {"me": "accounts-svc", "accounts": "accounts-svc", "customers": "customers-svc",
                    "payments": "payments-svc", "reports": "reporting-svc"}
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

# Tests replace this with an httpx.MockTransport; None means real network.
transport: httpx.AsyncBaseTransport | None = None

mcp = MCPServer(
    name="kestrel-mcp",
    title="Kestrel Bank",
    instructions=("Read-only tools over Kestrel Bank operations data. Every call runs as the signed-in "
                  "employee: results are limited to their data scope and PII may be masked by policy."),
)

CustomerId = Annotated[str, Field(description="Customer ID, for example C-1001.", pattern=r"^C-[0-9]{1,8}$")]
AccountId = Annotated[str, Field(description="Account ID: region prefix and number, for example US-1001, EU-2001 or APAC-3001.",
                                 pattern=r"^(US|EU|APAC)-[0-9]{1,8}$")]


# ---------- REST calls as the user ----------

def user_token(headers) -> str | None:
    """The end user's token: X-End-User-Token if present (raw or "Bearer ..."), else a Bearer Authorization."""
    found = {k.lower(): v for k, v in (headers or {}).items()}
    end_user = (found.get("x-end-user-token") or "").strip()
    if end_user:
        return BEARER_PREFIX.sub("", end_user).strip() or None
    auth = (found.get("authorization") or "").strip()
    if BEARER_PREFIX.match(auth):
        return BEARER_PREFIX.sub("", auth).strip() or None
    return None


def _authorization(ctx: Context) -> str | None:
    token = user_token(ctx.headers)
    return f"Bearer {token}" if token else None


def _reason(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    detail = body.get("detail") if isinstance(body.get("detail"), dict) else body
    return detail.get("reason") or detail.get("error")


async def _get(ctx: Context, path: str, params: dict | None = None) -> dict:
    """GET an /api path with the caller's token. Never retries and never works around a denial."""
    auth = _authorization(ctx)
    if not auth:
        return {"denied": True, "status": 401, "reason": "No user token on this request."}
    service = SERVICE_FOR_AREA[path.split("/")[2]]
    base = settings.service_urls.get(service)
    if not base:
        return {"error": "not_configured", "reason": f"No URL for {service} in SERVICE_URLS."}
    query = {k: v for k, v in (params or {}).items() if v not in (None, "")}
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport) as http:
            r = await http.get(f"{base.rstrip('/')}{path}", params=query, headers={"Authorization": auth})
    except httpx.HTTPError as e:
        log.warning("%s unreachable: %s", service, e)
        return {"error": "unavailable", "reason": f"{service} could not be reached."}
    try:
        body = r.json()
    except ValueError:
        body = {"reason": r.text[:200]}
    if r.status_code in (401, 403):
        return {"denied": True, "status": r.status_code,
                "reason": _reason(body) or "Access denied",
                "decidedBy": (body.get("decidedBy") if isinstance(body, dict) else None)
                             or ("mesh / PlainID authorizer" if r.status_code == 403 else None)}
    if r.status_code == 404:
        return {"error": "not_found", "reason": _reason(body) or "Not found"}
    if r.status_code >= 400:
        return {"error": "request_failed", "status": r.status_code, "reason": _reason(body) or f"HTTP {r.status_code}"}
    return body


def _capped(body: dict, key: str = "items") -> dict:
    """Keep at most MAX_ROWS rows and say so; drop the per-response scope (get_my_access has it)."""
    if "denied" in body or "error" in body:
        return body
    out = {k: v for k, v in body.items() if k != "scope"}
    rows = out.get(key)
    if isinstance(rows, list):
        out[key] = rows[:MAX_ROWS]
        out["returned"] = len(out[key])
        if len(rows) > MAX_ROWS:
            out["truncated"] = True
            out["note"] = f"Showing the first {MAX_ROWS} of {len(rows)} rows. Narrow the search to see the rest."
    return out


# ---------- tools (read-only) ----------

@mcp.tool(annotations=READ_ONLY)
async def get_my_access(ctx: Context) -> dict[str, Any]:
    """Who the signed-in employee is and what policy lets them do: role, allowed actions, regions and
    account classifications they can see, which customer PII fields are masked, and their payment
    approval limit. Use it when the user asks what they can see or do."""
    return await _get(ctx, "/api/me")


@mcp.tool(annotations=READ_ONLY)
async def search_customers(
    ctx: Context,
    query: Annotated[str, Field(description="Part of a customer name or ID. Empty lists all customers in scope.", max_length=80)] = "",
    segment: Annotated[Literal["retail", "business", "private"] | None, Field(description="Only this customer segment.")] = None,
) -> dict[str, Any]:
    """Search customers in the employee's data scope by name or ID. Returns profiles with PII masked
    where policy says so, and each customer's account count. At most 50 rows."""
    return _capped(await _get(ctx, "/api/customers", {"q": query, "segment": segment}))


@mcp.tool(annotations=READ_ONLY)
async def get_customer(ctx: Context, customer_id: CustomerId) -> dict[str, Any]:
    """One customer's profile (PII masked where policy says so), KYC status, risk rating, relationship
    manager, and the accounts of theirs the employee may see."""
    return _capped(await _get(ctx, f"/api/customers/{quote(customer_id, safe='')}"), key="accounts")


@mcp.tool(annotations=READ_ONLY)
async def list_accounts(
    ctx: Context,
    query: Annotated[str, Field(description="Part of an account ID or customer name.", max_length=80)] = "",
    account_type: Annotated[Literal["checking", "savings", "credit_card", "mortgage", "brokerage"] | None,
                            Field(description="Only this account type.")] = None,
    status: Annotated[Literal["active", "frozen", "closed"] | None, Field(description="Only this account status.")] = None,
) -> dict[str, Any]:
    """List accounts in the employee's data scope with balance, currency, status, region and
    classification. At most 50 rows."""
    return _capped(await _get(ctx, "/api/accounts", {"q": query, "type": account_type, "status": status}))


@mcp.tool(annotations=READ_ONLY)
async def get_account_transactions(
    ctx: Context,
    account_id: AccountId,
    limit: Annotated[int, Field(description="How many of the latest transactions to return (1-50).", ge=1, le=MAX_ROWS)] = 20,
) -> dict[str, Any]:
    """Latest transactions on one account, newest first: date, amount (negative = debit), category,
    counterparty, channel and fraud flag."""
    return _capped(await _get(ctx, f"/api/accounts/{quote(account_id, safe='')}/transactions", {"limit": limit}))


@mcp.tool(annotations=READ_ONLY)
async def list_payments(
    ctx: Context,
    status: Annotated[Literal["pending_approval", "approved", "rejected"] | None,
                      Field(description="Only payments with this status.")] = None,
) -> dict[str, Any]:
    """List payments in the employee's data scope, waiting ones first, with amount, beneficiary, who
    raised it, and whether this employee could approve it (and why not). At most 50 rows."""
    return _capped(await _get(ctx, "/api/payments", {"status": status}))


@mcp.tool(annotations=READ_ONLY)
async def get_reports_summary(ctx: Context) -> dict[str, Any]:
    """Book summary for the employee's scope: deposits and lending by region, balances by account type,
    30-day spend by category, weekly money in and out for 12 weeks (USD at fixed demo rates), and the
    latest flagged transactions with their total count."""
    return _capped(await _get(ctx, "/api/reports/summary"))


@mcp.tool(annotations=READ_ONLY)
async def get_audit_events(
    ctx: Context,
    actor: Annotated[str, Field(description="Only events by this username.", max_length=64, pattern=r"^[A-Za-z0-9_.@-]*$")] = "",
    outcome: Annotated[Literal["permit", "deny"] | None, Field(description="Only permitted or only denied events.")] = None,
    limit: Annotated[int, Field(description="How many of the latest events to return (1-50).", ge=1, le=MAX_ROWS)] = 25,
) -> dict[str, Any]:
    """Latest audit log events, newest first: who did what to which resource, and whether policy
    permitted or denied it."""
    return _capped(await _get(ctx, "/api/reports/audit", {"actor": actor, "outcome": outcome, "limit": limit}))


# ---------- health ----------

@mcp.custom_route("/healthz", methods=["GET"], include_in_schema=False)
async def healthz(_: Request) -> JSONResponse:
    return JSONResponse({"ok": True})


@mcp.custom_route("/readyz", methods=["GET"], include_in_schema=False)
async def readyz(_: Request) -> JSONResponse:
    return JSONResponse({"ok": True})  # no database to check


# ---------- ASGI app ----------

# JSON-RPC methods that need no user token: the handshake and the tool list (the PlainID MCP Gateway
# lists tools at startup, with no user). Everything else, tools/call above all, requires one.
TOKENLESS_METHODS = {"initialize", "notifications/initialized", "ping", "tools/list"}
MAX_BODY = 1_000_000


def _needs_token(body: bytes) -> bool:
    try:
        msg = json.loads(body or b"null")
    except ValueError:
        return True
    msgs = msg if isinstance(msg, list) else [msg]
    return not msgs or any(not isinstance(m, dict) or m.get("method") not in TOKENLESS_METHODS for m in msgs)


class RequireUserToken:
    """Rejects MCP requests other than initialize/tools/list that carry no end-user token,
    before the SDK sees them."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/mcp"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
        if user_token(headers):
            await self.app(scope, receive, send)
            return
        # No token: read the body to see which method(s) it carries, then replay it to the SDK.
        body, more = b"", scope["method"] == "POST"
        while more and len(body) <= MAX_BODY:
            message = await receive()
            if message["type"] != "http.request":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
        if scope["method"] != "POST" or more or _needs_token(body):
            response = JSONResponse({"error": "missing_token",
                                     "reason": "tools/call requires the end user's token (X-End-User-Token or Authorization: Bearer)"},
                                    status_code=401)
            await response(scope, receive, send)
            return
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


app = RequireUserToken(mcp.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=True,   # every request stands alone; any replica can answer
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=list(settings.mcp_allowed_hosts), allowed_origins=[]),
))
