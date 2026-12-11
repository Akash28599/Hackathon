"""Customer, English-only teammate and MetaMate in one call: MetaMate interprets Hindi only."""

from __future__ import annotations

from typing import Any

from agent.agents.session_runner import ConversationSession, _is_plain_english
from agent.config import AgentConfig
from agent.state import CallState, EventBus
from app.seed import ORBIT_PRODUCT_MAP


def _session(
    call_id: str, language: str
) -> tuple[ConversationSession, list[tuple[str, dict[str, Any]]]]:
    bus = EventBus(call_id)
    events: list[tuple[str, dict[str, Any]]] = []

    async def _cap(evt: str, payload: dict[str, Any]) -> None:
        inner = payload.get("data")
        events.append((evt, inner if isinstance(inner, dict) else payload))

    bus.subscribe(_cap)
    sess = ConversationSession(
        state=CallState(call_id=call_id, language=language),
        bus=bus,
        product_map=ORBIT_PRODUCT_MAP,
        config=AgentConfig(mock_mode="on"),
        enable_tts_audio=False,
    )
    sess._has_introduced = True
    return sess, events


def _interpreter_turns(events: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    return [p for e, p in events if e == "transcript.turn" and p.get("role") == "interpreter"]


def test_plain_english_check() -> None:
    assert _is_plain_english("Can you show me the pricing for ten users?")
    assert not _is_plain_english("इसकी कीमत कितनी है?")
    assert not _is_plain_english("mujhe leads dikhao")


async def test_english_customer_and_teammate_talk_directly() -> None:
    sess, events = _session("three-way-en", "en-IN")
    res = await sess.announce_human_joined("Priya", "Sales")
    assert res["interpreter_mode"] is False
    events.clear()
    out = await sess.handle_prospect_message("What does the Growth plan include?")
    assert out.get("quiet_mode") is True  # the teammate answers; MetaMate does not talk over them
    assert _interpreter_turns(events) == []


async def test_hindi_is_translated_for_the_team_then_english_is_not() -> None:
    sess, events = _session("three-way-hi", "en-IN")
    await sess.announce_human_joined("Priya", "Sales")
    events.clear()

    out = await sess.handle_prospect_message("नमस्ते, इसकी कीमत कितनी है?")
    assert sess.state.interpreter_mode is True
    assert out["audience"] == "team" and out["tgt"] == sess.state.team_language
    assert len(_interpreter_turns(events)) == 1

    # The teammate replies in English: translated into Hindi for the customer.
    events.clear()
    team = await sess.handle_prospect_message(
        "The Growth plan is for teams up to fifty people.",
        speaker_name="Priya",
        speaker_role="team",
    )
    assert team["audience"] == "prospect" and team["tgt"] == "hi"

    # The customer switches to English: no more translation, everyone talks directly.
    events.clear()
    out = await sess.handle_prospect_message("Okay, can I start a free trial?")
    assert sess.state.interpreter_mode is False
    assert out.get("quiet_mode") is True
    assert _interpreter_turns(events) == []

    # Hindi again: interpreting starts again by itself.
    events.clear()
    await sess.handle_prospect_message("ठीक है, धन्यवाद")
    assert sess.state.interpreter_mode is True
    assert len(_interpreter_turns(events)) == 1


async def test_customer_can_tell_the_agent_to_drive_the_screen() -> None:
    sess, _ = _session("three-way-cmd", "en-IN")
    await sess.announce_human_joined("Priya", "Sales")

    out = await sess.handle_prospect_message("Can you show me the leads?")
    assert not out.get("quiet_mode")
    assert [t["tool"] for t in out["tools"]] == ["show_feature"]
    assert sess.state.active_agent == "human"  # the teammate still leads the conversation

    # A question for the teammate is still left to them.
    out = await sess.handle_prospect_message("What discount can you give for fifty users?")
    assert out.get("quiet_mode") is True


async def test_hindi_screen_request_is_acted_on_not_just_translated() -> None:
    sess, events = _session("three-way-cmd-hi", "hi")
    await sess.announce_human_joined("Priya", "Sales")
    events.clear()
    out = await sess.handle_prospect_message("मुझे लीड्स दिखाओ")
    # Routed to MetaMate (which answers in Hindi and drives the screen), not only translated.
    # The offline mock model cannot read Hindi script, so the tool choice is not checked here.
    assert not out.get("interpreter")
    assert not out.get("quiet_mode")
    assert out["reply"]
