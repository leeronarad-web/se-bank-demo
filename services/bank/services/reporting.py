"""reporting-svc: dashboards (via accounts-svc) and the audit log."""
from fastapi import Depends, Request

from .. import db, s2s
from ..app import create_app, jsonable
from ..auth import UserIdentity, current_user
from ..errors import PolicyDenied
from ..lab import lab_router
from ..policy import scope_for

app = create_app("reporting-svc")
app.include_router(lab_router("/api/reports"))


@app.get("/api/reports/summary")
def summary(request: Request, user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("reports.read")
    r = s2s.call("accounts-svc", "GET", "/internal/accounts/summary", user_token=user.token)
    if r.status_code in (401, 403):
        raise PolicyDenied("reports.read", r.json().get("reason", "accounts-svc refused the request"), "summary")
    r.raise_for_status()
    return r.json()


@app.get("/api/reports/audit")
def audit_log(request: Request, limit: int = 100, actor: str = "", outcome: str = "",
              user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("audit.read")
    sql, params = "SELECT id, at, actor, actor_type, service, action, resource, outcome, details FROM audit_events WHERE TRUE", []
    if actor:
        sql += " AND actor = %s"
        params.append(actor)
    if outcome:
        sql += " AND outcome = %s"
        params.append(outcome)
    sql += " ORDER BY at DESC LIMIT %s"
    params.append(min(limit, 500))
    return {"items": jsonable(db.fetch_all(sql, params))}
