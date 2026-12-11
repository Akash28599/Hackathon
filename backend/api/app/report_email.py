"""Post-call analytics email to admins (Resend if configured, otherwise SMTP, otherwise log)."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from html import escape
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger("metamate.report_email")


def admin_report_recipients(settings: Settings) -> list[str]:
    raw = settings.admin_report_emails.strip() or settings.admin_email.strip()
    return [e.strip() for e in raw.split(",") if "@" in e.strip()]


def _fmt_duration(started_at: datetime | None, ended_at: datetime | None) -> str:
    if not started_at or not ended_at:
        return "—"
    secs = max(0, int((ended_at - started_at).total_seconds()))
    return f"{secs // 60}m {secs % 60:02d}s"


def _list_html(title: str, items: list[str]) -> str:
    if not items:
        return ""
    lis = "".join(f"<li>{escape(i)}</li>" for i in items)
    return f'<h3 style="margin:18px 0 6px;font-size:15px">{escape(title)}</h3><ul style="margin:0;padding-left:20px">{lis}</ul>'


def build_report_email(
    *,
    call_id: str,
    prospect: dict[str, Any],
    report: dict[str, Any],
    started_at: datetime | None,
    ended_at: datetime | None,
    web_url: str,
) -> tuple[str, str, str]:
    """Return (subject, plain_text, html) for the post-call analytics email."""
    name = str(prospect.get("name") or "Prospect")
    company = str(prospect.get("company") or "Unknown company")
    intent = report.get("intent_score", "—")
    owner = str(report.get("owner") or "Unassigned")
    link = f"{web_url.rstrip('/')}/analytics/{call_id}"
    next_step = report.get("next_step") or {}
    next_step_txt = (
        f"{next_step.get('type', '')} — {next_step.get('when', '') or next_step.get('details', '')}".strip(
            " —"
        )
        if isinstance(next_step, dict) and next_step
        else "None secured"
    )

    questions = [str(q.get("text", "")) for q in report.get("questions", []) if q.get("text")]
    objections = [
        f"{o.get('type', 'objection')}: {o.get('text', '')}"
        + (" (resolved)" if o.get("resolved") else "")
        for o in report.get("objections", [])
    ]
    confusion = [
        f"{c.get('reason', '')}" + (f' — "{c["quote"]}"' if c.get("quote") else "")
        for c in report.get("confusion_points", [])
    ]
    handoffs = [
        f"{h.get('person', 'Specialist')} ({h.get('role', '')}): {h.get('reason', '')}"
        for h in report.get("handoffs", [])
    ]
    features = [str(f) for f in report.get("features_shown", [])]
    actions = [str(a) for a in report.get("action_items", [])]
    signals = [str(s) for s in report.get("buying_signals", [])]

    subject = f"MetaMate call report: {company} ({name}) — intent {intent}/100"

    rows = [
        ("Prospect", f"{name} · {company}"),
        ("Duration", _fmt_duration(started_at, ended_at)),
        ("Intent score", f"{intent}/100"),
        ("Owner", owner),
        ("Next step", next_step_txt),
    ]
    rows_html = "".join(
        f'<tr><td style="padding:4px 14px 4px 0;color:#666">{escape(k)}</td>'
        f'<td style="padding:4px 0"><b>{escape(v)}</b></td></tr>'
        for k, v in rows
    )
    html = (
        '<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#111;max-width:640px">'
        '<h2 style="margin:0 0 4px">MetaMate post-call analytics</h2>'
        f'<p style="margin:0 0 14px;color:#666">Call {escape(call_id)}</p>'
        f'<table style="border-collapse:collapse">{rows_html}</table>'
        f'<h3 style="margin:18px 0 6px;font-size:15px">Summary</h3><p style="margin:0">{escape(str(report.get("summary", "")))}</p>'
        + _list_html("Questions asked", questions)
        + _list_html("Where they got confused", confusion)
        + _list_html("Objections", objections)
        + _list_html("Human handoffs", handoffs)
        + _list_html("Features shown", features)
        + _list_html("Buying signals", signals)
        + _list_html("Action items", actions)
        + f'<p style="margin:22px 0"><a href="{escape(link, quote=True)}" '
        'style="padding:10px 18px;background:#7c3aed;color:#fff;border-radius:8px;'
        'text-decoration:none;font-weight:bold">Open full report</a></p>'
        "</div>"
    )

    def _section(title: str, items: list[str]) -> str:
        return f"\n{title}:\n" + "\n".join(f"  - {i}" for i in items) if items else ""

    text = (
        "MetaMate post-call analytics\n\n"
        + "\n".join(f"{k}: {v}" for k, v in rows)
        + f"\n\nSummary:\n{report.get('summary', '')}\n"
        + _section("Questions asked", questions)
        + _section("Where they got confused", confusion)
        + _section("Objections", objections)
        + _section("Human handoffs", handoffs)
        + _section("Features shown", features)
        + _section("Action items", actions)
        + f"\n\nFull report: {link}\n"
    )
    return subject, text, html


def _send_smtp(settings: Settings, to: list[str], subject: str, text: str, html: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.email_from.strip() or settings.smtp_user.strip()
    msg["To"] = ", ".join(to)
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    ctx = ssl.create_default_context()
    # Google shows App Passwords in spaced groups ("abcd efgh ijkl mnop"); accept either form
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


def _smtp_login(s: smtplib.SMTP, user: str, password: str) -> None:
    """Log in with a single mechanism so a rejected password surfaces as a clear 535 error.

    smtplib.login() retries other mechanisms after a 535, and Gmail drops the connection on the
    second try, which hides the real cause behind SMTPServerDisconnected.
    """
    if not user:
        return
    s.ehlo_or_helo_if_needed()
    methods = (s.esmtp_features.get("auth") or "").upper().split()
    if "PLAIN" in methods:
        s.user, s.password = user, password
        s.auth("PLAIN", s.auth_plain)
    else:
        s.login(user, password)


def _smtp_error_hint(settings: Settings, exc: Exception) -> str:
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        if "gmail" in settings.smtp_host.lower():
            return (
                "Gmail rejected SMTP_USER/SMTP_PASSWORD: use a 16-character App Password "
                "(Google Account > Security > 2-Step Verification > App passwords), not the "
                "account password"
            )
        return f"SMTP server rejected the credentials ({exc.smtp_code})"
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return "SMTP server refused EMAIL_FROM; it must match SMTP_USER or an allowed alias"
    return type(exc).__name__


async def send_admin_call_report(
    settings: Settings,
    *,
    call_id: str,
    prospect: dict[str, Any],
    report: dict[str, Any],
    started_at: datetime | None,
    ended_at: datetime | None,
) -> dict[str, Any]:
    """Email the post-call analytics to ADMIN_REPORT_EMAILS / ADMIN_EMAIL. Never raises."""
    to = admin_report_recipients(settings)
    if not to:
        return {"delivered": False, "mode": "no-recipient"}
    subject, text, html = build_report_email(
        call_id=call_id,
        prospect=prospect,
        report=report,
        started_at=started_at,
        ended_at=ended_at,
        web_url=settings.web_url,
    )
    resend_key = settings.resend_api_key.get_secret_value().strip()
    try:
        if settings.mock_mode == "on":
            pass
        elif resend_key and settings.email_from.strip():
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
                    },
                )
                resp.raise_for_status()
            logger.info("Post-call report emailed via Resend for call %s", call_id)
            return {"delivered": True, "mode": "resend", "to": to}
        elif settings.smtp_host.strip():
            await asyncio.to_thread(_send_smtp, settings, to, subject, text, html)
            logger.info("Post-call report emailed via SMTP for call %s", call_id)
            return {"delivered": True, "mode": "smtp", "to": to}
    except Exception as exc:
        hint = _smtp_error_hint(settings, exc)
        logger.warning("Post-call report email failed: %s", hint)
        return {"delivered": False, "mode": "error", "error": hint}

    logger.info("[Mock email] post-call report for call %s (set RESEND_* or SMTP_*)", call_id)
    return {"delivered": False, "mode": "mock"}
