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

import httpx as httpx

from ..config import AgentConfig, get_agent_config

logger = logging.getLogger(__name__)

VALID_HUMAN_ROLES = {"sales", "marketing", "ba", "account_manager", "product", "operations"}


def _member_matches_role(member_role: str, target_role: str) -> bool:
    tokens = {tok.strip().lower() for tok in str(member_role or "").split(",") if tok.strip()}
    return target_role.strip().lower() in tokens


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


def select_candidates_for_role(
    role: str,
    team_members: list[dict[str, Any]],
    routing_rules: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return ordered candidates matching a role (routing rules first, then roster)."""
    norm_role = role if role in VALID_HUMAN_ROLES else "sales"
    by_id = {str(m.get("id")): m for m in team_members}
    ordered: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def _add(m: dict[str, Any]) -> None:
        key = str(m.get("id") or m.get("name") or "")
        if key and key not in seen_ids:
            seen_ids.add(key)
            ordered.append(m)

    if routing_rules:
        sorted_rules = sorted(routing_rules, key=lambda r: int(r.get("priority", 1)))
        for rule in sorted_rules:
            if rule.get("role") == norm_role and rule.get("team_member_id") in by_id:
                _add(by_id[str(rule["team_member_id"])])

    for member in team_members:
        if _member_matches_role(str(member.get("role", "")), norm_role):
            _add(member)

    if not ordered:
        for member in team_members:
            _add(member)

    if not ordered:
        ordered.append(
            {
                "id": None,
                "name": "Amaka Okafor",
                "role": norm_role,
                "email": "amaka@orbitcrm.test",
                "calendar_id": "amaka@orbitcrm.test",
                "slack_handle": "@amaka.okafor",
                "is_available": True,
            }
        )
    return ordered


def select_team_member(
    role: str,
    team_members: list[dict[str, Any]],
    routing_rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Route role -> first matching team member using routing rules then role roster."""
    return select_candidates_for_role(role, team_members, routing_rules)[0]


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
        # No calendar API: nothing is booked and no invite is sent. Offer a PROPOSED time
        # that a teammate must confirm, never a "booked" slot (honest-selling rule).
        return {
            "mode": "mock",
            "is_free_now": False,
            "calendar_id": cal_id,
            "booked_slot": None,
            "calendar_booked": False,
            "proposed_slot": next_slot.strftime("%Y-%m-%d %H:%M %Z"),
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
            "calendar_booked": True,  # a real Google Calendar event was created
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


def _member_calendar_id(member: dict[str, Any], cfg: AgentConfig) -> str:
    cal = str(member.get("calendar_id") or "").strip()
    if cal:
        return cal
    email = str(member.get("email") or "").strip()
    if email:
        return email
    env_ids = [c.strip() for c in cfg.google_calendar_ids.split(",") if c.strip()]
    return env_ids[0] if env_ids else "primary"


def check_team_calendars_and_route(
    *,
    role: str,
    team_members: list[dict[str, Any]],
    routing_rules: list[dict[str, Any]] | None,
    prospect_email: str,
    reason: str,
    config: AgentConfig | None = None,
) -> dict[str, Any]:
    """Check ALL matching team members' calendars (Google batch freebusy or roster) & route to first free."""
    cfg = config or get_agent_config()
    candidates = select_candidates_for_role(role, team_members, routing_rules)
    now = datetime.now(UTC)
    window_end = now + timedelta(minutes=15)
    horizon_end = now + timedelta(hours=24)
    lagos = ZoneInfo(cfg.prospect_timezone)
    svc = _calendar_service(cfg)

    checked: list[dict[str, Any]] = []
    if svc is not None:
        cal_pairs = [(m, _member_calendar_id(m, cfg)) for m in candidates]
        live_cals = [
            cal_id
            for _, cal_id in cal_pairs
            if cal_id and not cal_id.endswith(".test") and not cal_id.endswith(".example")
        ]
        if live_cals:
            try:
                fb = (
                    svc.freebusy()
                    .query(
                        body={
                            "timeMin": now.isoformat(),
                            "timeMax": horizon_end.isoformat(),
                            "items": [{"id": cid} for cid in dict.fromkeys(live_cals)],
                        }
                    )
                    .execute()
                )
                cal_map = fb.get("calendars", {})
                earliest_option: tuple[datetime, dict[str, Any], str] | None = None
                for member, cal_id in cal_pairs:
                    if cal_id.endswith((".test", ".example")):
                        avail = bool(member.get("is_available", True))
                        checked.append(
                            {
                                "name": member.get("name"),
                                "role": member.get("role"),
                                "calendar_id": cal_id,
                                "available_now": avail,
                                "source": "team_roster",
                            }
                        )
                        if avail and not any(c["source"] == "google_calendar" for c in checked):
                            return {
                                "member": member,
                                "mode": "team_roster",
                                "calendar_mode": "team_roster",
                                "is_free_now": True,
                                "calendar_id": cal_id,
                                "booked_slot": None,
                                "checked_candidates": checked,
                            }
                        continue

                    cal_info = cal_map.get(cal_id, {})
                    if cal_info.get("errors"):
                        checked.append(
                            {
                                "name": member.get("name"),
                                "role": member.get("role"),
                                "calendar_id": cal_id,
                                "available_now": False,
                                "source": "calendar_error",
                            }
                        )
                        continue
                    busy = list(cal_info.get("busy", []))
                    now_busy = any(
                        _parse_iso_dt(str(b["start"])) < window_end
                        and _parse_iso_dt(str(b["end"])) > now
                        for b in busy
                        if b.get("start") and b.get("end")
                    )
                    checked.append(
                        {
                            "name": member.get("name"),
                            "role": member.get("role"),
                            "calendar_id": cal_id,
                            "available_now": not now_busy,
                            "source": "google_calendar",
                        }
                    )
                    if not now_busy:
                        return {
                            "member": member,
                            "mode": "google_calendar",
                            "calendar_mode": "google_calendar",
                            "is_free_now": True,
                            "calendar_id": cal_id,
                            "booked_slot": None,
                            "checked_candidates": checked,
                        }
                    slot_start = _find_next_open_slot(busy, now + timedelta(minutes=15)) or (
                        now + timedelta(hours=1)
                    )
                    if earliest_option is None or slot_start < earliest_option[0]:
                        earliest_option = (slot_start, member, cal_id)

                if earliest_option is not None:
                    slot_start, chosen_member, chosen_cal = earliest_option
                    slot_end = slot_start + timedelta(minutes=30)
                    event_body: dict[str, Any] = {
                        "summary": f"MetaMate Live Demo Follow-up ({chosen_member.get('name')})",
                        "description": f"Handoff reason: {reason}"
                        + (f"\nProspect contact: {prospect_email}" if prospect_email else ""),
                        "start": {
                            "dateTime": slot_start.isoformat(),
                            "timeZone": cfg.prospect_timezone,
                        },
                        "end": {
                            "dateTime": slot_end.isoformat(),
                            "timeZone": cfg.prospect_timezone,
                        },
                    }
                    if prospect_email:
                        event_body["attendees"] = [{"email": prospect_email}]
                    try:
                        created = (
                            svc.events().insert(calendarId=chosen_cal, body=event_body).execute()
                        )
                    except Exception:
                        event_body.pop("attendees", None)
                        created = (
                            svc.events().insert(calendarId=chosen_cal, body=event_body).execute()
                        )
                    return {
                        "member": chosen_member,
                        "mode": "google_calendar",
                        "calendar_mode": "google_calendar",
                        "is_free_now": False,
                        "calendar_id": chosen_cal,
                        "booked_slot": slot_start.astimezone(lagos).strftime("%Y-%m-%d %H:%M %Z"),
                        "calendar_booked": True,  # a real Google Calendar event was created
                        "event_link": created.get("htmlLink"),
                        "checked_candidates": checked,
                    }
            except Exception as exc:
                logger.warning("Batch Google Calendar check failed (%s)", type(exc).__name__)

    # Team Roster schedule fallback when Google Calendar API isn't configured for these calendars.
    checked = []
    chosen: dict[str, Any] | None = None
    for member in candidates:
        avail = bool(member.get("is_available", True))
        checked.append(
            {
                "name": member.get("name"),
                "role": member.get("role"),
                "calendar_id": _member_calendar_id(member, cfg),
                "available_now": avail,
                "source": "team_roster",
            }
        )
        if avail and chosen is None:
            chosen = member
            break

    if chosen is not None:
        return {
            "member": chosen,
            "mode": "mock",
            "calendar_mode": "team_roster",
            "is_free_now": True,
            "calendar_id": _member_calendar_id(chosen, cfg),
            "booked_slot": None,
            "checked_candidates": checked,
        }

    fallback_member = candidates[0]
    next_slot = (
        (now + timedelta(minutes=45)).astimezone(lagos).replace(minute=30, second=0, microsecond=0)
    )
    # Roster only: no calendar event exists and no invite is sent, so this is a PROPOSED
    # time for the teammate to confirm, not a booking.
    return {
        "member": fallback_member,
        "mode": "mock",
        "calendar_mode": "team_roster",
        "is_free_now": False,
        "calendar_id": _member_calendar_id(fallback_member, cfg),
        "booked_slot": None,
        "calendar_booked": False,
        "proposed_slot": next_slot.strftime("%Y-%m-%d %H:%M %Z"),
        "checked_candidates": checked,
    }


async def check_team_calendars_and_route_async(
    *,
    role: str,
    team_members: list[dict[str, Any]],
    routing_rules: list[dict[str, Any]] | None,
    prospect_email: str,
    reason: str,
    config: AgentConfig | None = None,
) -> dict[str, Any]:
    """Run batch multi-candidate calendar check off the async event loop."""
    return await asyncio.to_thread(
        check_team_calendars_and_route,
        role=role,
        team_members=team_members,
        routing_rules=routing_rules,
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
    checked_candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a Slack Block Kit card payload with Join Call button."""
    prospect_label = prospect.get("name") or "Prospect"
    company = prospect.get("company") or "Unknown Company"
    team_size = prospect.get("team_size") or "Unknown"
    features_text = ", ".join(features_shown) if features_shown else "Discovery in progress"
    checked_line = ""
    if checked_candidates:
        checked_line = " · ".join(
            f"{c.get('name')}: {'Free' if c.get('available_now') else 'Busy'}"
            for c in checked_candidates
        )

    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"Incoming Call Handoff -> {member.get('name')} ({member.get('role')})",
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
    ]
    if checked_line:
        blocks.append(
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Calendars Checked:*\n{checked_line}"},
            }
        )
    blocks.append(
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "style": "primary",
                    "text": {"type": "plain_text", "text": "Answer & Join Live Call"},
                    "url": join_url,
                    "action_id": f"join_call_{call_id}",
                }
            ],
        }
    )

    return {
        "text": f"MetaMate Handoff: {member.get('name')} needed in live demo for {company}",
        "blocks": blocks,
    }


async def send_email_notification(
    *,
    to_email: str,
    member_name: str,
    role: str,
    prospect: dict[str, Any],
    reason: str,
    join_url: str,
    config: AgentConfig | None = None,
) -> dict[str, Any]:
    """Send live call-join email via Resend when RESEND_API_KEY + EMAIL_FROM are configured."""
    cfg = config or get_agent_config()
    api_key = cfg.resend_api_key.get_secret_value().strip()
    sender = cfg.email_from.strip()
    target = (to_email or "").strip()
    if (
        cfg.mock_mode == "on"
        or not api_key
        or not sender
        or not target
        or target.endswith((".test", ".example"))
    ):
        return {"delivered": False, "mode": "mock", "to": target}

    company = prospect.get("company") or "Live Prospect"
    prospect_name = prospect.get("name") or "Prospect"
    html = (
        f"<p>Hi {member_name},</p>"
        f"<p>You are needed in a live <strong>MetaMate</strong> product demo call for "
        f"<strong>{prospect_name} ({company})</strong> ({role}).</p>"
        f"<p><strong>Reason:</strong> {reason}</p>"
        f'<p><a href="{join_url}" style="padding:10px 18px;background:#7c3aed;color:#fff;'
        f'border-radius:8px;text-decoration:none;font-weight:bold;">Answer & Join Live Call</a></p>'
    )
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": sender,
                    "to": [target],
                    "subject": f"MetaMate Live Call Handoff: {company} ({role})",
                    "html": html,
                },
            )
            resp.raise_for_status()
        return {"delivered": True, "mode": "resend", "to": target}
    except Exception as exc:
        logger.warning("Resend email notification failed (%s)", type(exc).__name__)
        return {"delivered": False, "mode": "mock-fallback", "to": target}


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


def build_teams_card(
    *,
    member: dict[str, Any],
    prospect: dict[str, Any],
    features_shown: list[str],
    reason: str,
    intent_score: int,
    join_url: str,
    checked_candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a Teams Workflows webhook payload: Adaptive Card with a Join Live Call button.

    The specialist is @mentioned (Teams pushes a notification to them) when their roster
    email is a real address; placeholder demo emails get a plain-text name instead.
    """
    member_name = str(member.get("name") or "Specialist")
    member_role = str(member.get("role") or "specialist")
    member_email = str(member.get("email") or "").strip()
    can_mention = "@" in member_email and not member_email.lower().endswith((".test", ".example"))
    who = f"<at>{member_name}</at>" if can_mention else f"**{member_name}**"
    company = prospect.get("company") or "Unknown Company"
    facts = [
        {"title": "Prospect", "value": f"{prospect.get('name') or 'Prospect'} ({company})"},
        {"title": "Team size", "value": str(prospect.get("team_size") or "Unknown")},
        {"title": "Intent score", "value": f"{intent_score}/100"},
        {
            "title": "Features seen",
            "value": ", ".join(features_shown) if features_shown else "Discovery in progress",
        },
        {"title": "Reason", "value": reason or "Prospect asked for a human"},
    ]
    if checked_candidates:
        facts.append(
            {
                "title": "Availability checked",
                "value": " · ".join(
                    f"{c.get('name')}: {'Free' if c.get('available_now') else 'Busy'}"
                    for c in checked_candidates
                ),
            }
        )

    card: dict[str, Any] = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.4",
        "msteams": {"width": "Full"},
        "body": [
            {
                "type": "TextBlock",
                "text": "Live demo needs you now",
                "weight": "Bolder",
                "size": "Large",
                "color": "Attention",
            },
            {
                "type": "TextBlock",
                "text": f"{who} ({member_role}): a prospect in a live MetaMate demo asked for help.",
                "wrap": True,
            },
            {"type": "FactSet", "facts": facts},
        ],
        "actions": [
            {
                "type": "Action.OpenUrl",
                "title": "Answer & Join Live Call",
                "url": join_url,
                "style": "positive",
            }
        ],
    }
    if can_mention:
        card["msteams"]["entities"] = [
            {
                "type": "mention",
                "text": f"<at>{member_name}</at>",
                "mentioned": {"id": member_email, "name": member_name},
            }
        ]

    return {
        "type": "message",
        # Used by a "Chat with Flow bot" workflow to DM the chosen specialist directly
        # (Recipient = @{triggerBody()?['recipient']}); ignored by channel-post workflows.
        "recipient": member_email if can_mention else "",
        "recipient_name": member_name,
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": card,
            }
        ],
    }


async def send_teams_notification(
    payload: dict[str, Any],
    *,
    config: AgentConfig | None = None,
) -> dict[str, Any]:
    """Post the Adaptive Card to TEAMS_WEBHOOK_URL, or log a mock Teams alert."""
    cfg = config or get_agent_config()
    webhook = cfg.teams_webhook_url.get_secret_value().strip()
    if cfg.mock_mode == "on" or not webhook:
        logger.info("[Mock Teams] handoff alert card prepared")
        return {"delivered": False, "mode": "mock", "payload": payload}

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(webhook, json=payload)
            resp.raise_for_status()  # Workflows answers 202 Accepted
        return {"delivered": True, "mode": "teams", "payload": payload}
    except Exception as exc:
        logger.warning("Teams webhook failed (%s) – recorded in team console", type(exc).__name__)
        return {"delivered": False, "mode": "mock-fallback", "payload": payload}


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
