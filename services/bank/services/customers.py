"""customers-svc: customer profiles with PII masking; fetches accounts from accounts-svc."""
from fastapi import Depends, Request

from .. import audit, db, s2s
from ..app import create_app, jsonable
from ..auth import UserIdentity, current_user
from ..errors import NotFound
from ..lab import lab_router
from ..masking import apply_masking
from ..policy import scope_for

app = create_app("customers-svc")
app.include_router(lab_router("/api/customers"))

CLASS_EXPR = "CASE WHEN c.segment = 'private' THEN 'private' ELSE 'standard' END"
COLS = f"""c.id, c.full_name, c.segment, c.region, {CLASS_EXPR} AS classification, c.email, c.phone, c.tax_id,
           c.date_of_birth, c.address, c.kyc_status, c.risk_rating, c.relationship_manager,
           e.display_name AS relationship_manager_name, c.created_at"""


@app.get("/api/customers")
def list_customers(request: Request, q: str = "", segment: str = "", user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("customers.read")
    where, params = s.sql_filter("c.region", CLASS_EXPR)
    sql = f"""SELECT {COLS}, (SELECT count(*) FROM accounts a WHERE a.customer_id = c.id) AS account_count
              FROM customers c LEFT JOIN employees e ON e.username = c.relationship_manager WHERE {where}"""
    if q:
        sql += " AND (c.full_name ILIKE %s OR c.id ILIKE %s)"
        params += [f"%{q}%", f"%{q}%"]
    if segment:
        sql += " AND c.segment = %s"
        params.append(segment)
    sql += " ORDER BY c.full_name"
    rows = [apply_masking(r, s.unmasked) for r in db.fetch_all(sql, params)]
    return {"items": jsonable(rows), "scope": s.as_dict()}


@app.get("/api/customers/{customer_id}")
def get_customer(customer_id: str, request: Request, user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("customers.read", customer_id)
    row = db.fetch_one(f"""SELECT {COLS} FROM customers c LEFT JOIN employees e ON e.username = c.relationship_manager
                           WHERE c.id = %s""", (customer_id,))
    if not row:
        raise NotFound(f"Customer {customer_id}")
    s.require_row("customers.read", row["region"], row["classification"], customer_id)
    customer = apply_masking(row, s.unmasked)
    audit.record(user.username, "customers.read", customer_id, "permit", {"masked": customer["_masked"]})

    # Service-to-service: ask accounts-svc for this customer's accounts, as this user.
    accounts, accounts_error = [], None
    try:
        r = s2s.call("accounts-svc", "GET", f"/internal/customers/{customer_id}/accounts", user_token=user.token)
        if r.status_code == 200:
            accounts = r.json()["items"]
        else:
            accounts_error = {"status": r.status_code, **(r.json() if r.headers.get("content-type", "").startswith("application/json") else {})}
    except Exception as e:
        accounts_error = {"status": 0, "reason": str(e)}
    return jsonable({**customer, "accounts": accounts, "accountsError": accounts_error})
