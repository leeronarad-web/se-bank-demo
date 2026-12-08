"""accounts-svc: accounts, balances, transactions, freezes; /api/me; internal account data for other services."""
from decimal import Decimal

from fastapi import Depends, Request

from .. import audit, db
from ..app import create_app, jsonable, require_edge, require_user_context
from ..auth import Caller, UserIdentity, current_caller, current_user
from ..errors import BadRequest, NotFound
from ..lab import lab_router
from ..policy import scope_for

app = create_app("accounts-svc")
app.include_router(lab_router("/api/accounts"))

ACCOUNT_COLS = """a.id, a.customer_id, c.full_name AS customer_name, c.segment AS customer_segment,
                  a.type, a.name, a.iban, a.currency, a.balance, a.status, a.region, a.classification, a.opened_at"""


def _account(account_id: str) -> dict:
    row = db.fetch_one(f"SELECT {ACCOUNT_COLS} FROM accounts a JOIN customers c ON c.id = a.customer_id WHERE a.id = %s",
                       (account_id,))
    if not row:
        raise NotFound(f"Account {account_id}")
    return row


@app.get("/api/me")
def me(request: Request, user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    return {"username": user.username, "tokenClaims": {"roles": user.roles, "department": user.department,
                                                       "region": user.region}, "scope": s.as_dict()}


@app.get("/api/accounts")
def list_accounts(request: Request, q: str = "", type: str = "", status: str = "", limit: int = 200,
                  user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("accounts.read")
    where, params = s.sql_filter("a.region", "a.classification")
    sql = f"SELECT {ACCOUNT_COLS} FROM accounts a JOIN customers c ON c.id = a.customer_id WHERE {where}"
    if q:
        sql += " AND (a.id ILIKE %s OR c.full_name ILIKE %s)"
        params += [f"%{q}%", f"%{q}%"]
    if type:
        sql += " AND a.type = %s"
        params.append(type)
    if status:
        sql += " AND a.status = %s"
        params.append(status)
    sql += " ORDER BY a.region, a.id LIMIT %s"
    params.append(min(limit, 500))
    return {"items": jsonable(db.fetch_all(sql, params)), "scope": s.as_dict()}


@app.get("/api/accounts/{account_id}")
def get_account(account_id: str, request: Request, user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("accounts.read", account_id)
    acct = _account(account_id)
    s.require_row("accounts.read", acct["region"], acct["classification"], account_id)
    stats = db.fetch_one("""SELECT count(*) AS tx_count,
                                   coalesce(sum(amount) FILTER (WHERE amount > 0 AND posted_at > now() - interval '30 days'), 0) AS inflow_30d,
                                   coalesce(sum(-amount) FILTER (WHERE amount < 0 AND posted_at > now() - interval '30 days'), 0) AS outflow_30d,
                                   count(*) FILTER (WHERE flagged) AS flagged
                            FROM transactions WHERE account_id = %s""", (account_id,))
    return jsonable({**acct, "stats": stats, "canFreeze": s.can("accounts.freeze")})


@app.get("/api/accounts/{account_id}/transactions")
def transactions(account_id: str, request: Request, limit: int = 50, user: UserIdentity = Depends(current_user)):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("accounts.read", account_id)
    acct = _account(account_id)
    s.require_row("accounts.read", acct["region"], acct["classification"], account_id)
    rows = db.fetch_all("""SELECT id, posted_at, amount, currency, description, category, counterparty, channel, flagged
                           FROM transactions WHERE account_id = %s ORDER BY posted_at DESC LIMIT %s""",
                        (account_id, min(limit, 200)))
    return {"items": jsonable(rows)}


def _set_status(account_id: str, new_status: str, request: Request, user: UserIdentity):
    request.state.actor = user.username
    s = scope_for(user)
    s.require("accounts.freeze", account_id)
    acct = _account(account_id)
    s.require_row("accounts.freeze", acct["region"], acct["classification"], account_id)
    if acct["status"] == "closed":
        raise BadRequest("Closed accounts can't change status.")
    db.execute("UPDATE accounts SET status = %s WHERE id = %s", (new_status, account_id))
    audit.record(user.username, "accounts.freeze", account_id, "permit", {"status": new_status})
    return jsonable({**acct, "status": new_status})


@app.post("/api/accounts/{account_id}/freeze")
def freeze(account_id: str, request: Request, user: UserIdentity = Depends(current_user)):
    return _set_status(account_id, "frozen", request, user)


@app.post("/api/accounts/{account_id}/unfreeze")
def unfreeze(account_id: str, request: Request, user: UserIdentity = Depends(current_user)):
    return _set_status(account_id, "active", request, user)


# ---------- internal endpoints (service-to-service through the mesh) ----------

@app.get("/internal/accounts/{account_id}/balance-check")
def balance_check(account_id: str, amount: Decimal, request: Request, caller: Caller = Depends(current_caller)):
    require_edge(caller, {"payments-svc"}, request)
    user = require_user_context(caller, request)
    s = scope_for(user)
    acct = _account(account_id)
    s.require_row("accounts.read", acct["region"], acct["classification"], account_id)
    available = Decimal(acct["balance"])
    return jsonable({"accountId": account_id, "status": acct["status"], "currency": acct["currency"],
                     "region": acct["region"], "classification": acct["classification"],
                     "sufficientFunds": acct["status"] == "active" and available >= amount})


@app.get("/internal/accounts/summary")
def summary(request: Request, caller: Caller = Depends(current_caller)):
    require_edge(caller, {"reporting-svc"}, request)
    user = require_user_context(caller, request)
    s = scope_for(user)
    where, params = s.sql_filter("a.region", "a.classification")
    usd = "CASE a.currency WHEN 'EUR' THEN 1.08 WHEN 'SGD' THEN 0.74 ELSE 1 END"  # fixed demo FX rates
    # One pooled connection for all six queries instead of a checkout (and, when the pool is
    # cold, a new connection) per query.
    with db.conn() as c:
        def q(sql: str) -> list[dict]:
            return c.execute(sql, params).fetchall()

        by_region = q(f"""SELECT a.region, a.currency, count(*) AS accounts,
                                 coalesce(sum(a.balance) FILTER (WHERE a.balance > 0), 0) AS deposits,
                                 coalesce(-sum(a.balance) FILTER (WHERE a.balance < 0), 0) AS lending,
                                 coalesce(sum(a.balance * {usd}) FILTER (WHERE a.balance > 0), 0) AS deposits_usd
                          FROM accounts a WHERE {where} GROUP BY a.region, a.currency ORDER BY a.region""")
        by_type = q(f"""SELECT a.type, count(*) AS accounts, sum(a.balance * {usd}) AS balance_usd
                        FROM accounts a WHERE {where} GROUP BY a.type ORDER BY a.type""")
        spend = q(f"""SELECT t.category, -sum(t.amount * {usd}) AS spend_usd
                      FROM transactions t JOIN accounts a ON a.id = t.account_id
                      WHERE {where} AND t.amount < 0 AND t.category <> 'investments' AND t.posted_at > now() - interval '30 days'
                      GROUP BY t.category ORDER BY spend_usd DESC""")
        weekly = q(f"""SELECT date_trunc('week', t.posted_at)::date AS week,
                              coalesce(sum(t.amount * {usd}) FILTER (WHERE t.amount > 0), 0) AS inflow,
                              coalesce(-sum(t.amount * {usd}) FILTER (WHERE t.amount < 0), 0) AS outflow
                       FROM transactions t JOIN accounts a ON a.id = t.account_id
                       WHERE {where} AND t.posted_at > now() - interval '12 weeks'
                       GROUP BY 1 ORDER BY 1""")
        flagged = q(f"""SELECT t.id, t.account_id, t.posted_at, t.amount, t.currency, t.description, a.region
                        FROM transactions t JOIN accounts a ON a.id = t.account_id
                        WHERE {where} AND t.flagged ORDER BY t.posted_at DESC LIMIT 8""")
        flagged_count = q(f"""SELECT count(*) AS n FROM transactions t JOIN accounts a ON a.id = t.account_id
                              WHERE {where} AND t.flagged""")[0]["n"]
    return jsonable({"byRegion": by_region, "byType": by_type, "spendByCategory": spend, "weeklyFlow": weekly,
                     "flagged": flagged, "flaggedCount": flagged_count, "basis": "USD at fixed demo rates",
                     "scope": s.as_dict()})


@app.get("/internal/customers/{customer_id}/accounts")
def customer_accounts(customer_id: str, request: Request, caller: Caller = Depends(current_caller)):
    require_edge(caller, {"customers-svc"}, request)
    user = require_user_context(caller, request)
    s = scope_for(user)
    where, params = s.sql_filter("a.region", "a.classification")
    rows = db.fetch_all(f"""SELECT {ACCOUNT_COLS} FROM accounts a JOIN customers c ON c.id = a.customer_id
                            WHERE a.customer_id = %s AND {where} ORDER BY a.id""", [customer_id, *params])
    return {"items": jsonable(rows)}
