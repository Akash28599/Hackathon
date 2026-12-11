"""Meeting scheduling: team roster hours + Google Calendar busy times (API key) + booked meetings.

Availability for a teammate = their weekly roster window, minus busy blocks read from their
Google Calendar with an API key, minus meetings already booked through MetaMate.

An API key can only READ calendars that are shared publicly (at least "See only free/busy").
It cannot create events, so bookings live in our own `meeting_bookings` table and the
invite goes out by email with an .ics attachment (see the API's meeting store).
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Protocol
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

from ..config import AgentConfig, get_agent_config

logger = logging.getLogger(__name__)

DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DEFAULT_WORK_DAYS = "mon,tue,wed,thu,fri"
DEFAULT_WORK_START = "09:00"
DEFAULT_WORK_END = "18:00"
SLOT_STEP_MINUTES = 30
MIN_LEAD_MINUTES = 60  # never offer a slot that starts within the next hour
SEARCH_DAYS = 7
MAX_OFFERED_SLOTS = 6
MAX_SLOTS_PER_DAY = 2

_GOOGLE_API = "https://www.googleapis.com/calendar/v3"
_FAKE_CAL_SUFFIXES = (".test", ".example")

Busy = tuple[datetime, datetime]


class SlotTakenError(Exception):
    """The chosen teammate already has a meeting at that time."""


class MeetingStore(Protocol):
    """Where booked meetings live (the API's database, or memory in tests and mock mode)."""

    async def list_busy(
        self, member_ids: list[str], start: datetime, end: datetime
    ) -> dict[str, list[Busy]]: ...

    async def create_meeting(self, meeting: dict[str, Any]) -> dict[str, Any]: ...


class InMemoryMeetingStore:
    """Fallback store: keeps meetings for this process only (tests, or no database)."""

    def __init__(self) -> None:
        self.meetings: list[dict[str, Any]] = []

    async def list_busy(
        self, member_ids: list[str], start: datetime, end: datetime
    ) -> dict[str, list[Busy]]:
        wanted = set(member_ids)
        out: dict[str, list[Busy]] = {}
        for m in self.meetings:
            mid = str(m.get("team_member_id") or "")
            if mid not in wanted or m.get("status") == "cancelled":
                continue
            s, e = _parse_dt(m["start_at"]), _parse_dt(m["end_at"])
            if s < end and e > start:
                out.setdefault(mid, []).append((s, e))
        return out

    async def create_meeting(self, meeting: dict[str, Any]) -> dict[str, Any]:
        mid = str(meeting.get("team_member_id") or "")
        s, e = _parse_dt(meeting["start_at"]), _parse_dt(meeting["end_at"])
        busy = await self.list_busy([mid], s, e)
        if busy.get(mid):
            raise SlotTakenError(mid)
        row = {
            **meeting,
            "id": f"mem-{len(self.meetings) + 1}",
            "status": "scheduled",
            "invite_delivered": False,
        }
        self.meetings.append(row)
        return row


class ApiMeetingStore:
    """Meeting store for the LiveKit worker process: talks to the FastAPI scheduling endpoints."""

    def __init__(self, config: AgentConfig | None = None) -> None:
        self.config = config or get_agent_config()
        self._token = ""

    async def _headers(self, client: httpx.AsyncClient) -> dict[str, str]:
        if not self._token:
            email = self.config.admin_email.strip()
            password = self.config.admin_password.get_secret_value()
            if email and password:
                resp = await client.post(
                    f"{self.config.api_url.rstrip('/')}/api/admin/login",
                    json={"email": email, "password": password},
                )
                if resp.status_code == 200:
                    self._token = str(resp.json().get("token") or "")
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    async def list_busy(
        self, member_ids: list[str], start: datetime, end: datetime
    ) -> dict[str, list[Busy]]:
        if not member_ids:
            return {}
        base = self.config.api_url.rstrip("/")
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                f"{base}/api/scheduling/busy",
                params={
                    "member_ids": ",".join(member_ids),
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                },
                headers=await self._headers(client),
            )
            resp.raise_for_status()
            raw = dict(resp.json().get("busy") or {})
        return {
            mid: [(_parse_dt(b["start"]), _parse_dt(b["end"])) for b in blocks]
            for mid, blocks in raw.items()
        }

    async def create_meeting(self, meeting: dict[str, Any]) -> dict[str, Any]:
        base = self.config.api_url.rstrip("/")
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{base}/api/scheduling/meetings",
                json=meeting,
                headers=await self._headers(client),
            )
            if resp.status_code == 409:
                raise SlotTakenError(str(meeting.get("team_member_id") or ""))
            resp.raise_for_status()
            return dict(resp.json().get("meeting") or {})


# ---------------------------------------------------------------------------
# Roster
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Roster:
    timezone: ZoneInfo
    weekdays: frozenset[int]  # 0 = Monday
    start: time
    end: time


def _parse_hhmm(value: str, default: str) -> time:
    raw = (value or "").strip() or default
    try:
        hh, mm = raw.split(":", 1)
        return time(int(hh), int(mm))
    except (ValueError, TypeError):
        hh, mm = default.split(":", 1)
        return time(int(hh), int(mm))


def _zone(name: str, fallback: str) -> ZoneInfo:
    for candidate in (name, fallback, "UTC"):
        try:
            if candidate:
                return ZoneInfo(candidate.strip())
        except Exception:
            continue
    return ZoneInfo("UTC")


def roster_for(member: dict[str, Any], default_timezone: str) -> Roster:
    """Weekly working window for a teammate; missing fields fall back to Mon-Fri 09:00-18:00."""
    days_raw = str(member.get("work_days") or DEFAULT_WORK_DAYS).lower()
    weekdays = frozenset(
        DAY_KEYS.index(d.strip()[:3]) for d in days_raw.split(",") if d.strip()[:3] in DAY_KEYS
    )
    return Roster(
        timezone=_zone(str(member.get("timezone") or ""), default_timezone),
        weekdays=weekdays or frozenset(range(5)),
        start=_parse_hhmm(str(member.get("work_start") or ""), DEFAULT_WORK_START),
        end=_parse_hhmm(str(member.get("work_end") or ""), DEFAULT_WORK_END),
    )


def within_roster(roster: Roster, start: datetime, end: datetime) -> bool:
    """True when [start, end) sits inside one working day of the roster."""
    local_start = start.astimezone(roster.timezone)
    local_end = end.astimezone(roster.timezone)
    if local_start.weekday() not in roster.weekdays or local_start.date() != local_end.date():
        return False
    return roster.start <= local_start.time() and local_end.time() <= roster.end


TEAM_ROLES = ("sales", "marketing", "ba", "account_manager", "product", "operations")


def members_for_role(
    role: str,
    team_members: list[dict[str, Any]],
    routing_rules: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Roster rows (with an id) that cover a role, routing-rule priority first."""
    by_id = {str(m.get("id")): m for m in team_members if m.get("id")}
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rule in sorted(routing_rules or [], key=lambda r: int(r.get("priority", 1))):
        mid = str(rule.get("team_member_id") or "")
        if rule.get("role") == role and mid in by_id and mid not in seen:
            seen.add(mid)
            ordered.append(by_id[mid])
    for mid, m in by_id.items():
        roles = {t.strip().lower() for t in str(m.get("role") or "").split(",")}
        if mid not in seen and role in roles:
            seen.add(mid)
            ordered.append(m)
    return ordered


# ---------------------------------------------------------------------------
# Google Calendar (read-only, API key)
# ---------------------------------------------------------------------------


def is_real_calendar_id(cal_id: str) -> bool:
    cal = (cal_id or "").strip()
    return bool(cal) and cal != "primary" and not cal.endswith(_FAKE_CAL_SUFFIXES)


def member_calendar_id(member: dict[str, Any]) -> str:
    return str(member.get("calendar_id") or member.get("email") or "").strip()


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _event_window(event: dict[str, Any], tz: ZoneInfo) -> Busy | None:
    if event.get("status") == "cancelled" or event.get("transparency") == "transparent":
        return None
    start, end = event.get("start") or {}, event.get("end") or {}
    if start.get("dateTime") and end.get("dateTime"):
        return _parse_dt(start["dateTime"]), _parse_dt(end["dateTime"])
    if start.get("date") and end.get("date"):  # all-day event (leave, holiday): whole day busy
        s = datetime.combine(date.fromisoformat(start["date"]), time.min, tzinfo=tz)
        e = datetime.combine(date.fromisoformat(end["date"]), time.min, tzinfo=tz)
        return s, e
    return None


def google_busy_sync(
    calendar_ids: list[str],
    start: datetime,
    end: datetime,
    *,
    api_key: str,
    timezone: str = "UTC",
) -> dict[str, list[Busy] | None]:
    """Busy blocks per calendar, read with a Google API key. None = could not be read.

    Tries the free/busy endpoint first (works for calendars shared as "See only free/busy"),
    then falls back to listing events (works for calendars shared with full details).
    """
    ids = [c for c in dict.fromkeys(calendar_ids) if is_real_calendar_id(c)]
    result: dict[str, list[Busy] | None] = {}
    if not ids or not api_key:
        return result
    tz = _zone(timezone, "UTC")
    # The key goes in a header, never the URL: request URLs are written to the logs
    with httpx.Client(timeout=8.0, headers={"X-Goog-Api-Key": api_key}) as client:
        try:
            resp = client.post(
                f"{_GOOGLE_API}/freeBusy",
                json={
                    "timeMin": start.astimezone(UTC).isoformat(),
                    "timeMax": end.astimezone(UTC).isoformat(),
                    "items": [{"id": c} for c in ids],
                },
            )
            if resp.status_code == 200:
                for cal_id, info in dict(resp.json().get("calendars") or {}).items():
                    if info.get("errors"):
                        continue
                    result[cal_id] = [
                        (_parse_dt(b["start"]), _parse_dt(b["end"]))
                        for b in info.get("busy", [])
                        if b.get("start") and b.get("end")
                    ]
            else:
                logger.info("Google freeBusy with API key returned HTTP %s", resp.status_code)
        except httpx.HTTPError as exc:
            logger.warning("Google freeBusy request failed (%s)", type(exc).__name__)

        for cal_id in ids:
            if cal_id in result:
                continue
            try:
                resp = client.get(
                    f"{_GOOGLE_API}/calendars/{quote(cal_id, safe='')}/events",
                    params={
                        "timeMin": start.astimezone(UTC).isoformat(),
                        "timeMax": end.astimezone(UTC).isoformat(),
                        "singleEvents": "true",
                        "orderBy": "startTime",
                        "maxResults": "250",
                        "fields": "items(status,transparency,start,end)",
                    },
                )
                if resp.status_code != 200:
                    # 404/403: the calendar is not public. Never guess: mark it unreadable.
                    logger.info(
                        "Google Calendar %s not readable with API key (HTTP %s); make it public "
                        "(Settings > Access permissions > 'See only free/busy')",
                        cal_id,
                        resp.status_code,
                    )
                    result[cal_id] = None
                    continue
                windows = [
                    w
                    for w in (_event_window(ev, tz) for ev in resp.json().get("items", []))
                    if w is not None
                ]
                result[cal_id] = windows
            except httpx.HTTPError as exc:
                logger.warning("Google events.list failed for a calendar (%s)", type(exc).__name__)
                result[cal_id] = None
    return result


async def google_busy(
    calendar_ids: list[str],
    start: datetime,
    end: datetime,
    *,
    config: AgentConfig,
) -> dict[str, list[Busy] | None]:
    api_key = config.google_calendar_api_key.get_secret_value().strip()
    if config.mock_mode == "on" or not api_key:
        return {}
    return await asyncio.to_thread(
        google_busy_sync,
        calendar_ids,
        start,
        end,
        api_key=api_key,
        timezone=config.app_timezone,
    )


# ---------------------------------------------------------------------------
# Slot search
# ---------------------------------------------------------------------------


def format_slot_label(start: datetime, tz: ZoneInfo) -> str:
    local = start.astimezone(tz)
    hour = local.strftime("%I").lstrip("0") or "12"
    return f"{local.strftime('%a %d %b')}, {hour}:{local.strftime('%M %p')} {local.strftime('%Z')}"


_PART_OF_DAY = {"morning": (6, 12), "afternoon": (12, 17), "evening": (17, 22)}


def compute_open_slots(
    members: list[dict[str, Any]],
    busy_by_member: dict[str, list[Busy]],
    *,
    now: datetime,
    window_start: datetime,
    window_end: datetime,
    duration_minutes: int,
    display_tz: ZoneInfo,
    default_timezone: str,
    time_of_day: str = "any",
    max_slots: int = MAX_OFFERED_SLOTS,
    max_per_day: int = MAX_SLOTS_PER_DAY,
) -> list[dict[str, Any]]:
    """Slots where at least one teammate is on roster and has nothing booked.

    Members are tried in the given order (routing priority), so the first free one is offered.
    """
    earliest = now + timedelta(minutes=MIN_LEAD_MINUTES)
    cursor = max(window_start, earliest).astimezone(UTC).replace(second=0, microsecond=0)
    rem = cursor.minute % SLOT_STEP_MINUTES
    if rem:
        cursor += timedelta(minutes=SLOT_STEP_MINUTES - rem)
    part = _PART_OF_DAY.get(time_of_day.strip().lower())
    rosters = {str(m.get("id")): roster_for(m, default_timezone) for m in members}
    duration = timedelta(minutes=duration_minutes)

    slots: list[dict[str, Any]] = []
    per_day: dict[date, int] = {}
    while cursor + duration <= window_end and len(slots) < max_slots:
        slot_end = cursor + duration
        local = cursor.astimezone(display_tz)
        if part and not (part[0] <= local.hour < part[1]):
            cursor += timedelta(minutes=SLOT_STEP_MINUTES)
            continue
        if per_day.get(local.date(), 0) >= max_per_day:
            cursor += timedelta(minutes=SLOT_STEP_MINUTES)
            continue
        free = [
            m
            for m in members
            if within_roster(rosters[str(m.get("id"))], cursor, slot_end)
            and not any(
                b_start < slot_end and b_end > cursor
                for b_start, b_end in busy_by_member.get(str(m.get("id")), [])
            )
        ]
        if free:
            per_day[local.date()] = per_day.get(local.date(), 0) + 1
            slots.append(
                {
                    "id": f"S{len(slots) + 1}",
                    "start": cursor.isoformat(),
                    "end": slot_end.isoformat(),
                    "label": format_slot_label(cursor, display_tz),
                    "member_ids": [str(m.get("id")) for m in free],
                    "members": [str(m.get("name") or "") for m in free],
                }
            )
            # Spread offers out: skip ahead so two offers on one day are not back to back.
            cursor += timedelta(hours=2)
            continue
        cursor += timedelta(minutes=SLOT_STEP_MINUTES)
    return slots


async def collect_busy(
    members: list[dict[str, Any]],
    store: MeetingStore,
    start: datetime,
    end: datetime,
    *,
    config: AgentConfig,
) -> tuple[dict[str, list[Busy]], dict[str, str]]:
    """Merge Google busy blocks and booked meetings per member id.

    Returns (busy_by_member, calendar_source_by_member) where the source is one of
    google_calendar | calendar_unreadable | roster_only.
    """
    ids = [str(m.get("id")) for m in members if m.get("id")]
    cal_by_member = {str(m.get("id")): member_calendar_id(m) for m in members}
    google_task = google_busy(list(cal_by_member.values()), start, end, config=config)
    store_task = store.list_busy(ids, start, end)
    google_res, store_res = await asyncio.gather(google_task, store_task, return_exceptions=True)
    if isinstance(google_res, BaseException):
        logger.warning("Google busy lookup failed (%s)", type(google_res).__name__)
        google_res = {}
    if isinstance(store_res, BaseException):
        logger.warning("Booked-meeting lookup failed (%s)", type(store_res).__name__)
        store_res = {}

    busy: dict[str, list[Busy]] = {mid: list(store_res.get(mid, [])) for mid in ids}
    sources: dict[str, str] = {}
    for mid in ids:
        cal = cal_by_member.get(mid, "")
        if cal in google_res:
            windows = google_res[cal]
            if windows is None:
                sources[mid] = "calendar_unreadable"
            else:
                busy[mid].extend(windows)
                sources[mid] = "google_calendar"
        else:
            sources[mid] = "roster_only"
    return busy, sources


# ---------------------------------------------------------------------------
# Understanding what the prospect said ("Thursday afternoon", "option 2", "3:30pm tomorrow")
# ---------------------------------------------------------------------------

_WEEKDAY_WORDS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}  # fmt: skip
_MONTHS = {
    m: i + 1
    for i, m in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    )
}
_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6}


def parse_day(text: str, *, today: date) -> date | None:
    """Resolve 'today', 'tomorrow', 'thursday', 'next monday', '18 dec', 'dec 18' or ISO dates."""
    lower = (text or "").strip().lower()
    if not lower:
        return None
    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", lower)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None
    if "day after tomorrow" in lower:
        return today + timedelta(days=2)
    if "tomorrow" in lower:
        return today + timedelta(days=1)
    if "today" in lower or "tonight" in lower:
        return today
    for pattern in (
        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([a-z]{3})[a-z]*\b",
        r"\b([a-z]{3})[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b",
    ):
        m = re.search(pattern, lower)
        if not m:
            continue
        a, b = m.group(1), m.group(2)
        day_s, mon_s = (a, b) if a.isdigit() else (b, a)
        if mon_s in _MONTHS and day_s.isdigit():
            try:
                cand = date(today.year, _MONTHS[mon_s], int(day_s))
            except ValueError:
                continue
            return cand if cand >= today else cand.replace(year=today.year + 1)
    for word in re.findall(r"[a-z]+", lower):
        if word in _WEEKDAY_WORDS:
            delta = (_WEEKDAY_WORDS[word] - today.weekday()) % 7
            if delta == 0 and "next" in lower:
                delta = 7
            return today + timedelta(days=delta)
    return None


def parse_time_of_day(text: str) -> time | None:
    lower = (text or "").lower().replace(".", "")
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lower)
    if m:
        hour, minute = int(m.group(1)) % 12, int(m.group(2) or 0)
        if m.group(3) == "pm":
            hour += 12
        return time(hour, minute) if hour < 24 and minute < 60 else None
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lower)
    if m:
        return time(int(m.group(1)), int(m.group(2)))
    if "noon" in lower:
        return time(12, 0)
    return None


def resolve_requested_slot(
    text: str,
    offered: list[dict[str, Any]],
    *,
    now: datetime,
    tz: ZoneInfo,
) -> tuple[datetime | None, dict[str, Any] | None]:
    """Turn the prospect's choice into a start time, matching an offered slot when possible."""
    raw = (text or "").strip()
    lower = raw.lower()
    if not raw:
        return None, None

    by_id = {str(s.get("id", "")).lower(): s for s in offered}
    if lower in by_id:
        slot = by_id[lower]
        return _parse_dt(slot["start"]), slot
    m = re.search(r"\b(?:option|slot|number|no\.?|#)\s*(\d)\b", lower) or re.fullmatch(
        r"(\d)", lower
    )
    idx: int | None = int(m.group(1)) if m else None
    if idx is None:
        for word, n in _ORDINALS.items():
            if re.search(rf"\b{word}\b", lower):
                idx = n
                break
        if idx is None and re.search(r"\b(last one|the last)\b", lower) and offered:
            idx = len(offered)
    if idx is not None and 1 <= idx <= len(offered):
        slot = offered[idx - 1]
        return _parse_dt(slot["start"]), slot

    try:
        explicit = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        explicit = explicit if explicit.tzinfo else explicit.replace(tzinfo=tz)
        match = next((s for s in offered if _parse_dt(s["start"]) == explicit), None)
        return explicit, match
    except ValueError:
        pass

    for slot in offered:  # the label read back verbatim, e.g. "Tue 16 Dec, 3:00 PM WAT"
        label = str(slot.get("label", "")).lower()
        if label and label.split(" ", 1)[-1][:12] in lower:
            return _parse_dt(slot["start"]), slot

    today = now.astimezone(tz).date()
    day = parse_day(raw, today=today)
    at = parse_time_of_day(raw)
    if day is None and at is not None:
        same_time = [s for s in offered if _parse_dt(s["start"]).astimezone(tz).time() == at]
        if len(same_time) == 1:
            return _parse_dt(same_time[0]["start"]), same_time[0]
        day = today if datetime.combine(today, at, tzinfo=tz) > now else today + timedelta(days=1)
    if day is not None and at is None:
        same_day = [s for s in offered if _parse_dt(s["start"]).astimezone(tz).date() == day]
        if len(same_day) == 1:
            return _parse_dt(same_day[0]["start"]), same_day[0]
        return None, None
    if day is None or at is None:
        return None, None
    start = datetime.combine(day, at, tzinfo=tz)
    match = next((s for s in offered if _parse_dt(s["start"]) == start), None)
    return start, match
