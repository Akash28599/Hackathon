"""Unit and integration tests for configuration, DB fallback, and GET /health."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx
import pytest

from app import db as db_module
from app.config import Settings
from app.db import (
    DatabaseManager,
    DbHealthStatus,
    normalize_async_db_url,
    sanitize_db_error,
)
from app.main import create_app
from app.routers.stt import build_deepgram_listen_url, normalize_stt_text


class _FakeConn:
    async def __aenter__(self) -> _FakeConn:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def execute(self, _stmt: object) -> int:
        return 1


class _FakeEngine:
    def __init__(self, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.disposed = False

    def connect(self) -> _FakeConn:
        if self.should_fail:
            raise OSError("Network is unreachable (IPv6)")
        return _FakeConn()

    async def dispose(self) -> None:
        self.disposed = True


class _StubDatabaseManager(DatabaseManager):
    def __init__(self, status: DbHealthStatus) -> None:
        super().__init__(primary_url="", pooler_url="")
        self._status = status

    async def initialize(self) -> DbHealthStatus:
        return self._status

    async def check_health(self) -> DbHealthStatus:
        return self._status

    async def dispose(self) -> None:
        return None


def test_normalize_async_db_url_direct_ssl() -> None:
    cfg = normalize_async_db_url(
        "postgresql://postgres:pw@db.example.supabase.co:5432/postgres?sslmode=require"
    )
    assert cfg.sqlalchemy_url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in cfg.sqlalchemy_url
    assert cfg.connect_args["ssl"] == "require"
    assert cfg.use_null_pool is False
    assert cfg.host == "db.example.supabase.co"
    assert cfg.port == 5432


def test_normalize_async_db_url_transaction_pooler() -> None:
    cfg = normalize_async_db_url(
        "postgres://postgres.ref:pw@aws-1-ap-northeast-2.pooler.supabase.com:6543/postgres?sslmode=require"
    )
    assert cfg.use_null_pool is True
    assert cfg.connect_args["statement_cache_size"] == 0
    assert cfg.port == 6543


def test_sanitize_db_error_scrubs_credentials() -> None:
    exc = RuntimeError(
        "could not connect to postgresql://postgres:topsecret99@db.host:5432/postgres"
    )
    cleaned = sanitize_db_error(exc)
    assert "topsecret99" not in cleaned
    assert "://***@" in cleaned


def test_mock_mode_auto_logs_clear_warnings(
    sample_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    test_logger = logging.getLogger("metamate.test.mock")
    with caplog.at_level(logging.WARNING, logger="metamate.test.mock"):
        warnings = sample_settings.log_mock_warnings(test_logger)

    assert "GROQ_API_KEY missing – using mock LLM" in warnings
    assert any("GROQ_API_KEY missing – using mock LLM" in rec.message for rec in caplog.records)
    assert "super-secret-demo-password" not in caplog.text


async def test_database_manager_fallback_to_pooler(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[_FakeEngine] = []

    def fake_build(raw_url: str) -> tuple[Any, Any]:
        is_direct = "db.direct.supabase.co" in raw_url
        eng = _FakeEngine(should_fail=is_direct)
        created.append(eng)
        cfg = normalize_async_db_url(raw_url)
        return eng, cfg

    monkeypatch.setattr(db_module, "build_async_engine", fake_build)

    mgr = DatabaseManager(
        primary_url="postgresql://postgres:pw@db.direct.supabase.co:5432/postgres?sslmode=require",
        pooler_url="postgresql://postgres.ref:pw@aws-1-ap-northeast-2.pooler.supabase.com:5432/postgres?sslmode=require",
    )
    status = await mgr.initialize()
    assert status.connected is True
    assert status.target == "pooler"
    assert status.fallback_used is True
    assert status.host == "aws-1-ap-northeast-2.pooler.supabase.com"
    assert created[0].disposed is True
    await mgr.dispose()


async def test_health_endpoint_returns_200_when_connected(sample_settings: Settings) -> None:
    stub_db = _StubDatabaseManager(
        DbHealthStatus(
            connected=True,
            target="pooler",
            host="aws-1-ap-northeast-2.pooler.supabase.com",
            port=5432,
            latency_ms=42.5,
            fallback_used=True,
        )
    )
    test_app = create_app(settings=sample_settings, db_manager=stub_db)
    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/health")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"]["connected"] is True
    assert body["database"]["target"] == "pooler"
    assert body["database"]["fallback_used"] is True
    assert body["integrations_mocked"]["llm"] is True
    assert "secretpass" not in resp.text
    assert "super-secret-demo-password" not in resp.text


async def test_health_endpoint_returns_503_when_disconnected(sample_settings: Settings) -> None:
    stub_db = _StubDatabaseManager(
        DbHealthStatus(
            connected=False,
            fallback_used=True,
            error="OSError: connection timed out",
        )
    )
    test_app = create_app(settings=sample_settings, db_manager=stub_db)
    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/health")

    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["database"]["connected"] is False
    assert "secretpass" not in resp.text


# Talks to the real Supabase database: opt-in only (METAMATE_LIVE_TESTS=1).
@pytest.mark.skipif(
    os.environ.get("METAMATE_LIVE_TESTS") != "1",
    reason="live DB test; set METAMATE_LIVE_TESTS=1 to run",
)
async def test_live_supabase_health_endpoint() -> None:
    live_settings = Settings()
    if not live_settings.database_url.get_secret_value():
        pytest.skip("DATABASE_URL not configured in environment")

    live_app = create_app(settings=live_settings)
    transport = httpx.ASGITransport(app=live_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/health")

    await live_app.state.db.dispose()

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"]["connected"] is True
    assert body["database"]["target"] in {"direct", "pooler"}
    assert body["database"]["host"] is not None


def test_deepgram_stt_url_and_brand_normalization() -> None:
    url = build_deepgram_listen_url("en-IN", {"product": "Orbit CRM", "features": []})
    assert "model=nova-3" in url
    assert "language=multi" in url  # English + Hindi in one stream
    assert "encoding=linear16" in url
    assert "sample_rate=16000" in url
    assert "keyterm=MetaMate" in url

    ng_url = build_deepgram_listen_url("en-NG", {"product": "Orbit CRM", "features": []})
    assert "language=multi" in ng_url

    assert normalize_stt_text("hey metayb open lead speech") == "hey MetaMate open leads page"
    assert normalize_stt_text("hey meeta mate open deal speech") == "hey MetaMate open deals page"
    assert normalize_stt_text("company is Mata white") == "company is Mata white"
