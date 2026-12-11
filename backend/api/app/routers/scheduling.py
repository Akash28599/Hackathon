"""Scheduling endpoints: roster availability, booked meetings, and busy times for the worker."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlmodel import col, desc, select

from agent.tools.scheduling import (
    SEARCH_DAYS,
    TEAM_ROLES,
    SlotTakenError,
    collect_busy,
    compute_open_slots,
    google_busy,
    member_calendar_id,
    members_for_role,
    parse_day,
    roster_for,
    within_roster,
)
from app.auth import require_admin
from app.meetings import DbMeetingStore, meeting_to_dict
from app.models import ScheduledMeeting
from app.runtime import CallRuntimeManager

router = APIRouter(tags=["scheduling"], dependencies=[Depends(require_admin)])


class CreateMeetingRequest(BaseModel):
    start_at: datetime
    end_at: datetime | None = None
    duration_minutes: int = Field(default=30, ge=15, le=240)
    team_member_id: str | None = None  # empty = first free teammate for `role`
    role: str = "sales"
    prospect_name: str = ""
    prospect_email: str = ""
    prospect_company: str = ""
    topic: str = ""
    call_id: str | None = None
    timezone: str = ""
    created_by: str = "admin"


def _rt(request: Request) -> CallRuntimeManager:
    return request.app.state.runtime  # type: ignore[no-any-return]


def _store(rt: CallRuntimeManager) -> DbMeetingStore:
    return rt.meeting_store


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


@router.get("/api/scheduling/availability")
async def availability(
    request: Request,
    role: str = "sales",
    day: str = "",
    time_of_day: str = "any",
    duration_minutes: int = Query(default=30, ge=15, le=240),
) -> dict[str, Any]:
    """Open slots for a role over the next week (or one day), from roster + calendars + bookings."""
    rt = _rt(request)
    if role not in TEAM_ROLES:
        raise HTTPException(status_code=422, detail=f"role must be one of {', '.join(TEAM_ROLES)}")
    _, _, members, rules = await rt.load_setup_context()
    candidates = members_for_role(role, members, rules)
    try:
        tz = ZoneInfo(rt.agent_config.prospect_timezone)
    except Exception:
        tz = ZoneInfo("UTC")
    now = datetime.now(UTC)
    wanted = parse_day(day, today=now.astimezone(tz).date()) if day else None
    start = datetime.combine(wanted, time.min, tzinfo=tz) if wanted else now
    end = start + timedelta(days=1 if wanted else SEARCH_DAYS)
    busy, sources = await collect_busy(candidates, _store(rt), start, end, config=rt.agent_config)
    slots = compute_open_slots(
        candidates,
        busy,
        now=now,
        window_start=start,
        window_end=end,
        duration_minutes=duration_minutes,
        display_tz=tz,
        default_timezone=rt.agent_config.app_timezone,
        time_of_day=time_of_day,
        max_slots=12,
        max_per_day=6 if wanted else 3,
    )
    return {
        "role": role,
        "timezone": rt.agent_config.prospect_timezone,
        "slots": slots,
        "members": [
            {
                "id": m.get("id"),
                "name": m.get("name"),
                "calendar_source": sources.get(str(m.get("id"))),
            }
            for m in candidates
        ],
    }


@router.get("/api/scheduling/calendar")
async def team_calendar(request: Request, day: str = "") -> dict[str, Any]:
    """One day, every teammate, in 30-minute cells: free, booked, busy, off or past."""
    rt = _rt(request)
    cfg = rt.agent_config
    try:
        team_tz = ZoneInfo(cfg.app_timezone)
    except Exception:
        team_tz = ZoneInfo("UTC")
    now = datetime.now(UTC)
    try:
        date_ = date.fromisoformat(day) if day else now.astimezone(team_tz).date()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="day must be YYYY-MM-DD") from exc

    _, _, members, _ = await rt.load_setup_context()
    rosters = {str(m["id"]): roster_for(m, cfg.app_timezone) for m in members}
    # Roster window of each person who works that day
    windows = {
        mid: (
            datetime.combine(date_, r.start, tzinfo=r.timezone),
            datetime.combine(date_, r.end, tzinfo=r.timezone),
        )
        for mid, r in rosters.items()
        if date_.weekday() in r.weekdays
    }
    result: dict[str, Any] = {
        "day": date_.isoformat(),
        "timezone": cfg.app_timezone,
        "times": [],
        "members": [],
    }
    if not windows:
        return result

    first = min(w[0] for w in windows.values()).astimezone(UTC)
    last = max(w[1] for w in windows.values()).astimezone(UTC)
    step = timedelta(minutes=30)
    times = [first + step * i for i in range(int((last - first) / step))]

    bookings = await _store(rt).list_bookings(list(rosters), first, last)
    calendars = {str(m["id"]): member_calendar_id(m) for m in members}
    google = await google_busy(list(calendars.values()), first, last, config=cfg)

    rows = []
    for m in members:
        mid = str(m["id"])
        window = windows.get(mid)
        external = google.get(calendars[mid])
        cells: list[dict[str, Any]] = []
        for start in times:
            end = start + step
            booking = next(
                (
                    b
                    for b in bookings
                    if b["member_id"] == mid and b["start"] < end and b["end"] > start
                ),
                None,
            )
            if booking:
                who = " - ".join(
                    p for p in (booking["prospect_name"], booking["prospect_company"]) if p
                )
                cells.append({"state": "booked", "label": who or "Booked"})
            elif any(s < end and e > start for s, e in external or []):
                cells.append({"state": "busy", "label": "Busy on Google Calendar"})
            elif window is None or start < window[0] or end > window[1]:
                cells.append({"state": "off", "label": "Outside working hours"})
            elif start < now:
                cells.append({"state": "past", "label": "Past"})
            else:
                cells.append({"state": "free", "label": "Free"})
        rows.append(
            {
                "id": mid,
                "name": m.get("name"),
                "role": m.get("role"),
                "google_calendar": external is not None,
                "cells": cells,
            }
        )
    result["times"] = [t.isoformat() for t in times]
    result["members"] = rows
    return result


@router.get("/api/scheduling/busy")
async def busy_times(
    request: Request,
    member_ids: str,
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Booked meetings per teammate (used by the LiveKit worker's meeting store)."""
    ids = [m.strip() for m in member_ids.split(",") if m.strip()]
    busy = await _store(_rt(request)).list_busy(ids, _aware(start), _aware(end))
    return {
        "busy": {
            mid: [{"start": s.isoformat(), "end": e.isoformat()} for s, e in blocks]
            for mid, blocks in busy.items()
        }
    }


@router.get("/api/scheduling/meetings")
async def list_meetings(
    request: Request,
    scope: str = "upcoming",
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rt = _rt(request)
    now = datetime.now(UTC)
    stmt = select(ScheduledMeeting)
    if scope == "upcoming":
        stmt = stmt.where(
            col(ScheduledMeeting.status) == "scheduled", col(ScheduledMeeting.end_at) >= now
        ).order_by(col(ScheduledMeeting.start_at))
    elif scope == "past":
        stmt = stmt.where(col(ScheduledMeeting.end_at) < now).order_by(
            desc(col(ScheduledMeeting.start_at))
        )
    else:
        stmt = stmt.order_by(desc(col(ScheduledMeeting.start_at)))
    async with rt.db.session() as sess:
        rows = (await sess.execute(stmt.limit(limit))).scalars().all()
    return {"meetings": [meeting_to_dict(m) for m in rows]}


@router.post("/api/scheduling/meetings")
async def create_meeting(body: CreateMeetingRequest, request: Request) -> dict[str, Any]:
    """Book a meeting after checking the teammate's roster, calendar and existing bookings."""
    rt = _rt(request)
    start = _aware(body.start_at)
    end = _aware(body.end_at) if body.end_at else start + timedelta(minutes=body.duration_minutes)
    if end <= start:
        raise HTTPException(status_code=422, detail="end_at must be after start_at")
    if start < datetime.now(UTC):
        raise HTTPException(status_code=422, detail="Cannot book a meeting in the past")
    _, _, members, rules = await rt.load_setup_context()
    if body.team_member_id:
        candidates = [m for m in members if str(m.get("id")) == body.team_member_id]
        if not candidates:
            raise HTTPException(status_code=404, detail="Team member not found")
    else:
        candidates = members_for_role(body.role, members, rules)

    busy, _ = await collect_busy(candidates, _store(rt), start, end, config=rt.agent_config)
    reasons: list[str] = []
    for member in candidates:
        mid = str(member["id"])
        if not within_roster(roster_for(member, rt.agent_config.app_timezone), start, end):
            reasons.append(f"{member.get('name')} is off roster then")
            continue
        if any(b_s < end and b_e > start for b_s, b_e in busy.get(mid, [])):
            reasons.append(f"{member.get('name')} is busy then")
            continue
        try:
            meeting = await _store(rt).create_meeting(
                {
                    **body.model_dump(exclude={"start_at", "end_at", "duration_minutes"}),
                    "team_member_id": mid,
                    "role": body.role,
                    "start_at": start.isoformat(),
                    "end_at": end.isoformat(),
                }
            )
        except SlotTakenError:
            reasons.append(f"{member.get('name')} was just booked")
            continue
        await rt.broadcast_team({"type": "meeting.scheduled", "data": meeting})
        return {"ok": True, "meeting": meeting}
    raise HTTPException(
        status_code=409, detail="; ".join(reasons) or "No teammate covers that role"
    )


@router.post("/api/scheduling/meetings/{meeting_id}/cancel")
async def cancel_meeting(meeting_id: str, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    meeting = await _store(rt).cancel_meeting(meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    await rt.broadcast_team({"type": "meeting.cancelled", "data": meeting})
    return {"ok": True, "meeting": meeting}
