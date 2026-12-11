"""Meeting scheduling: roster windows, Google busy (API key), slot choice parsing, booking flow."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import SecretStr

from agent.config import AgentConfig
from agent.llm import MockLLM
from agent.state import CallState, EventBus
from agent.tools import scheduling
from agent.tools.demo_tools import DemoToolExecutor
from agent.tools.scheduling import (
    InMemoryMeetingStore,
    SlotTakenError,
    compute_open_slots,
    parse_day,
    resolve_requested_slot,
    roster_for,
    within_roster,
)

LAGOS = ZoneInfo("Africa/Lagos")
KOLKATA = ZoneInfo("Asia/Kolkata")


def _cfg(**overrides: Any) -> AgentConfig:
    base: dict[str, Any] = {
        "mock_mode": "on",
        "google_calendar_api_key": SecretStr(""),
        "resend_api_key": SecretStr(""),
        "slack_webhook_url": SecretStr(""),
        "teams_webhook_url": SecretStr(""),
        "prospect_timezone": "Africa/Lagos",
        "app_timezone": "Asia/Kolkata",
    }
    base.update(overrides)
    return AgentConfig(**base)


ALL_DAY = {"work_days": "mon,tue,wed,thu,fri,sat,sun", "work_start": "00:00", "work_end": "23:59"}


def test_roster_window_respects_member_timezone_and_days() -> None:
    member = {
        "timezone": "Asia/Kolkata",
        "work_days": "mon,tue",
        "work_start": "10:00",
        "work_end": "18:00",
    }
    roster = roster_for(member, "UTC")
    # Monday 15 Dec 2026, 10:00-10:30 IST = 04:30-05:00 UTC
    start = datetime(2026, 12, 14, 4, 30, tzinfo=UTC)
    assert within_roster(roster, start, start + timedelta(minutes=30))
    # 17:45 IST start runs past 18:00
    late = datetime(2026, 12, 14, 12, 15, tzinfo=UTC)
    assert not within_roster(roster, late, late + timedelta(minutes=30))
    # Wednesday is not on the roster
    wed = datetime(2026, 12, 16, 5, 0, tzinfo=UTC)
    assert not within_roster(roster, wed, wed + timedelta(minutes=30))


def test_missing_roster_defaults_to_weekday_office_hours() -> None:
    roster = roster_for({}, "Asia/Kolkata")
    assert roster.weekdays == frozenset(range(5))
    assert (roster.start, roster.end) == (time(9, 0), time(18, 0))
    assert roster.timezone == KOLKATA


def test_open_slots_skip_busy_and_booked_times_and_fall_to_next_teammate() -> None:
    now = datetime(2026, 12, 14, 6, 0, tzinfo=UTC)  # Monday 07:00 Lagos
    members = [
        {
            "id": "a",
            "name": "Amaka",
            "timezone": "Africa/Lagos",
            "work_start": "09:00",
            "work_end": "12:00",
        },
        {
            "id": "b",
            "name": "Joy",
            "timezone": "Africa/Lagos",
            "work_start": "09:00",
            "work_end": "12:00",
        },
    ]
    nine = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)  # 09:00 Lagos
    busy = {
        "a": [(nine, nine + timedelta(hours=3))],  # Amaka busy all morning
        "b": [(nine, nine + timedelta(minutes=30))],  # Joy busy 09:00-09:30
    }
    slots = compute_open_slots(
        members,
        busy,
        now=now,
        window_start=now,
        window_end=now + timedelta(days=1),
        duration_minutes=30,
        display_tz=LAGOS,
        default_timezone="Africa/Lagos",
    )
    assert slots, "Joy is free from 09:30"
    first = slots[0]
    assert first["start"] == (nine + timedelta(minutes=30)).isoformat()
    assert first["member_ids"] == ["b"] and first["members"] == ["Joy"]
    assert first["label"] == "Mon 14 Dec, 9:30 AM WAT"
    assert len(slots) <= 2  # at most two offers per day


def test_open_slots_filter_by_part_of_day() -> None:
    now = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    members = [{"id": "a", "name": "Amaka", "timezone": "Africa/Lagos"}]
    slots = compute_open_slots(
        members,
        {},
        now=now,
        window_start=now,
        window_end=now + timedelta(days=1),
        duration_minutes=30,
        display_tz=LAGOS,
        default_timezone="Africa/Lagos",
        time_of_day="afternoon",
    )
    assert slots and all(
        12 <= datetime.fromisoformat(s["start"]).astimezone(LAGOS).hour < 17 for s in slots
    )


def test_parse_day_variants() -> None:
    today = date(2026, 12, 14)  # Monday
    assert parse_day("tomorrow afternoon", today=today) == date(2026, 12, 15)
    assert parse_day("can we do Thursday?", today=today) == date(2026, 12, 17)
    assert parse_day("next monday", today=today) == date(2026, 12, 21)
    assert parse_day("18th Dec", today=today) == date(2026, 12, 18)
    assert parse_day("jan 5", today=today) == date(2027, 1, 5)
    assert parse_day("2026-12-20", today=today) == date(2026, 12, 20)
    assert parse_day("sometime soon", today=today) is None


def test_resolve_requested_slot_by_id_ordinal_label_and_time() -> None:
    now = datetime(2026, 12, 14, 6, 0, tzinfo=UTC)
    s1 = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
    s2 = datetime(2026, 12, 15, 14, 0, tzinfo=UTC)
    offered = [
        {
            "id": "S1",
            "start": s1.isoformat(),
            "label": "Mon 14 Dec, 10:00 AM WAT",
            "member_ids": ["a"],
        },
        {
            "id": "S2",
            "start": s2.isoformat(),
            "label": "Tue 15 Dec, 3:00 PM WAT",
            "member_ids": ["a"],
        },
    ]
    assert resolve_requested_slot("S2", offered, now=now, tz=LAGOS)[0] == s2
    assert resolve_requested_slot("option 1", offered, now=now, tz=LAGOS)[0] == s1
    assert resolve_requested_slot("the second one please", offered, now=now, tz=LAGOS)[0] == s2
    assert resolve_requested_slot("3pm works", offered, now=now, tz=LAGOS)[0] == s2
    assert resolve_requested_slot("Tuesday", offered, now=now, tz=LAGOS)[0] == s2
    start, match = resolve_requested_slot("wednesday 11am", offered, now=now, tz=LAGOS)
    assert start == datetime(2026, 12, 16, 11, 0, tzinfo=LAGOS) and match is None
    assert resolve_requested_slot("whenever", offered, now=now, tz=LAGOS) == (None, None)


def test_google_busy_reads_with_api_key_and_never_guesses(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            f"{request.method} {request.url.path} key={request.headers.get('x-goog-api-key')} query={request.url.query.decode()}"
        )
        if request.url.path.endswith("/freeBusy"):
            return httpx.Response(
                200,
                json={
                    "calendars": {
                        "fb@team.com": {
                            "busy": [
                                {"start": "2026-12-14T09:00:00Z", "end": "2026-12-14T10:00:00Z"}
                            ]
                        },
                        "events@team.com": {"errors": [{"reason": "notFound"}]},
                        "private@team.com": {"errors": [{"reason": "notFound"}]},
                    }
                },
            )
        if "events%40team.com" in str(request.url) or "events@team.com" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "start": {"dateTime": "2026-12-14T11:00:00Z"},
                            "end": {"dateTime": "2026-12-14T11:30:00Z"},
                        },
                        {
                            "transparency": "transparent",
                            "start": {"dateTime": "2026-12-14T12:00:00Z"},
                            "end": {"dateTime": "2026-12-14T13:00:00Z"},
                        },
                        {"start": {"date": "2026-12-15"}, "end": {"date": "2026-12-16"}},
                    ]
                },
            )
        return httpx.Response(404, json={"error": {"code": 404}})

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    start = datetime(2026, 12, 14, tzinfo=UTC)
    res = scheduling.google_busy_sync(
        ["fb@team.com", "events@team.com", "private@team.com", "amaka@orbitcrm.test"],
        start,
        start + timedelta(days=3),
        api_key="test-key",
        timezone="Africa/Lagos",
    )
    assert all("key=test-key" in s for s in seen)
    assert not any("test-key" in s.split("query=")[1] for s in seen)  # never in the URL
    assert "amaka@orbitcrm.test" not in res  # fake calendars are never queried
    assert res["fb@team.com"] == [
        (datetime(2026, 12, 14, 9, 0, tzinfo=UTC), datetime(2026, 12, 14, 10, 0, tzinfo=UTC))
    ]
    events = res["events@team.com"]
    assert events is not None and len(events) == 2  # transparent "free" event ignored
    assert events[1][0] == datetime(2026, 12, 15, tzinfo=LAGOS)  # all-day = busy whole day
    assert res["private@team.com"] is None  # unreadable: unknown, not "free"


def _executor(
    team: list[dict[str, Any]], store: InMemoryMeetingStore | None = None, **state_kw: Any
) -> tuple[DemoToolExecutor, list[tuple[str, dict[str, Any]]]]:
    state = CallState(
        call_id="sched-1", prospect={"name": "Tolu", "company": "Lagos Foods", **state_kw}
    )
    events: list[tuple[str, dict[str, Any]]] = []

    async def _cap(evt: str, payload: dict[str, Any]) -> None:
        events.append((evt, payload.get("data", {})))

    bus = EventBus("sched-1")
    bus.subscribe(_cap)
    ex = DemoToolExecutor(
        state=state,
        bus=bus,
        product_map={"product": "Orbit CRM", "features": []},
        team_members=team,
        config=_cfg(),
        meeting_store=store or InMemoryMeetingStore(),
    )
    return ex, events


@pytest.mark.asyncio
async def test_offer_then_book_after_asking_for_email() -> None:
    team = [
        {"id": "m1", "name": "Joy", "role": "sales", "email": "joy@orbitcrm.test", **ALL_DAY},
        {"id": "m2", "name": "Veera", "role": "ba", "email": "veera@orbitcrm.test", **ALL_DAY},
    ]
    store = InMemoryMeetingStore()
    ex, events = _executor(team, store)

    offer = await ex.execute("check_availability", {"role": "sales"})
    assert offer["ok"] and offer["slots"]
    assert all(s["member_ids"] == ["m1"] for s in offer["slots"])  # BA is not on the sales roster
    assert "Which works best" in offer["message"]
    assert ex.state.offered_slots == offer["slots"]

    ask = await ex.execute("schedule_call", {"slot": "S1"})
    assert ask["ok"] is False and ask["needs"] == "email"
    assert store.meetings == []

    booked = await ex.execute("schedule_call", {"slot": "", "email": "tolu@lagosfoods.ng"})
    assert booked["ok"], booked
    assert booked["person"] == "Joy" and booked["start"] == offer["slots"][0]["start"]
    assert len(store.meetings) == 1 and store.meetings[0]["prospect_email"] == "tolu@lagosfoods.ng"
    assert ex.state.next_step and ex.state.next_step["booked"] is True
    assert ex.state.pending_meeting_slot == "" and ex.state.offered_slots == []
    # Honest wording: memory store sends no invite, so nothing claims one was sent
    assert "will send the invite" in booked["message"]
    await asyncio.sleep(0.05)
    assert any(evt == "meeting.scheduled" for evt, _ in events)
    assert any(evt == "availability.offered" for evt, _ in events)


@pytest.mark.asyncio
async def test_double_booking_moves_to_next_teammate_then_refuses() -> None:
    team = [
        {"id": "m1", "name": "Joy", "role": "sales", **ALL_DAY},
        {"id": "m2", "name": "Mrunali", "role": "sales", **ALL_DAY},
    ]
    store = InMemoryMeetingStore()
    when = (datetime.now(UTC) + timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    slot = when.isoformat()

    people = []
    for _ in range(2):
        ex, _ = _executor(team, store, email="guest@lagos.ng")
        res = await ex.execute("schedule_call", {"slot": slot})
        assert res["ok"], res
        people.append(res["person"])
    assert people == ["Joy", "Mrunali"]

    ex, _ = _executor(team, store, email="third@lagos.ng")
    res = await ex.execute("schedule_call", {"slot": slot})
    assert res["ok"] is False and "isn't free" in res["message"]
    assert len(store.meetings) == 2


@pytest.mark.asyncio
async def test_in_memory_store_rejects_overlap() -> None:
    store = InMemoryMeetingStore()
    s = datetime(2026, 12, 20, 10, tzinfo=UTC)
    m = {
        "team_member_id": "m1",
        "start_at": s.isoformat(),
        "end_at": (s + timedelta(minutes=30)).isoformat(),
    }
    await store.create_meeting(m)
    with pytest.raises(SlotTakenError):
        await store.create_meeting({**m, "start_at": (s + timedelta(minutes=15)).isoformat()})


@pytest.mark.asyncio
async def test_no_roster_for_role_is_honest() -> None:
    ex, _ = _executor([{"id": "m1", "name": "Joy", "role": "sales", **ALL_DAY}])
    res = await ex.execute("check_availability", {"role": "operations"})
    assert res["ok"] is False and "no one on the operations roster" in res["message"]


def test_mock_llm_routes_scheduling_intents() -> None:
    llm = MockLLM()
    common: dict[str, Any] = {
        "agent_role": "metamate",
        "language": "en-IN",
        "prospect": {},
        "has_introduced": True,
        "product_map": {"features": []},
    }
    ask = llm.generate_turn(
        user_text="Can we schedule a call with sales tomorrow afternoon?", **common
    )
    assert [t.name for t in ask.tool_calls] == ["check_availability"]
    assert ask.tool_calls[0].arguments["time_of_day"] == "afternoon"

    mkt = llm.generate_turn(user_text="Can I schedule a call with your marketing team?", **common)
    assert (
        mkt.tool_calls[0].name == "check_availability"
        and mkt.tool_calls[0].arguments["role"] == "marketing"
    )

    pick = llm.generate_turn(
        user_text="The second one works", scheduling={"offered": True}, **common
    )
    assert pick.tool_calls[0].name == "schedule_call"

    email = llm.generate_turn(
        user_text="sure, it's tolu@lagosfoods.ng", scheduling={"pending_slot": "S2"}, **common
    )
    assert email.tool_calls[0].name == "schedule_call"
    assert email.tool_calls[0].arguments == {"slot": "S2", "email": "tolu@lagosfoods.ng"}

    both = llm.generate_turn(
        user_text="Thursday 3pm, my email is tolu@lagosfoods.ng",
        scheduling={"offered": True},
        **common,
    )
    assert both.tool_calls[0].name == "schedule_call"
    assert both.tool_calls[0].arguments["email"] == "tolu@lagosfoods.ng"

    site = llm.generate_turn(user_text="open stripe.com for me", **common)
    assert site.tool_calls[0].name == "explore_website"  # real URLs still open


def test_both_agent_prompts_teach_scheduling() -> None:
    from agent.agents.ava import build_ava_system_prompt
    from agent.agents.metamate import build_metamate_system_prompt

    for build in (build_metamate_system_prompt, build_ava_system_prompt):
        prompt = build({"product": "Orbit CRM", "features": []})
        assert "check_availability" in prompt and "schedule_call" in prompt


@pytest.mark.asyncio
async def test_conversation_offers_then_books_through_the_session() -> None:
    from agent.agents.session_runner import ConversationSession

    state = CallState(call_id="sched-2", prospect={"name": "Tolu", "email": "tolu@lagosfoods.ng"})
    session = ConversationSession(
        state=state,
        bus=EventBus("sched-2"),
        product_map={"product": "Orbit CRM", "features": []},
        team_members=[{"id": "m1", "name": "Joy", "role": "sales", **ALL_DAY}],
        config=_cfg(),
        enable_tts_audio=False,
    )
    await session.handle_prospect_message("Can we schedule a call with sales?")
    assert state.offered_slots
    assert "Meeting slots offered: S1=" in await session._screen_note()

    await session.handle_prospect_message("The first one works")
    assert [m["person"] for m in state.meetings] == ["Joy"]
