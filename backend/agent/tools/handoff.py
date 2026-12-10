"""Human handoff routing, Google Calendar free/busy + booking, Slack Block Kit, and LiveKit tokens."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from ..config import AgentConfig, get_agent_config

logger = logging.getLogger(__name__)

VALID_HUMAN_ROLES = {"sales", "ba", "account_manager", "product", "operations"}


def make_team_invite_code(call_id: str, config: AgentConfig | None = None) -> str:
    """Derive an unguessable HMAC invite code for teammate join URLs."""
    cfg = config or get_agent_config()
    secret = (
        cfg.livekit_api_secret.get_secret_value().strip()
        or cfg.demo_reset_token.get_secret_value().strip()
        or "metamate-team-invite-dev"
    )
    digest = hmac.new(secret.encode("utf-8"), call_id.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:16]


def verify_team_invite_code(call_id: str, code: str, config: AgentConfig | None = None) -> bool:
    expected = make_team_invite_code(call_id, config)
    return bool(code) and hmac.compare_digest(code.strip(), expected)


def select_team_member(
    role: str,
    team_members: list[dict[str, Any]],
    routing_rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Route role -> team member using routing rules then role roster."""
    norm_role = role if role in VALID_HUMAN_ROLES else "sales"
    by_id = {str(m.get("id")): m for m in team_members}

    if routing_rules:
        sorted_rules = sorted(routing_rules, key=lambda r: int(r.get("priority", 1)))
        for rule in sorted_rules:
            if rule.get("role") == norm_role and rule.get("team_member_id") in by_id:
                return by_id[str(rule["team_member_id"])]

    for member in team_members:
        if member.get("role") == norm_role:
            return member

    if team_members:
        return team_members[0]
    return {
        "id": None,
        "name": "Amaka Okafor",
        "role": norm_role,
        "email": "amaka@orbitcrm.test",
        "calendar_id": "amaka@orbitcrm.test",
        "slack_handle": "@amaka.okafor",
        "is_available": True,
    }


def _calendar_service(config: AgentConfig) -> Any | None:
    sa_path = Path(config.google_service_account_file)
    if config.mock_mode == "on" or not sa_path.exists():
        return None
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(  # type: ignore[no-untyped-call]
            str(sa_path), scopes=["https://www.googleapis.com/auth/calendar"]
        )
        return build("calendar", "v3", credentials=creds, cache_discovery=False)
    except Exception as exc:
        logger.warning(
            "Google Calendar client init failed (%s) – using mock calendar", type(exc).__name__
        )
        return None


def _parse_iso_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _find_next_open_slot(
    busy_windows: list[dict[str, Any]],
    start_after: datetime,
    duration_minutes: int = 30,
) -> datetime | None:
    parsed_busy: list[tuple[datetime, datetime]] = []
    for item in busy_windows:
        try:
            parsed_busy.append((_parse_iso_dt(str(item["start"])), _parse_iso_dt(str(item["end"]))))
        except Exception:
            continue

    # Advance to next quarter/half hour boundary
    candidate = start_after.replace(second=0, microsecond=0)
    rem = candidate.minute % 30
    if rem:
        candidate += timedelta(minutes=30 - rem)
    horizon = start_after + timedelta(hours=24)
    while candidate < horizon:
        cand_end = candidate + timedelta(minutes=duration_minutes)
        if not any(b_start < cand_end and b_end > candidate for b_start, b_end in parsed_busy):
            return candidate
        candidate += timedelta(minutes=30)
    return None


def check_free_busy_and_maybe_book(
    *,
    member: dict[str, Any],
    prospect_email: str,
    reason: str,
    config: AgentConfig | None = None,
) -> dict[str, Any]:
    """Check free/busy for now -> +15 min. If busy, verify & book next genuinely open 30-min slot."""
    cfg = config or get_agent_config()
    now = datetime.now(UTC)
    window_end = now + timedelta(minutes=15)
    cal_id = str(
        member.get("calendar_id") or cfg.google_calendar_ids.split(",")[0].strip() or "primary"
    )
    svc = _calendar_service(cfg)

    if svc is None:
        is_free = bool(member.get("is_available", True))
        if is_free:
            return {
                "mode": "mock",
                "is_free_now": True,
                "calendar_id": cal_id,
                "booked_slot": None,
            }
        lagos = ZoneInfo(cfg.prospect_timezone)
        next_slot = (
            (now + timedelta(minutes=45))
            .astimezone(lagos)
            .replace(minute=30, second=0, microsecond=0)
        )
        return {
            "mode": "mock",
            "is_free_now": False,
            "calendar_id": cal_id,
            "booked_slot": next_slot.strftime("%Y-%m-%d %H:%M %Z"),
            "invite_sent_to": prospect_email or "prospect",
        }

    try:
        horizon_end = now + timedelta(hours=24)
        fb = (
            svc.freebusy()
            .query(
                body={
                    "timeMin": now.isoformat(),
                    "timeMax": horizon_end.isoformat(),
                    "items": [{"id": cal_id}],
                }
            )
            .execute()
        )
        busy = list(fb.get("calendars", {}).get(cal_id, {}).get("busy", []))
        now_busy = any(
            _parse_iso_dt(str(b["start"])) < window_end and _parse_iso_dt(str(b["end"])) > now
            for b in busy
            if b.get("start") and b.get("end")
        )
        if not now_busy:
            return {
                "mode": "google_calendar",
                "is_free_now": True,
                "calendar_id": cal_id,
                "booked_slot": None,
            }

        slot_start = _find_next_open_slot(busy, now + timedelta(minutes=15)) or (
            now + timedelta(hours=1)
        )
        slot_end = slot_start + timedelta(minutes=30)
        desc = f"Handoff reason: {reason}"
        if prospect_email:
            desc += f"\nProspect contact: {prospect_email}"
        event_body: dict[str, Any] = {
            "summary": f"MetaMate Live Demo Follow-up ({member.get('name')})",
            "description": desc,
            "start": {"dateTime": slot_start.isoformat(), "timeZone": cfg.prospect_timezone},
            "end": {"dateTime": slot_end.isoformat(), "timeZone": cfg.prospect_timezone},
        }
        if prospect_email:
            event_body["attendees"] = [{"email": prospect_email}]
        try:
            created = svc.events().insert(calendarId=cal_id, body=event_body).execute()
        except Exception:
            # Service accounts without domain-wide delegation cannot invite external attendees.
            event_body.pop("attendees", None)
            created = svc.events().insert(calendarId=cal_id, body=event_body).execute()
        lagos = ZoneInfo(cfg.prospect_timezone)
        return {
            "mode": "google_calendar",
            "is_free_now": False,
            "calendar_id": cal_id,
            "booked_slot": slot_start.astimezone(lagos).strftime("%Y-%m-%d %H:%M %Z"),
            "event_link": created.get("htmlLink"),
        }
    except Exception as exc:
        logger.warning(
            "Google Calendar check failed (%s); cannot confirm instant availability",
            type(exc).__name__,
        )
        return {
            "mode": "calendar-error",
            "is_free_now": False,
            "calendar_id": cal_id,
            "booked_slot": None,
            "error": type(exc).__name__,
        }


async def check_free_busy_and_maybe_book_async(
    *,
    member: dict[str, Any],
    prospect_email: str,
    reason: str,
    config: AgentConfig | None = None,
) -> dict[str, Any]:
    """Run Google Calendar check off the event loop so WebSocket frames and audio never stall."""
    return await asyncio.to_thread(
        check_free_busy_and_maybe_book,
        member=member,
        prospect_email=prospect_email,
        reason=reason,
        config=config,
    )


def build_slack_card(
    *,
    call_id: str,
    member: dict[str, Any],
    prospect: dict[str, Any],
    features_shown: list[str],
    reason: str,
    intent_score: int,
    join_url: str,
) -> dict[str, Any]:
    """Build a Slack Block Kit card payload with Join Call button."""
    prospect_label = prospect.get("name") or "Prospect"
    company = prospect.get("company") or "Unknown Company"
    team_size = prospect.get("team_size") or "Unknown"
    features_text = ", ".join(features_shown) if features_shown else "Discovery in progress"

    return {
        "text": f"MetaMate Handoff: {member.get('name')} needed in live demo for {company}",
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"Live Demo Handoff -> {member.get('name')} ({member.get('role')})",
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Prospect:*\n{prospect_label} ({company})"},
                    {"type": "mrkdwn", "text": f"*Team Size:*\n{team_size}"},
                    {"type": "mrkdwn", "text": f"*Intent Score:*\n{intent_score}/100"},
                    {"type": "mrkdwn", "text": f"*Features Seen:*\n{features_text}"},
                ],
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Question / Reason:*\n{reason}"},
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "style": "primary",
                        "text": {"type": "plain_text", "text": "Join Live Call"},
                        "url": join_url,
                        "action_id": f"join_call_{call_id}",
                    }
                ],
            },
        ],
    }


async def send_slack_notification(
    card_payload: dict[str, Any],
    *,
    config: AgentConfig | None = None,
) -> dict[str, Any]:
    """Send Block Kit card to SLACK_WEBHOOK_URL or log mock Slack dispatch."""
    cfg = config or get_agent_config()
    webhook = cfg.slack_webhook_url.get_secret_value().strip()
    if cfg.mock_mode == "on" or not webhook:
        logger.info("[Mock Slack] %s", card_payload.get("text"))
        return {"delivered": False, "mode": "mock", "payload": card_payload}

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(webhook, json=card_payload)
            resp.raise_for_status()
        return {"delivered": True, "mode": "slack", "payload": card_payload}
    except Exception as exc:
        logger.warning("Slack webhook failed (%s) – recorded in team console", type(exc).__name__)
        return {"delivered": False, "mode": "mock-fallback", "payload": card_payload}


def generate_livekit_token(
    *,
    room_name: str,
    identity: str,
    name: str,
    role: str,
    config: AgentConfig | None = None,
) -> str:
    """Create a signed LiveKit JWT with role attribute, or mock token when LiveKit is unconfigured."""
    cfg = config or get_agent_config()
    if not cfg.has_livekit():
        return f"mock-lk-token:{room_name}:{identity}:{role}"

    from livekit import api

    grants = api.VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=True,
    )
    token = (
        api.AccessToken(
            cfg.livekit_api_key.get_secret_value(),
            cfg.livekit_api_secret.get_secret_value(),
        )
        .with_identity(identity)
        .with_name(name)
        .with_grants(grants)
        .with_attributes({"role": role})
    )
    return str(token.to_jwt())
