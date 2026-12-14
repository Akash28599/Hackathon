"""MetaMate FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.db import DatabaseManager
from app.loop import loop_can_start_browser
from app.routers import admin, analytics, calls, crm, scheduling, setup, stt, team
from app.runtime import CallRuntimeManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("metamate.api")


def create_app(
    settings: Settings | None = None,
    db_manager: DatabaseManager | None = None,
) -> FastAPI:
    """Create and configure the MetaMate FastAPI application."""
    cfg = settings or get_settings()
    db = db_manager or DatabaseManager(
        primary_url=cfg.database_url.get_secret_value(),
        pooler_url=cfg.database_pooler_url.get_secret_value(),
    )

    runtime = CallRuntimeManager(cfg, db)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = cfg
        application.state.db = db
        application.state.runtime = runtime
        cfg.log_mock_warnings(logger)
        if not loop_can_start_browser():
            logger.error(
                "This event loop (%s) cannot start Chromium, so calls will show no product "
                "screen. uvicorn uses it on Windows with --reload or --workers; add "
                "--loop app.loop:proactor_loop to the uvicorn command.",
                type(asyncio.get_running_loop()).__name__,
            )
        status = await db.initialize()
        if status.connected:
            await db.ensure_schema(demo_app_url=cfg.demo_app_url, demo_user=cfg.demo_user)
            try:
                await runtime.load_setup_context()
            except Exception as exc:
                logger.debug("Initial setup cache warmup skipped (%s)", type(exc).__name__)
        warm_task = asyncio.create_task(runtime.keep_warm())
        if cfg.browser_prewarm and loop_can_start_browser():
            # Background: startup stays fast, and the first call reuses this Chromium.
            prewarm_task: asyncio.Task[bool] | None = asyncio.create_task(runtime.prewarm_browser())
        else:
            prewarm_task = None
        try:
            yield
        finally:
            warm_task.cancel()
            if prewarm_task is not None and not prewarm_task.done():
                prewarm_task.cancel()
            await runtime.shutdown()
            await db.dispose()

    application = FastAPI(
        title="MetaMate API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = cfg
    application.state.db = db
    application.state.runtime = runtime

    configured_origins = [o.strip().rstrip("/") for o in cfg.web_url.split(",") if o.strip()]
    cors_origins = list(
        {
            *configured_origins,
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        }
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(admin.router)
    application.include_router(calls.router)
    application.include_router(team.router)
    application.include_router(setup.router)
    application.include_router(analytics.router)
    application.include_router(stt.router)
    application.include_router(crm.router)
    application.include_router(scheduling.router)

    @application.get("/health")
    async def health(request: Request) -> JSONResponse:
        active_cfg: Settings = request.app.state.settings
        active_db: DatabaseManager = request.app.state.db
        db_status = await active_db.check_health()

        payload: dict[str, Any] = {
            "status": "ok" if db_status.connected else "degraded",
            "service": "metamate-api",
            "database": db_status.model_dump(),
            "mock_mode": active_cfg.mock_mode,
            "integrations_mocked": active_cfg.mocked_services(),
            "config": {
                "llm_provider": active_cfg.llm_provider,
                "default_currency": active_cfg.default_currency,
                "prospect_timezone": active_cfg.prospect_timezone,
            },
        }
        status_code = 200 if db_status.connected else 503
        return JSONResponse(content=payload, status_code=status_code)

    return application


app = create_app()
