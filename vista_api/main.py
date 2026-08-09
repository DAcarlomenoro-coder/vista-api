"""VISTA Web API entrypoint.

Scaffold only (WEB-002): health check, configuration, CORS, dependency
injection, session-manager skeleton, and an empty router structure. No
business endpoint exists yet -- those are added in later packages, each
delegating to the existing VISTA Desktop domain packages unchanged.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from vista_api.config import get_settings
from vista_api.desktop_bootstrap import ensure_desktop_domain_importable
from vista_api.dto.common import ErrorResponse
from vista_api.routers import dashboard, datasets, health, jobs, metadata, profiles, reports, validation

logger = logging.getLogger("vista_api")

_ERROR_SLUGS = {400: "bad_request", 404: "not_found", 409: "conflict", 413: "payload_too_large", 422: "unprocessable_entity"}


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup-only check, migrated from the deprecated @app.on_event API --
    same behavior (warn if the configured Desktop path is missing), no
    shutdown logic needed."""
    settings = get_settings()
    desktop_path_exists = ensure_desktop_domain_importable()
    if not desktop_path_exists:
        logger.warning(
            "Configured vista_desktop_path (%s) does not exist -- the Desktop domain "
            "packages will not be importable until VISTA_DESKTOP_PATH is corrected.",
            settings.vista_desktop_path,
        )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    # DEPLOY-001: interactive API docs (Swagger/ReDoc) and the raw OpenAPI
    # schema are dev-only conveniences, not an intentionally-approved public
    # surface -- disabled whenever ENVIRONMENT=production.
    is_production = settings.environment == "production"
    app = FastAPI(
        title="VISTA Web API",
        version="0.1.0",
        lifespan=_lifespan,
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        # Content-Disposition: WEB-010's report export endpoints set this so
        # the browser can read the server-computed filename -- without
        # exposing it here, the browser hides it from JS on cross-origin
        # responses exactly like the session header before it (see main.py's
        # git history / WEB-005A).
        expose_headers=[settings.session_header_name, "Content-Disposition"],
    )

    app.include_router(health.router)
    app.include_router(dashboard.router)
    app.include_router(metadata.router)
    app.include_router(profiles.router)
    app.include_router(datasets.router)
    app.include_router(jobs.router)
    app.include_router(validation.router)
    app.include_router(reports.router)

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        """One consistent error shape for every domain/router error raised in
        this API. Routers already translate every Desktop domain exception
        into an HTTPException with a safe, curated message (never a raw
        exception, stack trace, or filesystem path) -- this only reshapes
        that into {error, detail} uniformly, including FastAPI's own
        built-in HTTPExceptions (e.g. unmatched routes)."""
        body = ErrorResponse(error=_ERROR_SLUGS.get(exc.status_code, "error"), detail=str(exc.detail))
        response = JSONResponse(status_code=exc.status_code, content=body.model_dump(), headers=exc.headers)
        # get_current_session's Response mutation never reaches this fresh
        # Response -- re-attach the session header from request.state so a
        # session whose first-ever request errors still receives an id.
        session_id = getattr(request.state, "session_id", None)
        if session_id:
            response.headers[settings.session_header_name] = session_id
        return response

    return app


app = create_app()
