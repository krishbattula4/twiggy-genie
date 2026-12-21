"""Exact-path ASGI boundary for the official stateless Streamable HTTP server."""

import os
import re
from urllib.parse import urlsplit

import anyio
import mcp_types as types
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from pydantic_core import from_json
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import JSONResponse

from .mcp_tools import server
from .security import principal


def manager():
    origin = os.getenv("MCP_ORIGIN", "http://127.0.0.1:8000").lower()
    if not re.fullmatch(
        r"(?:http://(?:127\.0\.0\.1|localhost):[0-9]{1,5}|https://[a-z0-9.-]+(?::[0-9]{1,5})?)",
        origin,
    ):
        raise ValueError("Expected a single HTTPS or loopback MCP_ORIGIN without path")
    url = urlsplit(origin)
    if url.port == 0:
        raise ValueError("Invalid MCP port")
    return StreamableHTTPSessionManager(
        server(),
        stateless=True,
        json_response=True,
        max_request_body_size=16384,
        security_settings=TransportSecuritySettings(
            allowed_hosts=[url.netloc],
            allowed_origins=[origin],
        ),
    )


def authenticate(request):
    # Detach the validated account and return the connection before SDK dispatch.
    with Session(request.app.state.engine) as db:
        return principal(request, db)


def check_body(data):
    # Apply a depth bound before either SDK protocol parser sees the body.
    try:
        from_json(data, allow_inf_nan=False)
    except ValueError:
        error = types.JSONRPCError(
            jsonrpc="2.0",
            id=None,
            error=types.ErrorData(code=types.PARSE_ERROR, message="Parse error"),
        )
        return JSONResponse(error.model_dump(mode="json", by_alias=True), 400)


class Endpoint:
    async def __call__(self, scope, receive, send):
        request = Request(scope, receive)
        state = request.app.state
        settings = state.mcp.security_settings
        headers = request.headers
        hosts = headers.getlist("host")
        origins = headers.getlist("origin")
        if len(hosts) != 1 or hosts[0].lower() not in settings.allowed_hosts:
            return await JSONResponse({"error": "invalid_host"}, 421)(scope, receive, send)
        if origins and (len(origins) != 1 or origins[0].lower() not in settings.allowed_origins):
            return await JSONResponse({"error": "invalid_origin"}, 403)(scope, receive, send)

        def limited():
            return JSONResponse({"error": "rate_limited"}, 429, headers={"Retry-After": "60"})

        peer = request.client.host if request.client else "unknown"
        if not state.limiter.allow(("mcp_peer", peer), 600):
            return await limited()(scope, receive, send)
        owner = await anyio.to_thread.run_sync(authenticate, request)
        if not state.limiter.allow(("mcp_owner", owner.id), 180):
            return await limited()(scope, receive, send)
        if "mcp-session-id" in headers or len(headers.getlist("mcp-protocol-version")) > 1:
            return await JSONResponse({"error": "invalid_request"}, 400)(scope, receive, send)
        if error := scope.get("mcp_body_error"):
            return await error(scope, receive, send)
        request.state.owner = owner
        sanitized = [(k, v) for k, v in scope["headers"] if k not in (b"authorization", b"cookie")]
        await state.mcp.handle_request({**scope, "headers": sanitized}, receive, send)
