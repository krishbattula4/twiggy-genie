from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

app = FastAPI(title="Twiggy", docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "request_error")
    return JSONResponse({"error": code}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, __: RequestValidationError):
    return JSONResponse({"error": "invalid_request"}, status_code=422)


@app.exception_handler(Exception)
async def internal_error(_: Request, __: Exception):
    return JSONResponse({"error": "internal_error"}, status_code=500)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness only. No DB or provider calls."""
    return {"status": "ok"}
