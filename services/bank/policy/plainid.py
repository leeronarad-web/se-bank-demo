"""PlainID Resolution API adapter.

Calls the runtime Resolution endpoint (v3) for the signed-in user and maps the
permitted assets to a Scope. The asset model it expects is described in the
deployment guide ("PlainID policy model"):

  bank_action      asset id = action name, e.g. "payments.approve"     -> Scope.actions
  account_scope    attributes region, classification ("*" = any)      -> Scope.regions / classifications
  pii_field        asset id = PII field name, e.g. "email"            -> Scope.unmasked
  payment_approval attribute max_amount                               -> Scope.approval_limit

Type names are configurable (PLAINID_TYPE_*). The parser walks the response for
objects carrying a resource type, so it tolerates small shape changes; it was
checked against a real hybrid-PAA v3 response (response[0].access[] entries with
resourceType, path and attributes such as region, classification, max_amount).

Authentication (PLAINID_AUTH_MODE): the user's own Cognito access token is always
sent as "Authorization: Bearer <token>". With a scope set to "Authorization JWT"
that token is the credential (no secret); it is also where PlainID's request-mapper
source reads role, region and department. With "Request's Secret" the scope secret
goes in the body as well.
"""
import logging
import time
from decimal import Decimal

import httpx

from .. import db
from ..auth import UserIdentity
from ..settings import settings
from . import Scope

log = logging.getLogger("bank.plainid")


def _collect(node, out: list) -> None:
    if isinstance(node, dict):
        rtype = node.get("resourceType") or node.get("assetType") or node.get("resourceTypeId")
        if rtype:
            out.append(node)
        for v in node.values():
            _collect(v, out)
    elif isinstance(node, list):
        for v in node:
            _collect(v, out)


def _values(attrs: dict, key: str) -> list[str]:
    v = (attrs or {}).get(key, [])
    return [str(x) for x in (v if isinstance(v, list) else [v])]


def _asset_id(entry: dict) -> str:
    return str(entry.get("path") or entry.get("assetId") or entry.get("id") or "")


class PlainIdEngine:
    def __init__(self) -> None:
        self._cache: dict[str, tuple[float, Scope]] = {}
        self._http = httpx.Client(timeout=3.0)

    def _resolve(self, user: UserIdentity) -> dict:
        body = {
            "entityId": user.username,
            "entityTypeId": settings.plainid_entity_type,
            "clientId": settings.plainid_client_id,
            "includeAssetAttributes": True,
        }
        if settings.plainid_auth_mode == "secret":
            body["clientSecret"] = settings.plainid_client_secret
        headers = {"Authorization": f"Bearer {user.token}"} if user.token else {}
        r = self._http.post(f"{settings.plainid_runtime_url.rstrip('/')}/resolution/v3", json=body, headers=headers)
        r.raise_for_status()
        return r.json()

    def scope(self, user: UserIdentity) -> Scope:
        hit = self._cache.get(user.username)
        if hit and time.monotonic() - hit[0] < settings.plainid_cache_seconds:
            return hit[1]

        emp = db.fetch_one("SELECT role, department, region FROM employees WHERE username = %s", (user.username,))
        s = Scope(username=user.username, role=(emp or {}).get("role") or (user.roles[0] if user.roles else None),
                  department=(emp or {}).get("department", user.department),
                  home_region=(emp or {}).get("region", user.region), source="plainid")
        try:
            data = self._resolve(user)
        except Exception as e:  # fail closed: no actions, no data
            log.error("PlainID resolution failed for %s: %s", user.username, e)
            s.source = "plainid-unavailable"
            return s

        entries: list[dict] = []
        _collect(data, entries)
        regions: set[str] = set()
        classes: set[str] = set()
        any_region = any_class = False
        for e in entries:
            rtype = e.get("resourceType") or e.get("assetType") or e.get("resourceTypeId")
            attrs = e.get("attributes") or {}
            if rtype == settings.plainid_type_actions:
                s.actions.add(_asset_id(e))
            elif rtype == settings.plainid_type_data_scope:
                r, c = _values(attrs, "region"), _values(attrs, "classification")
                any_region |= "*" in r
                any_class |= "*" in c
                regions.update(x for x in r if x != "*")
                classes.update(x for x in c if x != "*")
            elif rtype == settings.plainid_type_pii:
                s.unmasked.add(_asset_id(e))
            elif rtype == settings.plainid_type_approval:
                for v in _values(attrs, "max_amount"):
                    try:
                        s.approval_limit = max(s.approval_limit, Decimal(v))
                    except Exception:
                        pass
        s.regions = None if any_region else regions
        s.classifications = None if any_class else classes
        if "*" in s.unmasked:
            s.unmasked = None
        self._cache[user.username] = (time.monotonic(), s)
        return s
