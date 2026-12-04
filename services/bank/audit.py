import json
import logging

from . import db
from .settings import settings

log = logging.getLogger("bank.audit")


def record(actor: str, action: str, resource: str, outcome: str, details: dict | None = None,
           actor_type: str = "user") -> None:
    try:
        db.execute(
            "INSERT INTO audit_events (actor, actor_type, service, action, resource, outcome, details) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (actor, actor_type, settings.service_name, action, resource, outcome, json.dumps(details or {}, default=str)),
        )
    except Exception as e:  # auditing must never break a request
        log.warning("audit write failed: %s", e)
