"""Scheduling API against live Postgres (opt-in: METAMATE_LIVE_TESTS=1).

Books one meeting from the real roster, proves a double booking is refused, cancels it and then
deletes the row. Emails are disabled (no SMTP/Resend) and Google is not called (no API key).
"""

from __future__ import annotations

import os

import httpx
import pytest
from pydantic import SecretStr
from sqlmodel import delete

from agent.config import AgentConfig, get_agent_config
from app.config import Settings
from app.main import create_app
from app.models import ScheduledMeeting

LIVE_TESTS = os.environ.get("METAMATE_LIVE_TESTS") == "1"


@pytest.mark.skipif(not LIVE_TESTS, reason="live DB test; set METAMATE_LIVE_TESTS=1 to run")
async def test_book_conflict_cancel_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        admin_email="admin@metamate.test",
        admin_password=SecretStr("test-admin-pass"),
        resend_api_key=SecretStr(""),
        smtp_host="",
        google_calendar_api_key=SecretStr(""),
    )
    if not settings.database_url.get_secret_value():
        pytest.skip("DATABASE_URL not configured")
    monkeypatch.setenv("MOCK_MODE", "on")
    get_agent_config.cache_clear()

    app = create_app(settings=settings)
    rt = app.state.runtime
    rt.agent_config = AgentConfig(mock_mode="on", google_calendar_api_key=SecretStr(""))
    created: list[str] = []
    transport = httpx.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://testserver") as client,
        ):
            assert (await client.get("/api/scheduling/meetings")).status_code == 401
            login = await client.post(
                "/api/admin/login",
                json={"email": "admin@metamate.test", "password": "test-admin-pass"},
            )
            client.headers["Authorization"] = f"Bearer {login.json()['token']}"

            # Roster fields are served (columns exist after the idempotent migration)
            setup = (await client.get("/api/setup")).json()
            assert all("work_days" in m for m in setup["team_members"])

            # A bad roster is refused before anything is written
            bad = await client.put(
                "/api/setup/team",
                json={"members": [{"name": "X", "work_start": "18:00", "work_end": "09:00"}]},
            )
            assert bad.status_code == 422

            avail = await client.get("/api/scheduling/availability", params={"role": "sales"})
            assert avail.status_code == 200
            slots = avail.json()["slots"]
            if not slots:
                pytest.skip("No open sales roster slot in the next week")
            slot = slots[0]
            body = {
                "start_at": slot["start"],
                "end_at": slot["end"],
                "team_member_id": slot["member_ids"][0],
                "role": "sales",
                "prospect_name": "Test Prospect",
                "prospect_email": "guest@lagos.example",
                "topic": "Scheduling API test",
            }
            booked = await client.post("/api/scheduling/meetings", json=body)
            assert booked.status_code == 200, booked.text
            meeting = booked.json()["meeting"]
            created.append(meeting["id"])
            assert meeting["invite_status"] == "mock"

            clash = await client.post("/api/scheduling/meetings", json=body)
            assert clash.status_code == 409 and "busy" in clash.json()["detail"]

            upcoming = (await client.get("/api/scheduling/meetings")).json()["meetings"]
            assert meeting["id"] in {m["id"] for m in upcoming}

            # The booked slot is no longer offered for that teammate
            again = (
                await client.get("/api/scheduling/availability", params={"role": "sales"})
            ).json()["slots"]
            assert not any(
                s["start"] == slot["start"] and body["team_member_id"] in s["member_ids"]
                for s in again
            )

            cancelled = await client.post(f"/api/scheduling/meetings/{meeting['id']}/cancel")
            assert cancelled.json()["meeting"]["status"] == "cancelled"
            rebook = await client.post("/api/scheduling/meetings", json=body)
            assert rebook.status_code == 200
            created.append(rebook.json()["meeting"]["id"])
    finally:
        if created:
            async with rt.db.session() as sess:
                await sess.execute(
                    delete(ScheduledMeeting).where(ScheduledMeeting.id.in_(created))  # type: ignore[attr-defined]
                )
                await sess.commit()
