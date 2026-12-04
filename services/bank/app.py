import logging
from decimal import Decimal

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from . import audit, db
from .auth import Caller
from .errors import BadRequest, NotFound, PolicyDenied
from .settings import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app(title: str) -> FastAPI:
    app = FastAPI(title=title, docs_url="/docs" if settings.lab_enabled else None, redoc_url=None)

    @app.exception_handler(PolicyDenied)
    async def denied(request: Request, exc: PolicyDenied):
        actor = getattr(request.state, "actor", "unknown")
        audit.record(actor, exc.action, exc.resource or request.url.path, "deny", {"reason": exc.reason},
                     actor_type=getattr(request.state, "actor_type", "user"))
        return JSONResponse(status_code=403, content={
            "error": "forbidden", "action": exc.action, "reason": exc.reason,
            "decidedBy": f"{settings.service_name} ({settings.authz_mode} policy)"})

    @app.exception_handler(NotFound)
    async def not_found(_: Request, exc: NotFound):
        return JSONResponse(status_code=404, content={"error": "not_found", "reason": f"{exc.what} not found"})

    @app.exception_handler(BadRequest)
    async def bad_request(_: Request, exc: BadRequest):
        return JSONResponse(status_code=400, content={"error": "bad_request", "reason": str(exc)})

    @app.get("/healthz", include_in_schema=False)
    def healthz():
        return {"ok": True}

    @app.get("/readyz", include_in_schema=False)
    def readyz():
        try:
            db.fetch_one("SELECT 1 AS ok")
        except Exception as e:
            raise HTTPException(503, str(e))
        return {"ok": True}

    return app


def require_edge(caller: Caller, allowed: set[str], request: Request) -> None:
    """App-level check of which service may call this internal endpoint (demo mode)."""
    request.state.actor, request.state.actor_type = caller.service.name, "service"
    if settings.enforce_edges_in_app and caller.service.name not in allowed:
        raise PolicyDenied("service.invoke",
                           f"{caller.service.name} may not call {settings.service_name} {request.url.path}.",
                           request.url.path)


def require_user_context(caller: Caller, request: Request):
    if caller.user is None:
        raise PolicyDenied("service.invoke", "This endpoint needs the end user's identity (X-End-User-Token).",
                           request.url.path)
    return caller.user


def jsonable(obj):
    return jsonable_encoder(obj, custom_encoder={Decimal: float})
