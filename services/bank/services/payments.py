"""payments-svc: payments with four-eyes approval and approval limits; checks balances with accounts-svc."""
from decimal import Decimal

from fastapi import Depends, Request
from pydantic import BaseModel, Field

from .. import audit, db, s2s
from ..app import create_app, jsonable, require_edge
from ..auth import Caller, UserIdentity, current_caller, current_user
from ..errors import BadRequest, NotFound, PolicyDenied
from ..lab import lab_router
from ..policy import scope_for

app = create_app("payments-svc")
app.include_router(lab_router("/api/payments"))

COLS = """p.id, p.from_account, a.region, a.classification, c.full_name AS customer_name, p.beneficiary_name,
          p.beneficiary_iban, p.amount, p.currency, p.reference, p.status, p.created_by, p.created_at,
          p.decided_by, p.decided_at, p.decision_note"""
FROM = "FROM payments p JOIN accounts a ON a.id = p.from_account JOIN customers c ON c.id = a.customer_id"


class NewPayment(BaseModel):
    from_account: str
    beneficiary_name: str = Field(min_length=2, max_length=120)
    beneficiary_iban: str = Field(min_length=8, max_length=40)
    amount: Decimal = Field(gt=0, le=Decimal("10000000"))
    reference: str = Field(default="", max_length=140)


class Decision(BaseModel):
    note: str = Field(default="", max_length=280)


def _payment(payment_id: str) -> dict:
    row = db.fetch_one(f"SELECT {COLS} {FROM} WHERE p.id = %s", (payment_id,))
    if not row:
        raise NotFound(f"Payment {payment_id}")
    return row


def _annotate(row: dict, s, username: str) -> dict:
    """Tell the UI whether this user could approve, and if not, why."""
    reason = None
    if row["status"] != "pending_approval":
        reason = "Already decided"
    elif not s.can("payments.approve"):
        reason = "Your role can't approve payments"
    elif row["created_by"] == username:
        reason = "You created this payment (four-eyes rule)"
    elif Decimal(row["amount"]) > s.approval_limit:
        reason = f"Above your approval limit of {s.approval_limit:,.0f}"
    return {**row, "canApprove": reason is None, "approveBlockedReason": reason}


@app.get("/api/payments")
def list_payments(request: Request, status: str = "", user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("payments.read")
    where, params = s.sql_filter("a.region", "a.classification")
    sql = f"SELECT {COLS} {FROM} WHERE {where}"
    if status:
        sql += " AND p.status = %s"
        params.append(status)
    sql += " ORDER BY (p.status = 'pending_approval') DESC, p.created_at DESC"
    rows = [_annotate(r, s, user.username) for r in db.fetch_all(sql, params)]
    return {"items": jsonable(rows), "scope": s.as_dict()}


@app.post("/api/payments", status_code=201)
def create_payment(body: NewPayment, request: Request, user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("payments.create", body.from_account)

    # Service-to-service: accounts-svc confirms the account is in this user's scope and has funds.
    r = s2s.call("accounts-svc", "GET", f"/internal/accounts/{body.from_account}/balance-check",
                 user_token=user.token, params={"amount": str(body.amount)})
    if r.status_code in (401, 403):
        reason = r.json().get("reason", "accounts-svc refused the balance check") if r.content else "accounts-svc refused the balance check"
        raise PolicyDenied("payments.create", reason, body.from_account)
    if r.status_code == 404:
        raise NotFound(f"Account {body.from_account}")
    r.raise_for_status()
    check = r.json()
    if check["status"] != "active":
        raise BadRequest(f"Account {body.from_account} is {check['status']}.")
    if not check["sufficientFunds"]:
        raise BadRequest("Insufficient funds for this payment.")

    seq = db.fetch_one("SELECT nextval('payment_seq') AS n")["n"]
    pid = f"PAY-{seq:06d}"
    db.execute("""INSERT INTO payments (id, from_account, beneficiary_name, beneficiary_iban, amount, currency,
                                        reference, status, created_by)
                  VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending_approval', %s)""",
               (pid, body.from_account, body.beneficiary_name, body.beneficiary_iban, body.amount,
                check["currency"], body.reference, user.username))
    audit.record(user.username, "payments.create", pid, "permit", {"amount": body.amount, "from": body.from_account})
    return jsonable(_annotate(_payment(pid), s, user.username))


def _decide(payment_id: str, approve: bool, note: str, request: Request, user: UserIdentity):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("payments.approve", payment_id)
    p = _payment(payment_id)
    s.require_row("payments.approve", p["region"], p["classification"], payment_id)
    if p["status"] != "pending_approval":
        raise BadRequest(f"{payment_id} is already {p['status']}.")
    if p["created_by"] == user.username:
        raise PolicyDenied("payments.approve", "You can't decide a payment you created (four-eyes rule).", payment_id)
    if approve and Decimal(p["amount"]) > s.approval_limit:
        raise PolicyDenied("payments.approve",
                           f"{p['amount']:,.2f} {p['currency']} is above your approval limit of {s.approval_limit:,.0f}.",
                           payment_id)
    status = "approved" if approve else "rejected"
    db.execute("UPDATE payments SET status = %s, decided_by = %s, decided_at = now(), decision_note = %s WHERE id = %s",
               (status, user.username, note, payment_id))
    audit.record(user.username, "payments.approve", payment_id, "permit", {"status": status, "amount": p["amount"]})
    return jsonable(_annotate(_payment(payment_id), s, user.username))


@app.post("/api/payments/{payment_id}/approve")
def approve(payment_id: str, body: Decision, request: Request, user: UserIdentity = Depends(current_user)):
    return _decide(payment_id, True, body.note, request, user)


@app.post("/api/payments/{payment_id}/reject")
def reject(payment_id: str, body: Decision, request: Request, user: UserIdentity = Depends(current_user)):
    return _decide(payment_id, False, body.note, request, user)


@app.get("/internal/payments")
def internal_payments(request: Request, caller: Caller = Depends(current_caller)):
    # No service is allowed to read payments directly: the lab's "blocked edge" checks land here.
    require_edge(caller, set(), request)
    return {"items": []}
