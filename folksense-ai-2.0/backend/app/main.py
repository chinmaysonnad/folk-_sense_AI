"""FastAPI application entrypoint for FolkSense AI 2.0."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import worker
from .config import settings
from .database import SessionLocal, init_db
from .routers import auth as auth_router
from .routers import crops, farmers, insights, observations
from .seed import bootstrap
from .services import auth as auth_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("folksense.main")

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("database ready (%s)", settings.sqlalchemy_url.split("://")[0])

    if settings.auto_seed:
        db = SessionLocal()
        try:
            result = bootstrap(db)
            logger.info("bootstrap: %s", result)
        except Exception as exc:  # noqa: BLE001 - never block the API on seed data
            logger.exception("bootstrap failed: %s", exc)
        finally:
            db.close()

    if settings.worker_enabled:
        worker.start_scheduler()

    yield

    worker.stop_scheduler()


app = FastAPI(
    title="FolkSense AI 2.0",
    description=(
        "Combined folk-knowledge validation and crop lifecycle tracking for smallholder farms. "
        "Official forecasts, measured history, farmer reports and AI interpretations stay "
        "visibly distinct, and reliability numbers are computed deterministically."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    # Exactly the configured origins. In development the Vite server proxies /api,
    # so the browser request is same-origin and needs no CORS exception at all.
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Paths that stay reachable without a session (sign-in flow and readiness probe).
PUBLIC_API_PATHS = ("/api/auth/", "/api/health", "/api/meta")


def _is_public_api_path(path: str) -> bool:
    if path in ("/api", "/api/"):
        return True
    return any(path == p or path.startswith(p) for p in PUBLIC_API_PATHS)


@app.middleware("http")
async def require_session(request: Request, call_next):
    """Reject unauthenticated calls to every non-public /api route."""
    path = request.url.path
    if (
        path.startswith("/api")
        and request.method != "OPTIONS"
        and not _is_public_api_path(path)
    ):
        token = ""
        header = request.headers.get("authorization") or ""
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
        db = SessionLocal()
        try:
            account = auth_service.account_for_token(db, token)
        finally:
            db.close()
        if account is None:
            return JSONResponse(
                status_code=401,
                content={"detail": "Sign in to continue."},
                headers={"WWW-Authenticate": "Bearer"},
            )
    return await call_next(request)


app.include_router(auth_router.router)
app.include_router(farmers.router)
app.include_router(crops.router)
app.include_router(observations.router)
app.include_router(insights.router)


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/api")
def api_root() -> dict:
    return {
        "app": "FolkSense AI 2.0",
        "version": "2.0.0",
        "docs": "/docs",
        "endpoints": {
            "meta": "/api/meta",
            "farmers": "/api/farmers",
            "farms": "/api/farms",
            "catalogue": "/api/catalogue",
            "crops": "/api/crops",
            "observations": "/api/observations",
            "alerts": "/api/farm/alerts",
            "reliability": "/api/analytics/reliability",
            "weather": "/api/weather/forecast",
            "status": "/api/system/status",
        },
    }


if FRONTEND_DIST.exists():
    assets = FRONTEND_DIST / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and FRONTEND_DIST.resolve() in candidate.parents
            and candidate.is_file()
        ):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
