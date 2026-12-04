"""Policy decisions for Kestrel Bank.

Two engines produce the same `Scope`:
  - DemoEngine    built-in rules, so the app works before PlainID is connected
  - PlainIdEngine PlainID Resolution API (data scope, PII visibility, limits, actions)

Coarse endpoint access (may this request reach this API at all?) is enforced by the
PlainID authorizer in the mesh when it is installed. The app always applies the
data scope (rows, masking, limits) it gets from the active engine.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from ..auth import UserIdentity
from ..errors import PolicyDenied
from ..masking import PII_FIELDS
from ..settings import settings

ALL_ACTIONS = (
    "customers.read", "accounts.read", "accounts.freeze",
    "payments.read", "payments.create", "payments.approve",
    "reports.read", "audit.read",
)


@dataclass
class Scope:
    username: str
    role: str | None
    department: str
    home_region: str
    actions: set[str] = field(default_factory=set)
    regions: set[str] | None = field(default_factory=set)          # None = every region
    classifications: set[str] | None = field(default_factory=set)  # None = every classification
    unmasked: set[str] | None = field(default_factory=set)         # None = all PII in clear
    approval_limit: Decimal = Decimal(0)
    source: str = "demo"

    def can(self, action: str) -> bool:
        return action in self.actions

    def require(self, action: str, resource: str = "") -> None:
        if not self.can(action):
            raise PolicyDenied(action, f"Your role doesn't allow {action}.", resource)

    def sees(self, region: str, classification: str) -> bool:
        return (self.regions is None or region in self.regions) and \
               (self.classifications is None or classification in self.classifications)

    def require_row(self, action: str, region: str, classification: str, resource: str) -> None:
        if not self.sees(region, classification):
            raise PolicyDenied(action, f"{resource} is outside your data scope.", resource)

    def sql_filter(self, region_col: str, class_col: str) -> tuple[str, list]:
        """A WHERE fragment restricting rows to this scope (row-level security)."""
        clauses, params = [], []
        if self.regions is not None:
            clauses.append(f"{region_col} = ANY(%s)")
            params.append(sorted(self.regions))
        if self.classifications is not None:
            clauses.append(f"{class_col} = ANY(%s)")
            params.append(sorted(self.classifications))
        return (" AND ".join(clauses) or "TRUE"), params

    def as_dict(self) -> dict:
        return {
            "username": self.username, "role": self.role, "department": self.department,
            "homeRegion": self.home_region, "actions": sorted(self.actions),
            "regions": None if self.regions is None else sorted(self.regions),
            "classifications": None if self.classifications is None else sorted(self.classifications),
            "unmaskedFields": list(PII_FIELDS) if self.unmasked is None else sorted(self.unmasked),
            "maskedFields": [] if self.unmasked is None else [f for f in PII_FIELDS if f not in self.unmasked],
            "approvalLimit": float(self.approval_limit), "source": self.source,
        }


_engine = None


def engine():
    global _engine
    if _engine is None:
        if settings.authz_mode == "plainid":
            from .plainid import PlainIdEngine
            _engine = PlainIdEngine()
        else:
            from .demo import DemoEngine
            _engine = DemoEngine()
    return _engine


def scope_for(user: UserIdentity) -> Scope:
    return engine().scope(user)
