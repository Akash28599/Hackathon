"""Async PostgreSQL connection management with direct-to-pooler fallback."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from sqlmodel import SQLModel

logger = logging.getLogger(__name__)

DbTarget = Literal["direct", "pooler"]

_CREDENTIALS_RE = re.compile(r"://([^/@\s]+)@")
# Remote poolers (e.g. Supabase in another region) can take 3-5s just for the TLS +
# auth handshake, so 5s caused spurious timeouts. Override with DB_CONNECT_TIMEOUT_SECONDS.
# (table, column DDL) added after the first release; applied idempotently by ensure_schema
_ADDED_COLUMNS: tuple[tuple[str, str], ...] = (
    ("team_members", "timezone VARCHAR NOT NULL DEFAULT ''"),
    ("team_members", "work_days VARCHAR NOT NULL DEFAULT 'mon,tue,wed,thu,fri'"),
    ("team_members", "work_start VARCHAR NOT NULL DEFAULT '09:00'"),
    ("team_members", "work_end VARCHAR NOT NULL DEFAULT '18:00'"),
)
_CONNECT_TIMEOUT_SECONDS = float(os.environ.get("DB_CONNECT_TIMEOUT_SECONDS", "20"))


class DbHealthStatus(BaseModel):
    """Non-secret database health status returned by /health."""

    connected: bool
    target: DbTarget | None = None
    host: str | None = None
    port: int | None = None
    latency_ms: float | None = None
    fallback_used: bool = False
    tables_ready: bool = False
    error: str | None = None


@dataclass(frozen=True)
class NormalizedDbConfig:
    """Normalized asyncpg SQLAlchemy engine configuration."""

    sqlalchemy_url: str
    connect_args: dict[str, Any]
    use_null_pool: bool
    host: str | None
    port: int | None


def sanitize_db_error(exc: Exception) -> str:
    """Format an exception message without leaking credentials or DSN secrets."""
    raw = str(exc).splitlines()[0] if str(exc) else ""
    scrubbed = _CREDENTIALS_RE.sub("://***@", raw)
    return f"{type(exc).__name__}: {scrubbed}" if scrubbed else type(exc).__name__


def normalize_async_db_url(raw_url: str) -> NormalizedDbConfig:
    """Convert a Postgres URI into an asyncpg SQLAlchemy URL with SSL settings."""
    cleaned = raw_url.strip()
    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()
    if scheme in {"postgres", "postgresql", "postgresql+psycopg", "postgresql+psycopg2"}:
        target_scheme = "postgresql+asyncpg"
    elif scheme == "postgresql+asyncpg":
        target_scheme = scheme
    else:
        raise ValueError(f"Unsupported database scheme: {parts.scheme or '<empty>'}")

    query_pairs = dict(parse_qsl(parts.query, keep_blank_values=True))
    sslmode = query_pairs.pop("sslmode", "").lower()
    pgbouncer = query_pairs.pop("pgbouncer", "").lower()

    is_local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if sslmode == "disable":
        ssl_arg: str | bool = False
    elif sslmode in {"require", "verify-ca", "verify-full"}:
        ssl_arg = "require"
    elif sslmode in {"prefer", "allow"}:
        ssl_arg = "prefer"
    else:
        ssl_arg = False if is_local else "require"

    port = parts.port or 5432
    is_transaction_pooler = port == 6543 or pgbouncer == "true"

    connect_args: dict[str, Any] = {
        "ssl": ssl_arg,
        "timeout": _CONNECT_TIMEOUT_SECONDS,
    }
    if is_transaction_pooler:
        # Supavisor transaction mode does not support prepared statement caching.
        connect_args["statement_cache_size"] = 0

    rebuilt_query = urlencode(query_pairs)
    sqlalchemy_url = urlunsplit(
        (target_scheme, parts.netloc, parts.path, rebuilt_query, parts.fragment)
    )
    return NormalizedDbConfig(
        sqlalchemy_url=sqlalchemy_url,
        connect_args=connect_args,
        use_null_pool=is_transaction_pooler,
        host=parts.hostname,
        port=port,
    )


def build_async_engine(raw_url: str) -> tuple[AsyncEngine, NormalizedDbConfig]:
    """Create a configured SQLAlchemy AsyncEngine for the given database URI."""
    cfg = normalize_async_db_url(raw_url)
    engine_kwargs: dict[str, Any] = {
        "connect_args": cfg.connect_args,
        "pool_pre_ping": True,
        # Replace connections before the pooler drops them as idle.
        "pool_recycle": 240,
    }
    if cfg.use_null_pool:
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs["pool_size"] = 2
        engine_kwargs["max_overflow"] = 2
    return create_async_engine(cfg.sqlalchemy_url, **engine_kwargs), cfg


class DatabaseManager:
    """Manages async DB connectivity with automatic fallback from direct URL to pooler."""

    def __init__(self, primary_url: str, pooler_url: str = "") -> None:
        self._primary_url = primary_url.strip()
        self._pooler_url = pooler_url.strip()
        self._engine: AsyncEngine | None = None
        self._session_maker: async_sessionmaker[AsyncSession] | None = None
        self._target: DbTarget | None = None
        self._host: str | None = None
        self._port: int | None = None
        self._fallback_used = False
        self._tables_ready = False
        self._lock = asyncio.Lock()

    async def _probe_engine(self, engine: AsyncEngine) -> float:
        start = time.perf_counter()
        async with asyncio.timeout(_CONNECT_TIMEOUT_SECONDS + 1.0):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        return round((time.perf_counter() - start) * 1000.0, 2)

    async def _try_target(
        self, raw_url: str, target: DbTarget, fallback_used: bool
    ) -> DbHealthStatus:
        engine, cfg = build_async_engine(raw_url)
        try:
            latency_ms = await self._probe_engine(engine)
        except Exception as exc:
            await engine.dispose()
            return DbHealthStatus(
                connected=False,
                target=target,
                host=cfg.host,
                port=cfg.port,
                fallback_used=fallback_used,
                error=sanitize_db_error(exc),
            )

        if self._engine is not None:
            await self._engine.dispose()
        self._engine = engine
        self._session_maker = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        self._target = target
        self._host = cfg.host
        self._port = cfg.port
        self._fallback_used = fallback_used
        return DbHealthStatus(
            connected=True,
            target=target,
            host=cfg.host,
            port=cfg.port,
            latency_ms=latency_ms,
            fallback_used=fallback_used,
            tables_ready=self._tables_ready,
        )

    async def initialize(self) -> DbHealthStatus:
        """Connect using DATABASE_URL first, falling back to DATABASE_POOLER_URL on failure."""
        async with self._lock:
            if not self._primary_url and not self._pooler_url:
                return DbHealthStatus(connected=False, error="DATABASE_URL is not configured")

            last_error: str | None = None
            if self._primary_url:
                status = await self._try_target(
                    self._primary_url, target="direct", fallback_used=False
                )
                if status.connected:
                    logger.info(
                        "Connected to database (%s:%s, target=direct, %.1fms)",
                        status.host,
                        status.port,
                        status.latency_ms or 0.0,
                    )
                    return status
                last_error = status.error
                logger.warning(
                    "Direct DATABASE_URL (%s:%s) failed (%s)%s",
                    status.host,
                    status.port,
                    status.error,
                    " – falling back to DATABASE_POOLER_URL" if self._pooler_url else "",
                )

            if self._pooler_url:
                pooler_status = await self._try_target(
                    self._pooler_url,
                    target="pooler",
                    fallback_used=bool(self._primary_url),
                )
                if pooler_status.connected:
                    logger.info(
                        "Connected to database via pooler (%s:%s, %.1fms)",
                        pooler_status.host,
                        pooler_status.port,
                        pooler_status.latency_ms or 0.0,
                    )
                    return pooler_status
                last_error = pooler_status.error
                logger.error(
                    "Pooler DATABASE_POOLER_URL (%s:%s) failed (%s)",
                    pooler_status.host,
                    pooler_status.port,
                    pooler_status.error,
                )

            return DbHealthStatus(
                connected=False,
                fallback_used=bool(self._primary_url and self._pooler_url),
                error=last_error or "Database connection failed",
            )

    async def check_health(self) -> DbHealthStatus:
        """Run a live SELECT 1 probe, re-initializing with fallback if needed."""
        if self._engine is None:
            return await self.initialize()

        try:
            latency_ms = await self._probe_engine(self._engine)
            return DbHealthStatus(
                connected=True,
                target=self._target,
                host=self._host,
                port=self._port,
                latency_ms=latency_ms,
                fallback_used=self._fallback_used,
                tables_ready=self._tables_ready,
            )
        except Exception as exc:
            logger.warning(
                "Active database probe failed (%s); re-initializing connection",
                sanitize_db_error(exc),
            )
            await self.dispose()
            return await self.initialize()

    async def ensure_schema(self, demo_app_url: str = "", demo_user: str = "") -> bool:
        """Create tables if missing, enable Postgres RLS, and seed initial demo data."""
        if self._engine is None:
            status = await self.initialize()
            if not status.connected or self._engine is None:
                return False

        import app.models  # noqa: F401
        from app.seed import seed_initial_data

        async with self._engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)

        if self._engine.dialect.name == "postgresql":
            # ALTER TABLE takes an exclusive lock. Only alter what actually needs it, one table
            # per short transaction, so a second process starting up (uvicorn --reload) or
            # live queries cannot deadlock against a lock held across every table.
            for table_name, column_ddl in _ADDED_COLUMNS:
                column = column_ddl.split()[0]
                async with self._engine.begin() as conn:
                    exists = (
                        await conn.execute(
                            text(
                                "SELECT 1 FROM information_schema.columns WHERE table_schema = "
                                "'public' AND table_name = :t AND column_name = :c"
                            ),
                            {"t": table_name, "c": column},
                        )
                    ).first()
                    if exists is None:
                        await conn.execute(text("SET LOCAL lock_timeout = '10s'"))
                        await conn.execute(
                            text(
                                f'ALTER TABLE public."{table_name}" '
                                f"ADD COLUMN IF NOT EXISTS {column_ddl}"
                            )
                        )
            async with self._engine.begin() as conn:
                rows = await conn.execute(
                    text(
                        "SELECT c.relname FROM pg_class c JOIN pg_namespace n "
                        "ON n.oid = c.relnamespace WHERE n.nspname = 'public' "
                        "AND c.relkind = 'r' AND NOT c.relrowsecurity"
                    )
                )
                missing_rls = {r[0] for r in rows} & set(SQLModel.metadata.tables)
            for table_name in sorted(missing_rls):
                async with self._engine.begin() as conn:
                    await conn.execute(text("SET LOCAL lock_timeout = '10s'"))
                    await conn.execute(
                        text(f'ALTER TABLE public."{table_name}" ENABLE ROW LEVEL SECURITY')
                    )

        if self._session_maker is not None:
            async with self._session_maker() as db_session:
                await seed_initial_data(db_session, demo_app_url=demo_app_url, demo_user=demo_user)

        self._tables_ready = True
        return True

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield an AsyncSession backed by the active engine."""
        if self._session_maker is None:
            status = await self.initialize()
            if not status.connected or self._session_maker is None:
                raise RuntimeError(status.error or "Database is not initialized")
        async with self._session_maker() as db_session:
            yield db_session

    async def dispose(self) -> None:
        """Dispose active database connection pool."""
        async with self._lock:
            if self._engine is not None:
                await self._engine.dispose()
                self._engine = None
            self._session_maker = None
            self._target = None
            self._host = None
            self._port = None
            self._fallback_used = False
            self._tables_ready = False
