import asyncio
import logging
import os
from contextlib import asynccontextmanager
from time import monotonic

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from .accounts import router
from .commerce.contracts import Conflict
from .commerce_api import commerce, conflict_response
from .config import DatabaseSettings, load_local, signing_key
from .db import build_engine, log_failure
from .genie.api import router as genie
from .genie.cloudflare import WorkersAI
from .genie.eligibility import cf_startup_gates
from .genie.provider import Gemini
from .mcp_transport import Endpoint, check_body, manager
from .p9.api import router as groups
from .security import DB, Limiter

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_local()
    app.state.secret = signing_key()
    app.state.engine = build_engine(DatabaseSettings.from_env())
    app.state.limiter = Limiter()
    app.state.order_stream_slots = asyncio.Semaphore(16)
    app.state.order_stream_owners = {}
    try:
        app.state.mcp = manager()
        app.state.origin = os.getenv("MCP_ORIGIN", "http://127.0.0.1:8000").lower()
        app.state.slots = asyncio.Semaphore(3)
        app.state.provider = None
        if os.getenv("AI_ENABLED", "false").lower() == "true":
            provider = {"gemini": Gemini, "cloudflare": WorkersAI}.get(
                os.getenv("AI_PROVIDER", "gemini")
            )
            if provider:
                app.state.provider = provider(app.state.engine)
        if os.getenv("AI_PROVIDER") == "cloudflare" or "CF_REVIEW_FROM" in os.environ:
            try:
                gates = await asyncio.wait_for(
                    asyncio.to_thread(cf_startup_gates, app.state.engine), timeout=5
                )
            except Exception:
                gates = {"diagnostic_completed": False}
            gates["adapter_loaded"] = isinstance(app.state.provider, WorkersAI)
            logger.info("Cloudflare startup gates %s", gates)
        async with app.state.mcp.run():
            yield
    finally:
        app.state.engine.dispose()


app = FastAPI(title="Twiggy", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(router)
app.include_router(commerce)
app.include_router(genie)
app.include_router(groups)
app.router.routes.append(Route("/mcp", Endpoint()))
app.add_exception_handler(Conflict, conflict_response)


class LimitBody:
    """Bound incoming JSON including chunked bodies before FastAPI parses them."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        data = bytearray()
        with anyio.move_on_after(10) as timer:
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                chunk = event.get("body", b"")
                if len(data) + len(chunk) > 16384:
                    await JSONResponse({"error": "request_too_large"}, 413)(scope, receive, send)
                    return
                data.extend(chunk)
                if not event.get("more_body", False):
                    break
        if timer.cancel_called:
            return await JSONResponse({"error": "request_timeout"}, 408)(scope, receive, send)
        if scope["path"] == "/mcp":
            scope["mcp_body_error"] = check_body(data)
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(data)}

        await self.app(scope, replay, send)


app.add_middleware(LimitBody)


@app.middleware("http")
async def protect(request: Request, call_next):
    path = request.scope["path"].rstrip("/")
    stage = {
        ("POST", "/api/auth/login"): "login",
        ("POST", "/api/auth/register"): "registration",
        ("GET", "/api/profile"): "profile_read",
        ("GET", "/api/ready"): "readiness",
    }.get((request.method, path))
    started = monotonic()
    if path == "/mcp" and request.scope["path"] != path:
        return JSONResponse({"error": "not_found"}, 404)
    limits = {
        "/api/auth/register": 12,
        "/api/auth/login": 30,
        "/api/auth/renew": 60,
        "/api/eval/token": 120,
    }
    if path.startswith(("/api/groups", "/api/recommendations")):
        limits[path] = 120
    peer = request.client.host if request.client else "unknown"
    bucket = path
    if request.method == "GET" and path.startswith("/api/groups/"):
        # Up to ten members refresh one shared basket. Their reads never use up its edits.
        bucket, limits[path] = "GET " + path, 300
    if path in limits and not request.app.state.limiter.allow((peer, bucket), limits[path]):
        if stage:
            logger.warning("account stage=%s status=429", stage)
        return JSONResponse({"error": "rate_limited"}, 429, headers={"Retry-After": "60"})
    response = await call_next(request)
    if stage and response.status_code >= 400:
        logger.warning(
            "account stage=%s status=%d elapsed_ms=%d",
            stage, response.status_code, int((monotonic() - started) * 1000),
        )
    if path.startswith("/api/groups"):
        response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    code = {
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        409: "conflict",
        422: "invalid_request",
        503: "unavailable",
    }.get(exc.status_code, "request_error")
    return JSONResponse({"error": code}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, __: RequestValidationError):
    return JSONResponse({"error": "invalid_request"}, status_code=422)


@app.exception_handler(Exception)
async def internal_error(_: Request, __: Exception):
    return JSONResponse({"error": "internal_error"}, status_code=500)


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError):
    # The route template only. The real path can hold a group or order ID.
    log_failure(request.method, getattr(request.scope.get("route"), "path", "unknown"), exc)
    return JSONResponse({"error": "unavailable"}, status_code=503)


@app.get("/api/ready")
def ready(db: DB):
    if db.scalar(text("SELECT version_num FROM alembic_version")) != "0007":
        raise HTTPException(503)
    return {"status": "ready"}


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness only. No DB or provider calls."""
    return {"status": "ok"}
