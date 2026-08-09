"""Application entrypoint.

Serves the JSON API, the SSE stream and the built single-page app from one
process, so the whole thing is a single container with a single volume.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import events
from .auth import require_access
from .config import get_config
from .db import get_session_factory, get_settings
from .routers import (
    access,
    confirm,
    feeds,
    health,
    medications,
    milestones,
    notifications,
    people,
    pets,
    photos,
    potty,
    stats,
    status,
    stream,
    walks,
    weights,
)
from .routers import (
    settings as settings_router,
)

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = BACKEND_DIR / "static"

_csp_cache: tuple[float, str] | None = None
_CSP_TTL = 10.0


def run_migrations() -> None:
    """Bring the database up to head on startup.

    Users upgrade by pulling a new image tag; nobody is going to run a
    migration command by hand, so the app does it itself.
    """
    from alembic.config import Config

    from alembic import command

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=get_config().log_level.upper())
    run_migrations()
    events.bind_loop(asyncio.get_running_loop())

    from .jobs.scheduler import shutdown_scheduler, start_scheduler

    start_scheduler()
    try:
        yield
    finally:
        shutdown_scheduler()


app = FastAPI(
    title="Pawgress",
    description="Self-hosted pet care tracker",
    version="0.1.0",
    lifespan=lifespan,
)

config = get_config()
if config.dev_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.dev_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


def _frame_ancestors() -> str:
    """Cached `frame-ancestors` value from settings.

    Home Assistant embeds this app in an iframe card, so a blanket
    `X-Frame-Options: DENY` would break the kitchen dashboard. Instead the
    household configures which origins may frame it; empty means "no
    restriction beyond the browser's defaults".
    """
    global _csp_cache
    now = time.monotonic()
    if _csp_cache and now - _csp_cache[0] < _CSP_TTL:
        return _csp_cache[1]
    value = ""
    try:
        with get_session_factory()() as session:
            value = (get_settings(session).iframe_ancestors or "").strip()
    except Exception:  # database not ready yet
        value = ""
    _csp_cache = (now, value)
    return value


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    ancestors = _frame_ancestors()
    if ancestors:
        response.headers["Content-Security-Policy"] = f"frame-ancestors {ancestors}"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


@app.get("/healthz", include_in_schema=False)
def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


# Open: logging in, health, and the state Home Assistant polls. `/api/status`
# stays open so HA's REST sensors work without a credential in its config.
app.include_router(access.router)
app.include_router(status.router)
app.include_router(confirm.router)

# Gated whenever a household password is set; a no-op otherwise.
gated = [Depends(require_access)]
app.include_router(settings_router.router, dependencies=gated)
app.include_router(people.router, dependencies=gated)
app.include_router(pets.router, dependencies=gated)
app.include_router(feeds.router, dependencies=gated)
app.include_router(walks.router, dependencies=gated)
app.include_router(potty.router, dependencies=gated)
app.include_router(weights.router, dependencies=gated)
app.include_router(health.router, dependencies=gated)
app.include_router(medications.router, dependencies=gated)
app.include_router(photos.router, dependencies=gated)
app.include_router(stats.router, dependencies=gated)
app.include_router(milestones.router, dependencies=gated)
app.include_router(notifications.router, dependencies=gated)
app.include_router(stream.router, dependencies=gated)


def mount_spa() -> None:
    """Serve the built frontend, falling back to index.html for SPA routes."""
    if not STATIC_DIR.exists():
        logger.warning("no built frontend at %s; API only", STATIC_DIR)
        return

    assets = STATIC_DIR / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    index = STATIC_DIR / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str) -> FileResponse:
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file() and STATIC_DIR in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(index)


mount_spa()
