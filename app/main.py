"""XH-202621 Talent-Match Intelligent Assessment System — FastAPI entry point.

Serves:
- REST API at ``/api/*`` (search, analysis, storage, vectors)
- Swagger docs at ``/docs``
- Health check at ``/api/health``
- Landing page at ``/``
- Catch-all proxy to the legacy Java backend on port 8081 for older analytical routes
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import os
import time

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Side-effect: installs structured logging before anything else touches a logger.
import app.core.logging_config  # noqa: F401  pylint: disable=unused-import

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.middleware import RequestContextMiddleware
from app.core.exceptions import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.api.routes.admin import (
    page_router as admin_page_router,
    public_page_router as admin_public_page_router,
)
from app.api.routes.proxy import router as proxy_router

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown hooks."""
    settings: Settings = get_settings()

    # ---- DB migration with retry + backoff ----
    _run_db_migration_with_retry(settings)

    # ---- Dev / admin account seeding ----
    _seed_accounts(settings)

    logger.info("Starting  %s  v1.0.0", settings.app_name_en)
    logger.info("Java proxy → %s", settings.java_backend_url)
    logger.info("ES  hosts  → %s", settings.es_hosts)
    logger.info("Milvus     → %s", settings.milvus_uri)
    logger.info("Neo4j      → %s", settings.neo4j_uri)

    # Ensure AI Hub tables exist
    try:
        from app.db.migrations import ensure_ai_hub_schema
        ensure_ai_hub_schema()
    except Exception as exc:
        logger.warning("AI Hub migration skipped — DB may not be ready: %s", exc)

    # Ensure demo homepage jobs table + 10 seed records
    try:
        from app.db.migrations import ensure_demo_jobs_schema
        ensure_demo_jobs_schema()
    except Exception as exc:
        logger.warning("Demo jobs migration skipped — DB may not be ready: %s", exc)

    # Ensure email auth tables (email_settings, auth_email_codes, audit log)
    try:
        from app.db.migrations import ensure_auth_email_schema, ensure_security_audit_schema, ensure_ai_usage_schema, ensure_ai_task_config_schema
        ensure_auth_email_schema()
        ensure_security_audit_schema()
        ensure_ai_usage_schema()
        ensure_ai_task_config_schema()
    except Exception as exc:
        logger.warning("Email auth / AI usage migration skipped — DB may not be ready: %s", exc)

    yield
    logger.info("Shutting down  %s", settings.app_name_en)


def _run_db_migration_with_retry(settings: Settings) -> None:
    """Run ``ensure_auth_schema`` with up to 5 retries and exponential backoff.

    On terminal failure the error is logged but the process continues —
    auth-dependent endpoints will return 503 until the DB recovers.
    """
    from app.db.migrations import ensure_auth_schema

    max_attempts = 5
    delay = 1.0  # start at 1 second

    for attempt in range(1, max_attempts + 1):
        try:
            ensure_auth_schema()
            logger.info("Auth schema migration completed (attempt %d)", attempt)
            return
        except Exception as exc:
            logger.warning(
                "Auth schema migration attempt %d/%d failed: %s",
                attempt, max_attempts, exc,
            )
            if attempt < max_attempts:
                time.sleep(delay)
                delay *= 2  # 1s → 2s → 4s → 8s → 16s
            else:
                logger.error(
                    "Auth schema migration FAILED after %d attempts — "
                    "the API will start but login will not work until the "
                    "database becomes reachable",
                    max_attempts,
                )


def _seed_accounts(settings: Settings) -> None:
    """Create dev accounts and/or production admin from environment config.

    This runs inside the migration retry block to ensure the table exists first.
    Exceptions are caught so a seed failure never prevents startup.
    """
    try:
        from app.db.seed import seed_dev_accounts, create_admin_from_env

        seed_dev_accounts(settings.app_env, settings.enable_dev_seed)
        create_admin_from_env(settings.admin_email, settings.admin_password)
    except Exception:
        logger.warning("Account seeding skipped — DB may not be ready", exc_info=True)


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    settings = get_settings()

    # In production, disable OpenAPI docs to avoid exposing API structure.
    is_dev = settings.app_env in ("development", "test")
    app = FastAPI(
        title=settings.app_name_en,
        description=(
            "Dual-engine job–talent matching API powered by MySQL, Neo4j, "
            "Elasticsearch, and Milvus vector search. "
            "Frontend UI → http://localhost:3000"
        ),
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if is_dev else None,
        redoc_url="/redoc" if is_dev else None,
        openapi_url="/openapi.json" if is_dev else None,
        swagger_ui_parameters={"persistAuthorization": True} if is_dev else None,
    )

    # ------------------------------------------------------------------
    # Middleware (registered LIFO — last-added runs outermost)
    # ------------------------------------------------------------------
    app.add_middleware(RequestContextMiddleware)

    if is_dev:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
            expose_headers=["X-Request-ID", "X-Process-Time-ms"],
        )
    else:
        # Production: only allow configured frontend origin(s)
        allowed = os.getenv("CORS_ORIGINS", "").strip()
        origins = [o.strip() for o in allowed.split(",") if o.strip()] if allowed else []
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
            expose_headers=["X-Request-ID", "X-Process-Time-ms"],
            allow_credentials=True,
        )

    # ------------------------------------------------------------------
    # Exception handlers
    # ------------------------------------------------------------------
    from starlette.exceptions import HTTPException as StarletteHTTPException
    from fastapi.exceptions import RequestValidationError

    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    # ------------------------------------------------------------------
    # Routes — exact routes first, parameterized routes last
    # ------------------------------------------------------------------
    app.include_router(api_router)

    # Public admin login must be registered before protected admin pages.
    app.include_router(admin_public_page_router)

    # Admin panel page routes (before proxy)
    app.include_router(admin_page_router)

    # Static files (CSS, JS for admin panel)
    _static_dir = os.path.join(os.path.dirname(__file__), "static")
    if os.path.isdir(_static_dir):
        app.mount("/static", StaticFiles(directory=_static_dir), name="static")

    @app.get("/", include_in_schema=False)
    async def landing_page():
        """Friendly landing page in English with links to UI and docs."""
        from fastapi.responses import HTMLResponse
        return HTMLResponse(_LANDING_HTML)

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        """Keep automatic browser favicon requests out of the authenticated proxy."""
        return Response(status_code=204)

    # When NOT in dev mode, the OpenAPI docs routes are disabled
    # (docs_url=None etc. above).  Without explicit handlers those paths
    # would fall through to the proxy catch-all which requires auth and
    # would return 401 — misleading.  Register lightweight 404 handlers
    # so users see the correct status code.
    if not is_dev:
        from fastapi.responses import JSONResponse as _JSONResponse

        @app.get("/docs", include_in_schema=False)
        @app.get("/redoc", include_in_schema=False)
        @app.get("/openapi.json", include_in_schema=False)
        async def _docs_disabled():
            return _JSONResponse(status_code=404, content={"detail": "Not Found"})

    # Catch-all proxy MUST be the last registered route so it never
    # shadows concrete routes like ``/``, ``/docs`` or ``/api/*``.
    # The proxy's own guard also skips empty paths for extra safety.
    app.include_router(proxy_router)

    return app


# ---------------------------------------------------------------------------
# Landing page HTML
# ---------------------------------------------------------------------------

_LANDING_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Talent-Match API — XH-202621</title>
<style>
  *, *::before, *::after { box-sizing: border-box; }
  body {
    font-family: 'Space Grotesk', system-ui, -apple-system, sans-serif;
    display: flex; align-items: center; justify-content: center;
    min-height: 100vh; margin: 0;
    background: #131318; color: #e4e1e8;
  }
  .card {
    text-align: center; padding: 48px 56px;
    border: 1px solid rgba(147,142,161,.25);
    border-radius: 16px;
    background: rgba(31,31,36,.55);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    max-width: 520px;
    box-shadow: 0 0 60px rgba(124,92,255,.08), inset 0 0 40px rgba(124,92,255,.03);
  }
  h1 { color: #cabeff; font-weight: 700; font-size: 28px; margin: 0 0 6px; letter-spacing: -.5px; }
  .tagline { color: #938ea1; font-size: 14px; margin: 0 0 32px; }
  .status {
    display: flex; align-items: center; justify-content: center; gap: 8px;
    margin-bottom: 28px; font-size: 13px; color: #9cd0d2;
  }
  .status .dot { width: 8px; height: 8px; border-radius: 50%; background: #7fd5cd; box-shadow: 0 0 6px #7fd5cd; }
  .links { display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; margin-bottom: 28px; }
  .links a {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 12px 28px; border-radius: 10px;
    text-decoration: none; font-weight: 600; font-size: 14px;
    transition: transform .2s, box-shadow .2s;
  }
  .links a:hover { transform: translateY(-1px); }
  .link-frontend { background: #cabeff; color: #1c0062; box-shadow: 0 4px 20px rgba(124,92,255,.35); }
  .link-admin   { background: linear-gradient(135deg, rgba(92,219,139,.25), rgba(127,213,205,.2)); border: 1px solid rgba(92,219,139,.4); color: #5cdb8b; box-shadow: 0 4px 20px rgba(92,219,139,.2); }
  .link-docs    { border: 1px solid #484555; color: #e4e1e8; }
  .link-health  { border: 1px solid rgba(127,213,205,.3); color: #9cd0d2; }
  hr { border: none; border-top: 1px solid rgba(147,142,161,.15); margin: 24px 0; }
  .endpoints { text-align: left; font-size: 12px; color: #938ea1; }
  .endpoints b { color: #c9c4d8; display: block; margin-bottom: 8px; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; }
  .endpoints code { color: #9cd0d2; font-family: 'JetBrains Mono', monospace; font-size: 11px; }
  .endpoints .row { display: flex; justify-content: space-between; padding: 3px 0; }
</style>
</head>
<body>
<div class="card">
  <h1>Talent-Match API</h1>
  <p class="tagline">XH-202621 &middot; Dual-engine job–talent matching service</p>

  <div class="status"><span class="dot"></span> Storage API — online</div>

  <div class="links">
    <a class="link-admin" href="/admin">⚙ Admin Panel</a>
    <a class="link-frontend" href="http://localhost:3000">&#8599; Open Frontend UI</a>
    <a class="link-docs" href="/docs">API Docs</a>
    <a class="link-health" href="/api/health">Health</a>
  </div>

  <hr/>

  <div class="endpoints">
    <b>API Endpoints</b>
    <div class="row"><code>GET  /api/health</code><span>All storage checks</span></div>
    <div class="row"><code>GET  /api/search/jobs</code><span>Full-text job search</span></div>
    <div class="row"><code>GET  /api/jobs</code><span>MySQL role summary</span></div>
    <div class="row"><code>GET  /api/graph</code><span>Neo4j knowledge graph</span></div>
    <div class="row"><code>GET  /api/analysis/skills</code><span>Hot skill trends</span></div>
    <div class="row"><code>POST /api/talent-vectors/search</code><span>Milvus vector recall</span></div>
  </div>
  <div class="endpoints" style="margin-top:16px;">
    <b>Admin Panel</b>
    <div class="row"><code>/admin</code><span>Dashboard · Health · Logs</span></div>
    <div class="row"><code>/admin/logs</code><span>Log viewer · SSE live stream</span></div>
    <div class="row"><code>/admin/data-quality</code><span>Quality reports · Field coverage</span></div>
    <div class="row"><code>/admin/etl</code><span>ETL governance · Sync trigger</span></div>
    <div class="row"><code>/admin/samples</code><span>Job & skill sample browser</span></div>
    <div class="row"><code>/admin/settings</code><span>Config · Full health check</span></div>
  </div>
</div>
</body>
</html>"""

# ---------------------------------------------------------------------------
# App instance (used by uvicorn: ``app.main:app``)
# ---------------------------------------------------------------------------
app = create_app()
