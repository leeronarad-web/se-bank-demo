"""Access lab: predefined service-to-service checks the UI can trigger.

Only these fixed calls can be made, so the lab can't be used to reach arbitrary
internal endpoints. Each check runs in its *caller* service, which calls the
target through the mesh with its own service identity.
"""
import time

from fastapi import APIRouter, Depends, HTTPException, Request

from . import s2s
from .auth import UserIdentity, current_user
from .settings import settings

CHECKS = {
    "payments-to-accounts": dict(
        title="Payments checks an account balance for the user",
        caller="payments-svc", target="accounts-svc", method="GET",
        path="/internal/accounts/US-1001/balance-check?amount=100", user=True, edge="allowed"),
    "payments-to-accounts-no-user": dict(
        title="Payments checks a balance without the user",
        caller="payments-svc", target="accounts-svc", method="GET",
        path="/internal/accounts/US-1001/balance-check?amount=100", user=False, edge="allowed"),
    "reporting-to-accounts": dict(
        title="Reporting reads account totals for the user",
        caller="reporting-svc", target="accounts-svc", method="GET",
        path="/internal/accounts/summary", user=True, edge="allowed"),
    "customers-to-accounts": dict(
        title="Customers lists a customer's accounts for the user",
        caller="customers-svc", target="accounts-svc", method="GET",
        path="/internal/customers/C-1001/accounts", user=True, edge="allowed"),
    "reporting-to-payments": dict(
        title="Reporting reads payments directly",
        caller="reporting-svc", target="payments-svc", method="GET",
        path="/internal/payments", user=True, edge="blocked"),
    "customers-to-payments": dict(
        title="Customers reads payments directly",
        caller="customers-svc", target="payments-svc", method="GET",
        path="/internal/payments", user=True, edge="blocked"),
}


def lab_router(prefix: str) -> APIRouter:
    router = APIRouter()

    @router.post(f"{prefix}/lab/{{check_id}}")
    def run_check(check_id: str, request: Request, user: UserIdentity = Depends(current_user)):
        if not settings.lab_enabled:
            raise HTTPException(404, {"error": "not_found"})
        check = CHECKS.get(check_id)
        if not check or check["caller"] != settings.service_name:
            raise HTTPException(404, {"error": "not_found", "reason": f"{check_id} doesn't run in {settings.service_name}"})
        started = time.perf_counter()
        try:
            r = s2s.call(check["target"], check["method"], check["path"],
                         user_token=user.token if check["user"] else None)
            status = r.status_code
            try:
                body = r.json()
            except ValueError:
                body = {"text": r.text[:500]}
        except Exception as e:
            status, body = 0, {"error": "call_failed", "reason": str(e)}
        decision = "permit" if 200 <= status < 300 else "deny" if status in (401, 403) else "error"
        return {
            "check": check_id, **check, "status": status, "decision": decision,
            "latencyMs": round((time.perf_counter() - started) * 1000),
            "reason": body.get("reason") if isinstance(body, dict) else None,
            "decidedBy": (body.get("decidedBy") if isinstance(body, dict) else None)
                         or ("mesh / PlainID authorizer" if status == 403 else None),
            "body": body,
        }

    return router
