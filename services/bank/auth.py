"""Token verification and the identities a request carries.

User requests:      Authorization: Bearer <user access token from Cognito>
Service-to-service: Authorization: Bearer <caller's client-credentials token>
                    X-End-User-Token: <the user's access token>   (only when the user is propagated)
"""
from dataclasses import dataclass, field
from functools import lru_cache

import jwt
from fastapi import Header, HTTPException

from .settings import settings


@dataclass
class UserIdentity:
    username: str
    roles: list[str] = field(default_factory=list)
    department: str = ""
    region: str = ""
    token: str = ""


@dataclass
class ServiceIdentity:
    name: str
    client_id: str = ""


@dataclass
class Caller:
    service: ServiceIdentity
    user: UserIdentity | None


@lru_cache(maxsize=1)
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{settings.issuer}/.well-known/jwks.json", cache_keys=True, lifespan=3600)


def _decode(token: str) -> dict:
    try:
        if not settings.jwt_verify:  # local development only
            return jwt.decode(token, options={"verify_signature": False})
        key = _jwks().get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=settings.issuer,
                            options={"verify_aud": False, "require": ["exp", "iss"]})
    except jwt.PyJWTError as e:
        raise HTTPException(401, {"error": "invalid_token", "reason": str(e)}) from e
    if claims.get("token_use") != "access":
        raise HTTPException(401, {"error": "invalid_token", "reason": "an access token is required"})
    return claims


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, {"error": "missing_token", "reason": "Authorization: Bearer <token> is required"})
    return authorization.split(" ", 1)[1].strip()


def _user_from_token(token: str) -> UserIdentity:
    c = _decode(token)
    username = c.get("username") or c.get("cognito:username")
    if not username:
        raise HTTPException(401, {"error": "invalid_token", "reason": "not a user token"})
    if settings.jwt_verify and settings.user_client_ids and c.get("client_id") not in settings.user_client_ids:
        raise HTTPException(401, {"error": "invalid_token", "reason": "token issued to an unknown app client"})
    roles = c.get("roles") or c.get("cognito:groups") or []
    return UserIdentity(username=username, roles=list(roles), department=c.get("department", ""),
                        region=c.get("region", ""), token=token)


def current_user(authorization: str | None = Header(None)) -> UserIdentity:
    """FastAPI dependency for public (/api/...) endpoints."""
    return _user_from_token(_bearer(authorization))


def current_caller(authorization: str | None = Header(None),
                   x_end_user_token: str | None = Header(None),
                   x_service_name: str | None = Header(None)) -> Caller:
    """FastAPI dependency for internal (/internal/...) endpoints called by other services."""
    if settings.service_auth_mode == "header":  # local development only
        if not x_service_name:
            raise HTTPException(401, {"error": "missing_service_identity"})
        service = ServiceIdentity(name=x_service_name)
    else:
        claims = _decode(_bearer(authorization))
        cid = claims.get("client_id", "")
        if claims.get("username"):
            raise HTTPException(401, {"error": "invalid_token", "reason": "internal endpoints need a service token"})
        service = ServiceIdentity(name=settings.service_client_ids.get(cid, f"unknown:{cid}"), client_id=cid)
    user = _user_from_token(x_end_user_token) if x_end_user_token else None
    return Caller(service=service, user=user)
