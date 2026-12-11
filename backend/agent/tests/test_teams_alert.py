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
