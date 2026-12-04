"""Built-in policy that mirrors the PlainID policies you'll build (see the deployment guide).

Identity attributes come from bank.employees, the same table PlainID's PIP reads,
with the token's claims as a fallback.
"""
from decimal import Decimal

from .. import db
from ..auth import UserIdentity
from . import ALL_ACTIONS, Scope

ROLE_RULES = {
    #          actions                                                     own region only  classes                    unmasked PII
    "admin":   (set(ALL_ACTIONS),                                           False, None,                       None),
    "manager": ({"customers.read", "accounts.read", "accounts.freeze", "payments.read",
                 "payments.create", "payments.approve", "reports.read"},   True,  {"standard", "private"},    None),
    "analyst": ({"customers.read", "accounts.read", "reports.read"},       True,  {"standard"},               set()),
    "support": ({"customers.read", "accounts.read", "payments.read"},      True,  {"standard"},               {"email", "phone"}),
    "auditor": ({"customers.read", "accounts.read", "payments.read",
                 "reports.read", "audit.read"},                            False, None,                       set()),
}


class DemoEngine:
    def scope(self, user: UserIdentity) -> Scope:
        emp = db.fetch_one("SELECT role, department, region, approval_limit, active FROM employees WHERE username = %s",
                           (user.username,))
        role = (emp["role"] if emp else (user.roles[0] if user.roles else None))
        region = emp["region"] if emp else user.region
        department = emp["department"] if emp else user.department
        active = emp["active"] if emp else True
        s = Scope(username=user.username, role=role, department=department, home_region=region, source="demo")
        if not active or role not in ROLE_RULES:
            return s  # no actions, no data
        actions, own_region, classes, unmasked = ROLE_RULES[role]
        s.actions = set(actions)
        s.regions = {region} if own_region else None
        s.classifications = None if classes is None else set(classes)
        s.unmasked = None if unmasked is None else set(unmasked)
        s.approval_limit = Decimal(emp["approval_limit"]) if emp else Decimal(0)
        return s
