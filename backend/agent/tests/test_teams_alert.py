"""Microsoft Teams handoff alert: Adaptive Card payload, @mentions, webhook send + mock."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import SecretStr

from agent.config import AgentConfig
from agent.tools import handoff

PROSPECT = {"name": "Tolu", "company": "Lekki Logistics", "team_size": 12}
JOIN = "https://demo.example/call/abc?role=team&member=Amaka%20Okafor&code=x1"


def _card(member: dict[str, Any]) -> dict[str, Any]:
    return handoff.build_teams_card(
        member=member,
        prospect=PROSPECT,
        features_shown=["add_lead"],
        reason="Discount request",
        intent_score=72,
        join_url=JOIN,
        checked_candidates=[{"name": "Amaka Okafor", "available_now": True}],
    )


def test_card_has_join_button_and_workflows_envelope() -> None:
    payload = _card({"name": "Amaka Okafor", "role": "sales", "email": "amaka@orbitcrm.test"})
    assert payload["type"] == "message"
    assert payload["recipient"] == ""  # placeholder email is never used as a DM target
    att = payload["attachments"][0]
    assert att["contentType"] == "application/vnd.microsoft.card.adaptive"
    card = att["content"]
    assert card["actions"] == [
        {
            "type": "Action.OpenUrl",
            "title": "Answer & Join Live Call",
            "url": JOIN,
            "style": "positive",
        }
    ]
    facts = {f["title"]: f["value"] for f in card["body"][2]["facts"]}
    assert facts["Prospect"] == "Tolu (Lekki Logistics)"
    assert facts["Availability checked"] == "Amaka Okafor: Free"
    # Placeholder demo email -> no @mention entity (Teams would reject an unknown user)
    assert "entities" not in card["msteams"]


def test_real_email_is_mentioned() -> None:
    payload = _card({"name": "Amaka Okafor", "role": "sales", "email": "amaka@company.com"})
    assert payload["recipient"] == "amaka@company.com"  # for direct-chat workflows
    card = payload["attachments"][0]["content"]
    assert "<at>Amaka Okafor</at>" in card["body"][1]["text"]
    assert card["msteams"]["entities"][0]["mentioned"] == {
        "id": "amaka@company.com",
        "name": "Amaka Okafor",
    }


@pytest.mark.asyncio
async def test_send_without_webhook_is_mock() -> None:
    cfg = AgentConfig(teams_webhook_url=SecretStr(""))
    res = await handoff.send_teams_notification({"type": "message"}, config=cfg)
    assert res["delivered"] is False
    assert res["mode"] == "mock"


@pytest.mark.asyncio
async def test_send_posts_to_webhook(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: dict[str, Any] = {}

    class _Resp:
        def raise_for_status(self) -> None:
            return None

    class _Client:
        def __init__(self, **_: Any) -> None:
            pass

        async def __aenter__(self) -> _Client:
            return self

        async def __aexit__(self, *_: Any) -> None:
            return None

        async def post(self, url: str, json: dict[str, Any]) -> _Resp:
            sent["url"], sent["json"] = url, json
            return _Resp()

    monkeypatch.setattr(handoff.httpx, "AsyncClient", _Client)
    cfg = AgentConfig(teams_webhook_url=SecretStr("https://example.invalid/workflows/hook"))
    payload = {"type": "message", "attachments": []}
    res = await handoff.send_teams_notification(payload, config=cfg)
    assert res == {"delivered": True, "mode": "teams", "payload": payload}
    assert sent == {"url": "https://example.invalid/workflows/hook", "json": payload}


def _offline_cfg() -> AgentConfig:
    # mock_mode=on + blank webhooks/keys: no Slack/Teams/email/calendar traffic from tests
    return AgentConfig(
        mock_mode="on",
        teams_webhook_url=SecretStr(""),
        slack_webhook_url=SecretStr(""),
        resend_api_key=SecretStr(""),
    )


@pytest.mark.asyncio
async def test_busy_roster_slot_is_proposed_not_booked() -> None:
    from agent.state import CallState, EventBus
    from agent.tools.demo_tools import DemoToolExecutor

    roster = [
        {
            "id": "m1",
            "name": "Amaka Okafor",
            "role": "sales",
            "email": "a@orbit.test",
            "is_available": False,
        },
    ]
    route = await handoff.check_team_calendars_and_route_async(
        role="sales",
        team_members=roster,
        routing_rules=None,
        prospect_email="guest@lagos.example",
        reason="Discount",
        config=_offline_cfg(),
    )
    assert route["booked_slot"] is None and route["calendar_booked"] is False
    assert route["proposed_slot"] and "invite_sent_to" not in route

    state = CallState(call_id="busy-1", prospect={"name": "Tolu"})
    events: list[tuple[str, dict[str, Any]]] = []

    async def _cap(evt: str, payload: dict[str, Any]) -> None:
        events.append((evt, payload["data"]))

    bus = EventBus("busy-1")
    bus.subscribe(_cap)
    ex = DemoToolExecutor(
        state=state,
        bus=bus,
        product_map={"features": []},
        team_members=roster,
        config=_offline_cfg(),
    )
    entry = await ex.execute("request_human", {"role": "sales", "reason": "15% discount"})
    assert entry["status"] == "proposed" and entry["calendar_booked"] is False
    msg = entry["message"].lower()
    assert "proposed time" in msg and "booked" not in msg and "invite" not in msg
    assert any(e == "handoff.requested" for e, _ in events)

    step = await ex.execute("secure_next_step", {"type": "meeting"})
    assert step["when"].startswith("Proposed ") and "to be confirmed" in step["when"]
