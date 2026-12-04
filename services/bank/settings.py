"""All configuration comes from environment variables (set by the Helm chart)."""
import json
import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _bool(name: str, default: bool) -> bool:
    return _env(name, str(default)).lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class Settings:
    service_name: str = field(default_factory=lambda: _env("SERVICE_NAME", "dev-svc"))

    # Database (the services use the restricted bank_app login)
    db_dsn: str = field(default_factory=lambda: _env(
        "DATABASE_URL", "postgresql://bank_app:bank_app@localhost:5432/kestrel"))

    # Identity provider (Cognito)
    issuer: str = field(default_factory=lambda: _env("COGNITO_ISSUER"))
    token_endpoint: str = field(default_factory=lambda: _env("COGNITO_TOKEN_ENDPOINT"))
    user_client_ids: tuple = field(default_factory=lambda: tuple(
        c for c in _env("USER_CLIENT_IDS").split(",") if c))
    # {"<cognito client_id>": "payments-svc", ...}
    service_client_ids: dict = field(default_factory=lambda: json.loads(_env("SERVICE_CLIENT_IDS", "{}")))
    jwt_verify: bool = field(default_factory=lambda: _bool("JWT_VERIFY", True))

    # This service's own client-credentials identity, for calls to other services
    client_id: str = field(default_factory=lambda: _env("SERVICE_CLIENT_ID"))
    client_secret: str = field(default_factory=lambda: _env("SERVICE_CLIENT_SECRET"))
    service_scope: str = field(default_factory=lambda: _env("SERVICE_SCOPE"))
    # "cognito" (signed client-credentials tokens) or "header" (local development only)
    service_auth_mode: str = field(default_factory=lambda: _env("SERVICE_AUTH_MODE", "cognito"))
    # {"accounts-svc": "http://accounts-svc:8000", ...}
    service_urls: dict = field(default_factory=lambda: json.loads(_env("SERVICE_URLS", "{}")))

    # Policy: "demo" (built-in rules) or "plainid" (PlainID Resolution API)
    authz_mode: str = field(default_factory=lambda: _env("AUTHZ_MODE", "demo"))
    # When true the app also checks which service may call which internal endpoint.
    # In PlainID mode the mesh sidecar does this, so it is off by default there.
    enforce_edges_in_app: bool = field(default_factory=lambda: _bool(
        "ENFORCE_EDGES_IN_APP", _env("AUTHZ_MODE", "demo") == "demo"))

    plainid_runtime_url: str = field(default_factory=lambda: _env("PLAINID_RUNTIME_URL"))
    plainid_client_id: str = field(default_factory=lambda: _env("PLAINID_CLIENT_ID"))
    plainid_client_secret: str = field(default_factory=lambda: _env("PLAINID_CLIENT_SECRET"))
    # How Kestrel authenticates to the PlainID runtime (must match the scope's "Scope Auth Method"):
    #   jwt    - "Authorization JWT": the signed-in user's Cognito token is sent as the Bearer header.
    #            It also carries the claims PlainID's request-mapper source turns into identity attributes.
    #   secret - "Request's Secret": clientSecret in the request body (the token is still forwarded).
    plainid_auth_mode: str = field(default_factory=lambda: _env("PLAINID_AUTH_MODE", "jwt"))
    plainid_entity_type: str = field(default_factory=lambda: _env("PLAINID_ENTITY_TYPE", "User"))
    plainid_type_actions: str = field(default_factory=lambda: _env("PLAINID_TYPE_ACTIONS", "bank_action"))
    plainid_type_data_scope: str = field(default_factory=lambda: _env("PLAINID_TYPE_DATA_SCOPE", "account_scope"))
    plainid_type_pii: str = field(default_factory=lambda: _env("PLAINID_TYPE_PII", "pii_field"))
    plainid_type_approval: str = field(default_factory=lambda: _env("PLAINID_TYPE_APPROVAL", "payment_approval"))
    plainid_cache_seconds: int = field(default_factory=lambda: int(_env("PLAINID_CACHE_SECONDS", "30")))

    lab_enabled: bool = field(default_factory=lambda: _bool("LAB_ENABLED", True))


settings = Settings()
