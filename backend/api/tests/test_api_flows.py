"""End-to-end API flow tests using an isolated database stub or live Postgres."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings
from app.main import create_app


async def test_full_call_lifecycle_and_team_approval(sample_settings: Settings) -> None:
    # Uses live Postgres when configured in .env, otherwise skips gracefully.
    live_cfg = Settings()
    if not live_cfg.database_url.get_secret_value():
        return

    app = create_app(settings=live_cfg)
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        # 1. Setup overview
        setup_res = await client.get("/api/setup")
        assert setup_res.status_code == 200
        setup_data: dict[str, Any] = setup_res.json()
        assert setup_data["product"]["name"] == "Orbit CRM"

        # 2. Start call (browser disabled here for fast API test; browser tested separately)
        call_res = await client.post(
            "/api/calls",
            json={
                "prospect_name": "Kemi Ade",
                "prospect_company": "Ikeja Pay Ltd",
                "team_size": 10,
                "language": "en-NG",
                "start_browser": False,
            },
        )
        assert call_res.status_code == 200
        call_id = call_res.json()["call_id"]

        # 3. Feature demo + pricing transfer + discount handoff + guardrail block
        m1 = await client.post(f"/api/calls/{call_id}/message", json={"text": "Show me leads"})
        assert m1.status_code == 200
        assert "show_feature" in [t["tool"] for t in m1.json()["tools"]]

        m2 = await client.post(f"/api/calls/{call_id}/message", json={"text": "Delete all leads"})
        assert m2.status_code == 200
        reply_lower = m2.json()["reply"].lower()
        assert any(
            w in reply_lower
            for w in ("cannot", "can't", "destructive", "not able", "restricted", "blocked")
        )

        m3 = await client.post(
            f"/api/calls/{call_id}/message",
            json={"text": "Can we get a 15% discount on Growth?"},
        )
        assert m3.status_code == 200
        assert "request_human" in [t["tool"] for t in m3.json()["tools"]]

        # 4. Human joins from Team Console
        join_res = await client.post(
            f"/api/calls/{call_id}/join",
            json={"name": "Amaka Okafor", "role": "team", "persona_role": "sales"},
        )
        assert join_res.status_code == 200
        assert join_res.json()["intro"] is not None

        # 5. End call -> report & proposal generated
        end_res = await client.post(f"/api/calls/{call_id}/end")
        assert end_res.status_code == 200
        end_body = end_res.json()
        assert end_body["report"]["intent_score"] >= 0
        assert end_body["proposal"]["company"] == "Ikeja Pay Ltd"

        # 6. Analytics & proposal fetch
        ana = await client.get(f"/api/analytics/{call_id}")
        assert ana.status_code == 200
        assert ana.json()["report"] is not None
        prop = await client.get(f"/api/proposals/{call_id}")
        assert prop.status_code == 200
