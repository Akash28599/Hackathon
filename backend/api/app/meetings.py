"""Booked meetings in Postgres + calendar invites by email (.ics).

Google Calendar is only read (API key), so the booking itself lives in `meeting_bookings` and
both the prospect and the teammate get a standard calendar invite they can add with one click.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import smtplib
import ssl
from datetime import UTC, datetime
from email.message import EmailMessage
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import bindparam, text
from sqlmodel import col, select

from agent.tools.scheduling import Busy, SlotTakenError, format_slot_label
from app.config import Settings
from app.db import DatabaseManager
from app.models import ScheduledMeeting, TeamMember
from app.report_email import _smtp_error_hint, _smtp_login

logger = logging.getLogger(__name__)

# Booking tables that already exist in the shared database but are not owned by this app.
# They are only ever read, so their meetings count as busy time: (member, start, end) columns.
_EXTERNAL_BOOKINGS: dict[str, tuple[str, str, str]] = {
    "scheduled_meetings": ("expert_member_id", "slot_start", "slot_end"),
    "followup_meetings": ("team_member_id", "start_at", "end_at"),
}
# Statuses that do not hold a teammate's time
_NOT_BOOKED = ("draft", "cancelled", "canceled", "declined", "expired")


def _parse_dt(value: Any) -> datetime:
    dt = (
        value
        if isinstance(value, datetime)
        else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    )
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def meeting_to_dict(m: ScheduledMeeting) -> dict[str, Any]:
    return {
        "id": m.id,
        "call_id": m.call_id,
        "team_member_id": m.team_member_id,
        "member_name": m.member_name,
        "member_email": m.member_email,
        "role": m.role,
        "prospect_name": m.prospect_name,
        "prospect_email": m.prospect_email,
        "prospect_company": m.prospect_company,
        "topic": m.topic,
        "timezone": m.timezone,
        "start_at": m.start_at.isoformat(),
        "end_at": m.end_at.isoformat(),
        "status": m.status,
        "invite_status": m.invite_status,
        "invite_delivered": m.invite_status == "sent",
        "created_by": m.created_by,
        "created_at": m.created_at.isoformat(),
    }


def _ics_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def build_ics(meeting: ScheduledMeeting, organizer_email: str, method: str = "REQUEST") -> str:
    fmt = "%Y%m%dT%H%M%SZ"
    attendees = [
        (meeting.prospect_name or "Guest", meeting.prospect_email),
        (meeting.member_name or "Team", meeting.member_email),
    ]
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//MetaMate//Scheduling//EN",
        f"METHOD:{method}",
        "BEGIN:VEVENT",
        f"UID:{meeting.id}@metamate",
        f"DTSTAMP:{datetime.now(UTC).strftime(fmt)}",
        f"DTSTART:{meeting.start_at.astimezone(UTC).strftime(fmt)}",
        f"DTEND:{meeting.end_at.astimezone(UTC).strftime(fmt)}",
        f"SUMMARY:{_ics_escape(meeting.topic or 'Follow-up call')}",
        "DESCRIPTION:"
        + _ics_escape(
            f"Booked by MetaMate during your product demo.\nWith: {meeting.member_name} ({meeting.role})"
        ),
        f"ORGANIZER;CN=MetaMate:mailto:{organizer_email}",
        *(
            f"ATTENDEE;CN={_ics_escape(name)};ROLE=REQ-PARTICIPANT;RSVP=TRUE:mailto:{email}"
            for name, email in attendees
            if email and "@" in email
        ),
        f"STATUS:{'CANCELLED' if method == 'CANCEL' else 'CONFIRMED'}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def _deliverable(email: str) -> bool:
    e = (email or "").strip().lower()
    return "@" in e and not e.endswith((".test", ".example"))


def _send_smtp_invite(
    settings: Settings, to: list[str], subject: str, text: str, html: str, ics: str, method: str
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.email_from.strip() or settings.smtp_user.strip()
    msg["To"] = ", ".join(to)
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    msg.add_attachment(
        ics.encode("utf-8"),
        maintype="text",
        subtype="calendar",
        filename="invite.ics",
        params={"method": method},
    )
    ctx = ssl.create_default_context()
    password = settings.smtp_password.get_secret_value().replace(" ", "")
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=ctx, timeout=15) as s:
            _smtp_login(s, settings.smtp_user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            s.starttls(context=ctx)
            _smtp_login(s, settings.smtp_user, password)
            s.send_message(msg)


async def send_meeting_invite(
    settings: Settings, meeting: ScheduledMeeting, *, cancel: bool = False
) -> str:
    """Email the .ics invite to prospect + teammate. Returns sent | mock | failed. Never raises."""
    to = [e for e in (meeting.prospect_email, meeting.member_email) if _deliverable(e)]
    if not to or settings.mock_mode == "on":
        logger.info("[Mock invite] %s meeting %s", "cancel" if cancel else "new", meeting.id)
        return "mock"
    try:
        tz = ZoneInfo(meeting.timezone or settings.prospect_timezone)
    except Exception:
        tz = ZoneInfo("UTC")
    when = format_slot_label(meeting.start_at, tz)
    method = "CANCEL" if cancel else "REQUEST"
    subject = (
        f"Cancelled: {meeting.topic} ({when})"
        if cancel
        else f"Invitation: {meeting.topic} ({when})"
    )
    text = (
        f"{'Cancelled' if cancel else 'Booked'}: {meeting.topic}\n"
        f"When: {when}\nWith: {meeting.member_name} ({meeting.role})\n"
        f"Guest: {meeting.prospect_name} {meeting.prospect_email}\n"
    )
    html = (
        f"<p><strong>{'Cancelled' if cancel else 'Booked'}:</strong> {meeting.topic}</p>"
        f"<p><strong>When:</strong> {when}<br><strong>With:</strong> {meeting.member_name} "
        f"({meeting.role})<br><strong>Guest:</strong> {meeting.prospect_name} "
        f"{meeting.prospect_email}</p><p>The attached invite adds it to your calendar.</p>"
    )
    organizer = (
        settings.email_from.strip() or settings.smtp_user.strip() or "no-reply@metamate.local"
    )
    ics = build_ics(meeting, organizer, method)
    resend_key = settings.resend_api_key.get_secret_value().strip()
    try:
        if resend_key and settings.email_from.strip():
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {resend_key}"},
                    json={
                        "from": settings.email_from.strip(),
                        "to": to,
                        "subject": subject,
                        "html": html,
                        "text": text,
                        "attachments": [
                            {
                                "filename": "invite.ics",
                                "content": base64.b64encode(ics.encode("utf-8")).decode("ascii"),
                            }
                        ],
                    },
                )
                resp.raise_for_status()
            return "sent"
        if settings.smtp_host.strip():
            await asyncio.to_thread(
                _send_smtp_invite, settings, to, subject, text, html, ics, method
            )
            return "sent"
    except Exception as exc:
        logger.warning("Meeting invite email failed: %s", _smtp_error_hint(settings, exc))
        return "failed"
    logger.info("[Mock invite] no RESEND_* or SMTP_* configured for meeting %s", meeting.id)
    return "mock"


class DbMeetingStore:
    """MeetingStore backed by the meeting_bookings table (used by in-API call sessions)."""

    def __init__(self, db: DatabaseManager, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self._book_lock = asyncio.Lock()  # one booking at a time: no double-booked teammate

    async def list_busy(
        self, member_ids: list[str], start: datetime, end: datetime
    ) -> dict[str, list[Busy]]:
        out: dict[str, list[Busy]] = {}
        for b in await self.list_bookings(member_ids, start, end):
            out.setdefault(b["member_id"], []).append((b["start"], b["end"]))
        return out

    async def list_bookings(
        self, member_ids: list[str], start: datetime, end: datetime
    ) -> list[dict[str, Any]]:
        """Every booking that holds a teammate's time in the window, with who it is for."""
        if not member_ids:
            return []
        async with self.db.session() as sess:
            rows = (
                (
                    await sess.execute(
                        select(ScheduledMeeting).where(
                            col(ScheduledMeeting.team_member_id).in_(member_ids),
                            col(ScheduledMeeting.status) == "scheduled",
                            col(ScheduledMeeting.start_at) < end,
                            col(ScheduledMeeting.end_at) > start,
                        )
                    )
                )
                .scalars()
                .all()
            )
        found: list[dict[str, Any]] = [
            {
                "member_id": str(r.team_member_id),
                "start": _parse_dt(r.start_at),
                "end": _parse_dt(r.end_at),
                "prospect_name": r.prospect_name,
                "prospect_company": r.prospect_company,
                "status": r.status,
            }
            for r in rows
        ]
        return found + await self._external_bookings(member_ids, start, end)

    async def _external_bookings(
        self, member_ids: list[str], start: datetime, end: datetime
    ) -> list[dict[str, Any]]:
        """Read (never write) earlier bookings from the other scheduling tables, if present."""
        found: list[dict[str, Any]] = []
        for table, (member_col, start_col, end_col) in _EXTERNAL_BOOKINGS.items():
            # Table and column names come from the constant above, never from input
            query = text(
                f"SELECT {member_col}, {start_col}, {end_col}, prospect_name, "
                f"prospect_company, status FROM {table} "
                f"WHERE {member_col} IN :ids AND {start_col} < :end AND {end_col} > :start "
                "AND lower(coalesce(status, '')) NOT IN :skip"
            ).bindparams(bindparam("ids", expanding=True), bindparam("skip", expanding=True))
            try:
                # One session per table: a missing table must not abort the next query
                async with self.db.session() as sess:
                    result = await sess.execute(
                        query,
                        {"ids": member_ids, "start": start, "end": end, "skip": list(_NOT_BOOKED)},
                    )
                    found.extend(
                        {
                            "member_id": str(r[0]),
                            "start": _parse_dt(r[1]),
                            "end": _parse_dt(r[2]),
                            "prospect_name": r[3] or "",
                            "prospect_company": r[4] or "",
                            "status": r[5] or "",
                        }
                        for r in result.all()
                    )
            except Exception as exc:
                logger.warning("Could not read bookings from %s (%s)", table, type(exc).__name__)
        return found

    async def create_meeting(self, meeting: dict[str, Any]) -> dict[str, Any]:
        start, end = _parse_dt(meeting["start_at"]), _parse_dt(meeting["end_at"])
        member_id = str(meeting.get("team_member_id") or "")
        async with self._book_lock:
            # Checks our bookings and the other scheduling tables in one place
            if (await self.list_busy([member_id], start, end)).get(member_id):
                raise SlotTakenError(member_id)
            async with self.db.session() as sess:
                member = await sess.get(TeamMember, member_id) if member_id else None
                if member is None:
                    raise ValueError("Unknown team member")
                row = ScheduledMeeting(
                    call_id=meeting.get("call_id") or None,
                    team_member_id=member_id,
                    member_name=member.name,
                    member_email=member.email,
                    role=str(meeting.get("role") or "sales"),
                    prospect_name=str(meeting.get("prospect_name") or ""),
                    prospect_email=str(meeting.get("prospect_email") or ""),
                    prospect_company=str(meeting.get("prospect_company") or ""),
                    topic=str(meeting.get("topic") or "Follow-up call"),
                    timezone=str(meeting.get("timezone") or self.settings.prospect_timezone),
                    start_at=start,
                    end_at=end,
                    created_by=str(meeting.get("created_by") or "metamate"),
                )
                sess.add(row)
                await sess.commit()
                await sess.refresh(row)
        row.invite_status = await send_meeting_invite(self.settings, row)
        async with self.db.session() as sess:
            saved = await sess.get(ScheduledMeeting, row.id)
            if saved is not None:
                saved.invite_status = row.invite_status
                await sess.commit()
        return meeting_to_dict(row)

    async def cancel_meeting(self, meeting_id: str) -> dict[str, Any] | None:
        async with self.db.session() as sess:
            row = await sess.get(ScheduledMeeting, meeting_id)
            if row is None:
                return None
            if row.status != "cancelled":
                row.status = "cancelled"
                row.cancelled_at = datetime.now(UTC)
                await sess.commit()
                await sess.refresh(row)
                await send_meeting_invite(self.settings, row, cancel=True)
            return meeting_to_dict(row)
