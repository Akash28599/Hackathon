"""Closing the open form or pop-up: fast path, mock model and the request pattern."""

from __future__ import annotations

from typing import Any

import pytest

from agent.agents.session_runner import _CLOSE_REQUEST, ConversationSession
from agent.config import AgentConfig
from agent.state import CallState, EventBus
from app.seed import ORBIT_PRODUCT_MAP


def _session(call_id: str) -> ConversationSession:
    sess = ConversationSession(
        state=CallState(call_id=call_id),
        bus=EventBus(call_id),
        product_map=ORBIT_PRODUCT_MAP,
        config=AgentConfig(mock_mode="on"),
        enable_tts_audio=False,
    )
    sess._has_introduced = True
    return sess


@pytest.mark.parametrize(
    "text",
    ["close the form", "close this", "cancel", "close the add new lead form", "close that popup"],
)
def test_close_requests_match(text: str) -> None:
    assert _CLOSE_REQUEST.search(text)


@pytest.mark.parametrize(
    "text", ["close the call", "close the app", "close the laptop", "end the call"]
)
def test_closing_the_call_or_app_is_not_a_close_request(text: str) -> None:
    assert not _CLOSE_REQUEST.search(text)


def test_close_then_navigate_closes_first_then_opens_the_page() -> None:
    res = _session("close-1")._maybe_fast_nav_result("close the lead page take me to dashboard")
    assert res is not None
    assert [tc.name for tc in res.tool_calls] == ["close_dialog", "show_feature"]
    assert res.tool_calls[1].arguments == {"feature_id": "dashboard_overview"}


def test_plain_close_needs_no_permission() -> None:
    res = _session("close-2")._maybe_fast_nav_result("close the form")
    assert res is not None
    assert [tc.name for tc in res.tool_calls] == ["close_dialog"]
    assert res.text == "Sure, closed."


@pytest.mark.asyncio
async def test_mock_model_closes_the_form_in_one_step() -> None:
    sess = _session("close-3")
    events: list[str] = []

    async def _cap(evt: str, payload: dict[str, Any]) -> None:
        events.append(evt)

    sess.bus.subscribe(_cap)
    res = await sess.handle_prospect_message("please close this form")
    assert [t["tool"] for t in res["tools"]] == ["close_dialog"]
    assert res["reply"] == "Sure, closed."
    assert "dialog.closed" in events
