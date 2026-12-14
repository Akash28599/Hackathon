"""Scroll on request, plain navigation, "explain this section" and guided-tour pause/resume.

Session tests run in mock mode with no browser or network; the scroll module itself is checked
in a real Chromium page when Playwright's browser is installed.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

import pytest

from agent.agents import session_runner
from agent.agents.session_runner import ConversationSession, accepts_walkthrough
from agent.browser.scroll import parse_scroll_request
from agent.config import AgentConfig
from agent.llm import LLMResult, MockLLM, ToolCallRequest
from agent.state import CallState, EventBus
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
    sess._has_introduced = True
    return sess, events


async def _until(cond: Callable[[], bool], timeout: float = 10.0) -> None:
    end = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > end:
            raise AssertionError("condition not met in time")
        await asyncio.sleep(0.05)


def _agent_lines(sess: ConversationSession) -> list[str]:
    return [str(t.get("text")) for t in sess.state.transcript if t.get("role") == "metamate"]


@pytest.fixture
def quick_tour(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every line "takes" one second to speak, with short pauses, so tests run fast."""
    monkeypatch.setattr(session_runner, "speech_seconds", lambda _text: 1.0)
    monkeypatch.setattr(session_runner, "_TOUR_PAUSE_SEC", 0.0)
    monkeypatch.setattr(session_runner, "_TOUR_DIRECTED_HOLD_SEC", 0.3)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("scroll down", ("down", "")),
        ("scroll up a bit", ("up", "")),
        ("go to the bottom of the page", ("bottom", "")),
        ("take me to the top", ("top", "")),
        ("scroll all the way down to the bottom", ("bottom", "")),
        ("scroll to the pricing section", ("down", "pricing")),
        ("go to leads", None),
        ("what does this section mean", None),
    ],
)
def test_parse_scroll_request(text: str, expected: tuple[str, str] | None) -> None:
    got = parse_scroll_request(text)
    assert (got[:2] if got else None) == expected


def test_go_to_page_and_scroll_is_one_short_acknowledgement() -> None:
    sess, _ = _session("scroll-fast-1")
    res = sess._maybe_fast_nav_result("go to leads and scroll down")
    assert res is not None
    assert [tc.name for tc in res.tool_calls] == ["show_feature", "scroll_page"]
    assert res.tool_calls[0].arguments == {"feature_id": "view_leads"}
    assert res.text == "Here's Lead Capture & Qualification. Scrolling down."


def test_scroll_to_a_section_does_not_open_the_page_of_that_name() -> None:
    sess, _ = _session("scroll-fast-2")
    res = sess._maybe_fast_nav_result("scroll to the reports section")
    assert res is not None
    assert [tc.name for tc in res.tool_calls] == ["scroll_page"]
    assert res.tool_calls[0].arguments == {"direction": "down", "section": "reports"}


def test_explain_requests_are_left_to_the_model() -> None:
    sess, _ = _session("scroll-fast-3")
    assert sess._maybe_fast_nav_result("explain the leads section") is None
    assert sess._maybe_fast_nav_result("tell me about this part") is None


def test_plain_navigation_reply_does_not_explain_the_page() -> None:
    sess, _ = _session("scroll-fast-4")
    res = sess._maybe_fast_nav_result("go to deals")
    assert res is not None
    assert res.text == "Here's Kanban Deals Pipeline."


async def test_scroll_down_runs_the_scroll_tool_and_acknowledges_briefly() -> None:
    sess, events = _session("scroll-run-1")
    res = await sess.handle_prospect_message("scroll down")
    assert [t["tool"] for t in res["tools"]] == ["scroll_page"]
    assert res["tools"][0]["result"]["success"] is True
    assert res["reply"] == "Sure, scrolling down."
    assert any(evt == "page.scrolled" for evt, _ in events)


def test_mock_explains_the_section_in_view() -> None:
    res = MockLLM().generate_turn(
        user_text="explain this section",
        agent_role="metamate",
        language="en-IN",
        prospect={},
        has_introduced=True,
        product_map=ORBIT_PRODUCT_MAP,
        screen_section="Pipeline by stage Discovery 4 deals Proposal 2 deals",
    )
    assert not res.tool_calls
    assert "Pipeline by stage" in res.text


async def test_tour_starts_only_when_asked(quick_tour: None) -> None:
    sess, _ = _session("tour-start-1")
    await sess.handle_prospect_message("show me the leads")
    assert sess._tour_state == "idle"
    res = await sess.handle_prospect_message("Give me a quick demo")
    assert "quick tour" in res["reply"]
    assert sess._tour_state == "running"
    await _until(lambda: "dashboard_overview" in sess._tour_done_ids)
    sess.stop_tour()
    assert sess._tour_state == "stopped"


async def test_tour_resumes_the_view_a_page_request_cut_off(quick_tour: None) -> None:
    sess, _ = _session("tour-resume-1")
    await sess.handle_prospect_message("give me a tour")
    await _until(lambda: "dashboard_overview" in sess._tour_done_ids)
    # The dashboard line is still being heard when the prospect asks for another page.
    res = await sess.handle_prospect_message("go to settings")
    assert res["reply"] == "Here's Workspace Settings."
    assert "dashboard_overview" not in sess._tour_done_ids
    # A plain visit is not a tour stop: settings still comes up in the tour later.
    assert "workspace_settings" not in sess._tour_done_ids
    await _until(lambda: "dashboard_overview" in sess._tour_done_ids)
    assert any(line.startswith("Back to Revenue Dashboard") for line in _agent_lines(sess))
    sess.stop_tour()


async def test_wait_pauses_the_tour_and_continue_picks_it_up(quick_tour: None) -> None:
    sess, _ = _session("tour-pause-1")
    await sess.handle_prospect_message("start the demo")
    await _until(lambda: "dashboard_overview" in sess._tour_done_ids)
    res = await sess.handle_prospect_message("wait")
    assert res["reply"] == "Sure, I'll wait."
    assert sess._tour_state == "paused"
    shown = set(sess._tour_done_ids)
    await asyncio.sleep(1.5)
    assert sess._tour_done_ids == shown  # nothing moves while paused
    res = await sess.handle_prospect_message("continue")
    assert res["reply"] == "Sure, let's continue."
    await _until(lambda: "dashboard_overview" in sess._tour_done_ids)
    res = await sess.handle_prospect_message("stop the tour")
    assert sess._tour_state == "stopped"
    assert "stop the tour" in res["reply"]


async def test_finished_tour_does_not_resume_after_a_request(quick_tour: None) -> None:
    sess, _ = _session("tour-done-1")
    await sess.handle_prospect_message("show me around")
    await _until(lambda: sess._tour_state == "done", timeout=20.0)
    assert "That's the quick tour" in _agent_lines(sess)[-1]
    await sess.handle_prospect_message("scroll down")
    await asyncio.sleep(0.6)
    assert sess._tour_state == "done"


# --- the scroll module in a real browser -------------------------------------------------

_PAGE = """
<html><body style="margin:0">
  <nav style="height:60px">Orbit</nav>
  <main id="main" style="height:600px; overflow-y:auto">
    <h2>Overview</h2><p style="height:700px">Revenue at a glance.</p>
    <h2>Pricing</h2><p style="height:700px">Starter and Growth plans.</p>
    <h2>Team</h2><p style="height:700px">Who owns each account.</p>
  </main>
</body></html>
"""


@pytest.fixture
async def chromium_page() -> Any:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        pytest.skip("Playwright is not installed")
    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.launch()
    except Exception:
        await pw.stop()
        pytest.skip("Chromium is not installed for Playwright")
    page = await browser.new_page(viewport={"width": 1280, "height": 720})
    await page.set_content(_PAGE)
    yield page
    await browser.close()
    await pw.stop()


async def test_scroll_moves_an_inner_scroll_container(chromium_page: Any) -> None:
    from agent.browser.scroll import scroll_viewport, section_in_view

    res = await scroll_viewport(chromium_page, direction="down")
    assert res["success"] and res["scroll_y"] > 300
    res = await scroll_viewport(chromium_page, section="pricing")
    assert res["section"] == "Pricing"
    view = await section_in_view(chromium_page)
    assert view["heading"] == "Pricing"
    assert "Starter and Growth" in view["text"]
    res = await scroll_viewport(chromium_page, direction="top")
    assert res["at_top"]


async def test_a_glide_to_the_bottom_stops_when_told(chromium_page: Any) -> None:
    from agent.browser.scroll import scroll_viewport

    checks = 0

    def _stop() -> bool:
        nonlocal checks
        checks += 1
        return checks > 2

    res = await scroll_viewport(chromium_page, direction="bottom", stop=_stop)
    assert res["stopped"] and not res["at_bottom"]
    assert res["scroll_y"] > 0


# --- greeting asks permission; MetaMate demos itself -----------------------------------


async def _started(call_id: str, name: str = "Ary") -> ConversationSession:
    sess, _ = _session(call_id)
    sess._has_introduced = False
    sess.state.prospect["name"] = name
    await sess.start(start_browser=False)
    sess._quiet_after = 0.0
    return sess


async def test_greeting_uses_the_name_and_asks_before_showing_anything(quick_tour: None) -> None:
    sess = await _started("greet-1")
    greeting = _agent_lines(sess)[0]
    assert greeting.startswith("Hello Ary!")
    assert greeting.endswith("Shall I walk you through Orbit CRM now?")
    await asyncio.sleep(0.5)
    assert sess._tour_state == "idle"  # nothing runs until the prospect agrees


async def test_yes_to_the_offer_starts_the_walkthrough(quick_tour: None) -> None:
    sess = await _started("greet-2")
    res = await sess.handle_prospect_message("Yes please")
    assert res["reply"] == "Great, let's start."
    await _until(lambda: "dashboard_overview" in sess._tour_done_ids)
    sess.stop_tour()


async def test_a_longer_yes_to_the_offer_starts_the_walkthrough(quick_tour: None) -> None:
    sess = await _started("greet-4")
    res = await sess.handle_prospect_message("Yes you can go ahead")
    assert res["reply"] == "Great, let's start."
    await _until(lambda: "dashboard_overview" in sess._tour_done_ids)
    sess.stop_tour()


def _model_calls(sess: ConversationSession, *tool_names: str, text: str = "") -> list[str]:
    """Stand in for the model: answer every turn with these tool calls; record the user text."""
    seen: list[str] = []

    async def _complete_turn(**kwargs: Any) -> LLMResult:
        seen.append(str((kwargs.get("mock_context") or {}).get("user_text", "")))
        return LLMResult(
            text=text,
            tool_calls=[
                ToolCallRequest(
                    id=f"t{i}",
                    name=name,
                    arguments={"feature_id": "dashboard_overview"}
                    if name == "show_feature"
                    else {},
                )
                for i, name in enumerate(tool_names)
            ],
            provider="test",
            model="test",
            latency_ms=0.0,
        )

    sess.llm.complete_turn = _complete_turn  # type: ignore[method-assign]
    return seen


async def test_a_yes_in_any_words_starts_the_tour_through_the_model(quick_tour: None) -> None:
    """A go-ahead the shortcut doesn't know reaches the model, whose tool runs the full tour."""
    sess = await _started("greet-5")
    seen = _model_calls(sess, "start_guided_tour", "show_feature")
    res = await sess.handle_prospect_message("haan chalo, u can go bro")
    assert seen == ["haan chalo, u can go bro"]
    assert res["reply"] == "Great, let's start."
    # The page move in the same turn is dropped: the tour opens every page itself.
    assert [t["tool"] for t in res["tools"]] == []
    await _until(lambda: sess._tour_state == "done", timeout=30)
    assert sess._tour_done_ids == {str(f["id"]) for f in sess._tour_features()}


async def test_the_model_answering_a_question_does_not_start_the_tour(quick_tour: None) -> None:
    sess = await _started("greet-6")
    _model_calls(sess, text="Pricing is handled by our sales team.")
    await sess.handle_prospect_message("yes, but what does it cost?")
    await asyncio.sleep(0.3)
    assert sess._tour_state == "idle"


async def test_the_model_is_told_whether_the_tour_has_started(quick_tour: None) -> None:
    sess = await _started("greet-7")
    assert "Call start_guided_tour" in sess._tour_status_note()
    sess._tour_state = "running"
    assert "in progress" in sess._tour_status_note()
    sess._tour_state = "idle"
    sess.state.active_agent = "ava"  # Ava has no tour tool
    assert sess._tour_status_note() == ""


@pytest.mark.parametrize(
    "text",
    ["Yes, but what does it cost?", "yes show me deals first", "Okay not now", "No thanks"],
)
def test_a_yes_with_another_request_is_not_taken_as_go_ahead(text: str) -> None:
    assert not accepts_walkthrough(text, "Orbit CRM")


async def test_a_specific_request_after_the_greeting_does_not_start_the_tour(
    quick_tour: None,
) -> None:
    sess = await _started("greet-3")
    await sess.handle_prospect_message("show me the deals")
    assert sess._tour_state == "idle"


def test_metamate_urls_are_recognised() -> None:
    from agent.tools.self_demo import is_metamate_url

    cfg = AgentConfig(mock_mode="on", web_url="http://localhost:3000")
    assert is_metamate_url("http://localhost:3000/", cfg)
    assert is_metamate_url("https://web-production-edbbfec1.up.railway.app/", cfg)
    assert not is_metamate_url("http://localhost:3001", cfg)
    assert not is_metamate_url("https://stripe.com", cfg)


async def test_demo_of_metamate_switches_to_its_own_site_and_tours_it(quick_tour: None) -> None:
    sess, _ = _session("self-1")
    res = await sess.handle_prospect_message("give me a demo of MetaMate")
    assert sess.product_map["product"] == "MetaMate"
    assert "quick tour of MetaMate" in res["reply"]
    await _until(lambda: "mm_overview" in sess._tour_done_ids)
    # The admin screens are never part of the tour; the form opens only on request.
    assert all(f["page"] == "/" for f in sess._tour_features())
    assert "mm_start_demo" not in {f["id"] for f in sess._tour_features()}
    sess.stop_tour()
    integrations = next(f for f in sess.product_map["features"] if f["id"] == "mm_integrations")
    line = await sess._tour_line(integrations, first=False, last=False)
    assert "Slack and custom APIs" in line  # descriptions keep their capitals
