"""Tool-level authorization for assistant-svc when ASSISTANT_TOOL_AUTHZ=plainid.

Pattern: prepare the eligible toolset per question, recheck every invocation, execute only if authorized.

  prepare  POST {PLAINID_TOOLS_RUNTIME_URL}/runtime/token/v3        -> the tools this user may be offered
  recheck  POST {PLAINID_TOOLS_RUNTIME_URL}/runtime/permit-deny/v3  -> PERMIT or not, just before each call

Both calls carry the user's own Cognito token as "Authorization: Bearer" (the scope's Scope Auth Method is
Authorization JWT, so clientSecret is empty). Fail closed: any error is no tools / DENY.

ToolAuthorizer is the interface assistant-svc depends on. PlainIdRestToolAuthorizer implements it with the
v3 REST API; a PlainID V5 SDK implementation (native tool asset, call arguments as attributes) can replace it
by implementing the same two methods. Decisions are logged per call (tool, decision, user), never tokens.
"""
import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from .auth import UserIdentity

log = logging.getLogger("bank.tool_authz")

http = httpx.Client(timeout=5.0)   # tests swap in a mock transport


@dataclass(frozen=True)
class ToolDecision:
    permit: bool
    reason: str          # short and safe to show; no tokens


class ToolAuthorizer(Protocol):
    def eligible(self, user: UserIdentity) -> set[str]:
        """The tool names this user's agent may be offered for this question (may be empty)."""

    def check(self, user: UserIdentity, tool: str, arguments: dict) -> ToolDecision:
        """Decide one invocation, just before it runs. `arguments` is unused by v3; a V5 SDK check can use it."""


def _entries(node, out: list) -> None:
    """Every object in a runtime response that carries a resource type (shape-tolerant, as in policy/plainid.py)."""
    if isinstance(node, dict):
        if node.get("resourceType") or node.get("assetType") or node.get("resourceTypeId"):
            out.append(node)
        for v in node.values():
            _entries(v, out)
    elif isinstance(node, list):
        for v in node:
            _entries(v, out)


class PlainIdRestToolAuthorizer:
    def __init__(self, runtime_url: str, client_id: str, asset_type: str, action: str):
        self.base = runtime_url.rstrip("/")
        self.client_id, self.asset_type, self.action = client_id, asset_type, action

    def _post(self, path: str, user: UserIdentity, body: dict) -> dict:
        r = http.post(f"{self.base}{path}", json={"clientId": self.client_id, "clientSecret": "", **body},
                      headers={"Authorization": f"Bearer {user.token}"})
        r.raise_for_status()
        return r.json()

    def eligible(self, user: UserIdentity) -> set[str]:
        try:
            data = self._post("/runtime/token/v3", user, {})
        except Exception as e:   # fail closed: no tools, plain chat
            log.warning("tool authz prepare user=%s decision=error tools=[] error=%s", user.username, type(e).__name__)
            return set()
        found: list[dict] = []
        _entries(data, found)
        tools = {str(e.get("path") or "") for e in found
                 if (e.get("resourceType") or e.get("assetType") or e.get("resourceTypeId")) == self.asset_type}
        tools.discard("")
        log.info("tool authz prepare user=%s tools=%s", user.username, sorted(tools))
        return tools

    def check(self, user: UserIdentity, tool: str, arguments: dict) -> ToolDecision:
        body = {"listOfResources": [{"resourceType": self.asset_type,
                                     "resources": [{"path": tool, "actions": [{"action": self.action}]}]}]}
        try:
            data = self._post("/runtime/permit-deny/v3", user, body)
            result = str((data or {}).get("result", "")).upper() if isinstance(data, dict) else ""
        except Exception as e:   # fail closed
            log.warning("tool authz check tool=%s decision=DENY user=%s error=%s", tool, user.username, type(e).__name__)
            return ToolDecision(False, "not permitted by policy (the policy check failed)")
        permit = result == "PERMIT"
        log.info("tool authz check tool=%s decision=%s user=%s", tool, "PERMIT" if permit else "DENY", user.username)
        return ToolDecision(permit, "permitted" if permit else "not permitted by policy")
