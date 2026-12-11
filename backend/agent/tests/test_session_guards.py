"""Session-level guards: destructive requests, language switching, interpreter hand-back,
LLM history and PII masking. All in mock mode, with no network or browser."""

from __future__ import annotations

from typing import Any

import pytest

from agent.agents.session_runner import _DESTRUCTIVE_REQUEST_RE, ConversationSession
from agent.config import AgentConfig
from agent.speech.language_router import detect_utterance_language
from agent.state import CallState, EventBus, mask_pii
from app.seed import ORBIT_PRODUCT_MAP


def _session(call_id: str) -> tuple[ConversationSession, list[tuple[str, dict[str, Any]]]]:
    bus = EventBus(call_id)
    events: list[tuple[str, dict[str, Any]]] = []

    async def _cap(evt: str, payload: dict[str, Any]) -> None:
        inner = payload.get("data")
        events.append((evt, inner if isinstance(inner, dict) else payload))

    bus.subscribe(_cap)
    sess = ConversationSession(
        state=CallState(call_id=call_id),
        bus=bus,
        product_map=ORBIT_PRODUCT_MAP,
        config=AgentConfig(mock_mode="on"),
        enable_tts_audio=False,
    )
    return sess, events


@pytest.mark.parametrize(
    "text",
    [
        "Delete all leads",
        "wipe the database",
        "reset the settings",
        "clear all leads",
        "purge the reports",
        "Abeg comot all di leads",
    ],
)
def test_destructive_requests_are_caught(text: str) -> None:
    assert _DESTRUCTIVE_REQUEST_RE.search(text)


@pytest.mark.parametrize(
    "text",
    ["How do I remove a contact?", "clear all filters", "show me the leads", "delete a lead"],
)
def test_product_questions_are_not_destructive(text: str) -> None:
    assert not _DESTRUCTIVE_REQUEST_RE.search(text)


async def test_delete_all_leads_is_blocked_without_browser_action() -> None:
    sess, events = _session("guard-delete-1")
    sess._has_introduced = True
    res = await sess.handle_prospect_message("Please delete all the leads")
    assert any(evt == "guardrail.blocked" for evt, _ in events)
    assert not any(t.get("tool") in {"show_feature", "freeform_action"} for t in res["tools"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("How far back does the reporting go?", None),
        ("Is there support for Yoruba speakers?", None),
        ("How far, wetin dey happen?", "pcm"),
        ("Can we continue in Yoruba?", "yo"),
        ("Explain this in Hindi please", "hi"),
        ("Kedụ ka ọ dị?", "ig"),
    ],
)
def test_language_switch_detection(text: str, expected: str | None) -> None:
    assert detect_utterance_language(text, current_lang="en-IN") == expected


async def test_hand_back_ends_interpreter_mode() -> None:
    sess, events = _session("interp-handback-1")
    sess._has_introduced = True
    sess.state.language = "pcm"
    sess.state.active_agent = "human"
    sess.state.interpreter_mode = True
    await sess.handle_prospect_message("Back to MetaMate please")
    assert sess.state.active_agent == "metamate"
    assert sess.state.interpreter_mode is False
    assert any(evt == "interpreter.toggled" and not data.get("enabled") for evt, data in events)


def test_llm_history_merges_step_clips_and_skips_team_notes() -> None:
    sess, _ = _session("history-1")
    st = sess.state
    st.add_transcript_turn(speaker="Prospect", role="prospect", text="Show me how to add a lead")
    for line in ("Opening Leads.", "Clicking New Lead.", "Typing the company name.", "Saving it."):
        st.add_transcript_turn(speaker="MetaMate", role="metamate", text=line)
    st.add_transcript_turn(speaker="MetaMate", role="metamate", text="Briefing", audience="team")
    st.add_transcript_turn(speaker="Prospect", role="prospect", text="Now create a new deal")
    history = sess._llm_history(4)
    assert [m["role"] for m in history] == ["user", "assistant", "user"]
    assert "add a lead" in history[0]["content"]
    assert "Briefing" not in " ".join(m["content"] for m in history)


def test_mask_pii_keeps_times_and_amounts() -> None:
    assert mask_pii("Booked for 2026-12-11 16:30 WAT") == "Booked for 2026-12-11 16:30 WAT"
    assert "240000000" in mask_pii("deal worth 240000000 naira")
    assert "[phone-redacted]" in mask_pii("call me on +234 803 123 4567")
