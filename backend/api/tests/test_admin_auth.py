"""Admin login, route protection, and post-call report email (no database needed)."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import report_email
from app.auth import issue_admin_token, verify_admin_token
from app.config import Settings
from app.main import create_app
from app.routers import admin as admin_router


@pytest.fixture
def admin_settings(sample_settings: Settings) -> Settings:
    return sample_settings.model_copy(
        update={
            "admin_email": "Admin@MetaMate.ai",
            "admin_password": SecretStr("correct horse"),
            "admin_report_emails": "",
            "resend_api_key": SecretStr(""),
            "smtp_host": "",
        }
    )


@pytest.fixture(autouse=True)
def _reset_lockout() -> None:
    admin_router._failures.clear()


def _client(settings: Settings) -> httpx.AsyncClient:
    app = create_app(settings=settings)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


def test_token_roundtrip_and_tamper(admin_settings: Settings) -> None:
    token, exp = issue_admin_token(admin_settings)
    assert exp > time.time()
    claims = verify_admin_token(admin_settings, token)
    assert claims is not None and claims["sub"] == "admin@metamate.ai"
    payload, sig = token.rsplit(".", 1)
    assert verify_admin_token(admin_settings, f"{payload}.{sig[:-2]}xx") is None
    # Changing the password invalidates outstanding sessions
    rotated = admin_settings.model_copy(update={"admin_password": SecretStr("new pass")})
    assert verify_admin_token(rotated, token) is None


async def test_login_and_protected_routes(admin_settings: Settings) -> None:
    async with _client(admin_settings) as client:
        for path in ("/api/setup", "/api/team/overview", "/api/analytics", "/api/calls"):
            assert (await client.get(path)).status_code == 401, path

        bad = await client.post(
            "/api/admin/login", json={"email": "admin@metamate.ai", "password": "wrong"}
        )
        assert bad.status_code == 401

        ok = await client.post(
            "/api/admin/login", json={"email": " ADMIN@metamate.ai ", "password": "correct horse"}
        )
        assert ok.status_code == 200
        token = ok.json()["token"]
        me = await client.get("/api/admin/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "admin@metamate.ai"


async def test_login_lockout_after_repeated_failures(admin_settings: Settings) -> None:
    async with _client(admin_settings) as client:
        for _ in range(5):
            await client.post("/api/admin/login", json={"email": "x@y.z", "password": "nope"})
        locked = await client.post(
            "/api/admin/login", json={"email": "admin@metamate.ai", "password": "correct horse"}
        )
        assert locked.status_code == 429


async def test_login_unconfigured_returns_503(sample_settings: Settings) -> None:
    async with _client(sample_settings) as client:
        res = await client.post("/api/admin/login", json={"email": "a@b.c", "password": "x"})
        assert res.status_code == 503
        assert (await client.get("/api/setup")).status_code == 401


def test_team_websocket_requires_token(admin_settings: Settings) -> None:
    app = create_app(settings=admin_settings)
    with (
        TestClient(app) as tc,
        pytest.raises(WebSocketDisconnect) as exc,
        tc.websocket_connect("/ws/team") as ws,
    ):
        ws.receive_json()
    assert exc.value.code == 1008


def test_report_email_escapes_and_links(admin_settings: Settings) -> None:
    subject, text, html = report_email.build_report_email(
        call_id="call-1",
        prospect={"name": "Tolu <script>", "company": "Lekki & Co"},
        report={
            "summary": "Asked about <b>pricing</b>",
            "intent_score": 72,
            "owner": "Joy",
            "questions": [{"text": "Is there SSO?"}],
            "handoffs": [{"person": "Joy", "role": "sales", "reason": "15% discount"}],
            "next_step": {"type": "meeting", "when": "Tomorrow 10:00"},
        },
        started_at=datetime(2026, 12, 11, 10, 0, tzinfo=UTC),
        ended_at=datetime(2026, 12, 11, 10, 0, tzinfo=UTC) + timedelta(minutes=7, seconds=5),
        web_url="http://localhost:3000/",
    )
    assert subject == "MetaMate call report: Lekki & Co (Tolu <script>) — intent 72/100"
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "&lt;b&gt;pricing&lt;/b&gt;" in html
    assert "http://localhost:3000/analytics/call-1" in html and "7m 05s" in text
    assert "Joy (sales): 15% discount" in text


async def test_report_email_smtp_and_mock(
    admin_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    common: dict[str, Any] = {
        "call_id": "c1",
        "prospect": {"name": "T", "company": "C"},
        "report": {"summary": "s"},
        "started_at": None,
        "ended_at": None,
    }
    mock = await report_email.send_admin_call_report(admin_settings, **common)
    assert mock["mode"] == "mock"

    sent: dict[str, Any] = {}
    monkeypatch.setattr(
        report_email, "_send_smtp", lambda s, to, subj, text, html: sent.update(to=to, subj=subj)
    )
    smtp_cfg = admin_settings.model_copy(
        update={"smtp_host": "smtp.example.com", "admin_report_emails": "a@x.com, b@x.com"}
    )
    res = await report_email.send_admin_call_report(smtp_cfg, **common)
    assert res == {"delivered": True, "mode": "smtp", "to": ["a@x.com", "b@x.com"]}
    assert sent["to"] == ["a@x.com", "b@x.com"]
