"""Service-to-service calls through the mesh, as this service's own identity."""
import time

import httpx

from .settings import settings

_token: tuple[str, float] | None = None
_http = httpx.Client(timeout=5.0)


def _service_token() -> str:
    global _token
    if _token and _token[1] - 60 > time.time():
        return _token[0]
    r = _http.post(settings.token_endpoint,
                   data={"grant_type": "client_credentials", "scope": settings.service_scope},
                   auth=(settings.client_id, settings.client_secret))
    r.raise_for_status()
    body = r.json()
    _token = (body["access_token"], time.time() + int(body.get("expires_in", 3600)))
    return _token[0]


def call(target: str, method: str, path: str, user_token: str | None = None, **kwargs) -> httpx.Response:
    """Call another service. `user_token` propagates the end user (X-End-User-Token)."""
    base = settings.service_urls.get(target)
    if not base:
        raise RuntimeError(f"No URL configured for {target} (SERVICE_URLS)")
    headers = kwargs.pop("headers", {})
    if settings.service_auth_mode == "header":
        headers["X-Service-Name"] = settings.service_name
    else:
        headers["Authorization"] = f"Bearer {_service_token()}"
    if user_token:
        headers["X-End-User-Token"] = user_token
    return _http.request(method, f"{base.rstrip('/')}{path}", headers=headers, **kwargs)
