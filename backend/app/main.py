import logging
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings
from app.csv_import import MAX_BYTES
from app.db import get_db
from app.errors import AppError
from app.routes import imports, records, reports, session
from app.schemas import ErrorResponse, Health, Readiness

logger = logging.getLogger("app")
MAX_BODY_BYTES = MAX_BYTES + 64 * 1024  # the upload limit plus multipart framing

_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
_DOCS_CSP = (
    "default-src 'self'; img-src 'self' data: https://fastapi.tiangolo.com; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; frame-ancestors 'none'"
)

app = FastAPI(
    title="Campus Placement Operations API",
    version="1.0.0",
    description=(
        "Independent portfolio project. Every student, employer, drive and application is "
        "synthetic. Reads are public; writes need a staff session."
    ),
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    responses={"4XX": {"model": ErrorResponse, "description": "Expected failure"}},
)


def _error(status: int, code: str, message: str, details: object = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": details}}, status_code=status
    )


class BodyLimit:
    """Stops reading an oversized body, whether or not the client declared its length."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        received = 0

        async def limited() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BODY_BYTES:
                raise HTTPException(413, f"Uploads are limited to {MAX_BYTES // 1024} KB.")
            return message

        await self.app(scope, limited, send)


app.add_middleware(BodyLimit)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    response.headers["Content-Security-Policy"] = _DOCS_CSP if path == "/api/docs" else _CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=()"
    if get_settings().environment == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(AppError)
def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    return _error(exc.status, exc.code, exc.message, exc.details)


@app.exception_handler(HTTPException)
def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
    code = {404: "not_found", 405: "method_not_allowed", 413: "too_large"}
    return _error(exc.status_code, code.get(exc.status_code, "request_failed"), str(exc.detail))


@app.exception_handler(RequestValidationError)
def handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Field and message only: echoing the input back could reflect a password.
    problems = [
        {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()
    ]
    return _error(422, "validation", "Some values are missing or not valid.", problems)


@app.exception_handler(OperationalError)
def handle_database_down(_: Request, exc: OperationalError) -> JSONResponse:
    logger.error("database unavailable: %s", type(exc.orig).__name__)
    return _error(503, "database_unavailable", "The database is not reachable. Try again shortly.")


@app.get("/healthz", tags=["operations"])
def health() -> Health:
    """Liveness. No database call, so a brief database outage does not restart the app."""
    settings = get_settings()
    return Health(status="ok", commit=settings.git_commit, environment=settings.environment)


@app.get("/readyz", tags=["operations"])
def ready(db: Session = Depends(get_db)) -> Readiness:
    revision = db.scalar(text("SELECT version_num FROM alembic_version"))
    return Readiness(status="ready", database="ok", migration=str(revision))


for module in (session, records, imports, reports):
    app.include_router(module.router)


@app.api_route("/api/{path:path}", methods=["GET"], include_in_schema=False)
def unknown_api(path: str) -> JSONResponse:
    return _error(404, "not_found", "There is no such API endpoint.")


def mount_frontend(target: FastAPI, static_dir: Path) -> None:
    """Serve the React bundle and let the client router handle deep links."""
    root = static_dir.resolve()
    target.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @target.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (root / path).resolve()
        if path and candidate.is_relative_to(root) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


if (static := get_settings().static_dir) and static.is_dir():
    mount_frontend(app, static)
