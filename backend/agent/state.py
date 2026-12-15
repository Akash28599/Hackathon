"""Shared CallState model, PII scrubbing, and async event dispatcher."""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from .demo_progress import DemoProgress

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<![\w₦$₹])(?:\+?\d[\d\s\-().]{7,}\d)(?!\w)")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _mask_phone(match: re.Match[str]) -> str:
    """Phone numbers have 10-15 digits; dates, booked times and Naira amounts stay readable."""
    candidate = match.group(0)
    digits = sum(ch.isdigit() for ch in candidate)
    if digits < 10 or digits > 15 or _DATE_RE.search(candidate):
        return candidate
    return "[phone-redacted]"


def mask_pii(text: str, extra_secrets: list[str] | None = None) -> str:
    """Mask email addresses, phone numbers, and any known credential strings."""
    masked = _EMAIL_RE.sub("[email-redacted]", text)
    masked = _PHONE_RE.sub(_mask_phone, masked)
    if extra_secrets:
        for secret in extra_secrets:
            if secret and len(secret) >= 4:
                masked = masked.replace(secret, "[secret-redacted]")
    return masked


class CallState(BaseModel):
    """Canonical in-call state shared across MetaMate, Ava, Coach, browser, and UI."""

    call_id: str
    room_name: str = ""
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    prospect: dict[str, Any] = Field(
        default_factory=lambda: {
            "name": "",
            "company": "",
            "role": "",
            "industry": "",
            "team_size": None,
            "language": "en-IN",
            "email": "",
        }
    )
    participants: list[dict[str, Any]] = Field(default_factory=list)
    bant: dict[str, Any] = Field(
        default_factory=lambda: {
            "budget": "",
            "authority": "",
            "need": "",
            "timeline": "",
        }
    )
    transcript: list[dict[str, Any]] = Field(default_factory=list)
    features_shown: list[str] = Field(default_factory=list)
    questions: list[dict[str, Any]] = Field(default_factory=list)
    objections: list[dict[str, Any]] = Field(default_factory=list)
    confusion_flags: list[dict[str, Any]] = Field(default_factory=list)
    buying_signals: list[str] = Field(default_factory=list)
    intent_score: int = 35
    handoffs: list[dict[str, Any]] = Field(default_factory=list)
    next_step: dict[str, Any] | None = None
    # Meeting slots last offered to the prospect (check_availability) and meetings booked
    offered_slots: list[dict[str, Any]] = Field(default_factory=list)
    offered_slots_role: str = "sales"
    pending_meeting_slot: str = ""  # slot chosen before the prospect gave an email
    meetings: list[dict[str, Any]] = Field(default_factory=list)
    owner: dict[str, Any] | None = None
    current_page: str = "/dashboard"
    language: str = "en-IN"
    voice_gender: str = "female"
    team_language: str = "en-NG"
    interpreter_mode: bool = False
    active_agent: str = "metamate"
    recording_consent: bool = False
    unsure_count: int = 0
    coach_hint: str = ""
    team_invite_code: str = ""
    demo: DemoProgress = Field(default_factory=DemoProgress)
    # The prospect said "don't walk me through, only explain what I ask": holds on every page
    # until they ask for the demo again.
    on_request_only: bool = False
    human_commitments: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, Any] = Field(
        default_factory=lambda: {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "estimated_cost_usd": 0.0,
            "fallbacks": 0,
            "rate_limits": 0,
            "latencies_ms": [],
            "by_model": {},
        }
    )

    def add_transcript_turn(
        self,
        *,
        speaker: str,
        role: str,
        text: str,
        lang: str | None = None,
        latency_ms: float | None = None,
        audience: str = "all",
        original_text: str | None = None,
        source_lang: str | None = None,
        source_speaker: str | None = None,
        source_role: str | None = None,
        tts_unavailable: bool = False,
        record_usage_latency: bool = True,
        extra_secrets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Append a PII-masked transcript turn."""
        clean_text = mask_pii(text, extra_secrets=extra_secrets)
        clean_audience = audience if audience in {"all", "prospect", "team"} else "all"
        entry: dict[str, Any] = {
            "id": uuid.uuid4().hex[:12],
            "speaker": speaker,
            "role": role,
            "text": clean_text,
            "ts": datetime.now(UTC).isoformat(),
            "lang": lang or self.language,
            "audience": clean_audience,
        }
        if original_text is not None:
            entry["original_text"] = mask_pii(original_text, extra_secrets=extra_secrets)
        if source_lang is not None:
            entry["source_lang"] = source_lang
        if source_speaker is not None:
            entry["source_speaker"] = source_speaker
        if source_role is not None:
            entry["source_role"] = source_role
        if tts_unavailable:
            entry["tts_unavailable"] = True
        if latency_ms is not None:
            entry["latency_ms"] = round(latency_ms, 1)
            if record_usage_latency:
                self.usage.setdefault("latencies_ms", []).append(round(latency_ms, 1))
        self.transcript.append(entry)
        return entry

    def record_usage(
        self,
        *,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        estimated_cost_usd: float,
        fallback_from: str | None = None,
        rate_limited: bool = False,
    ) -> None:
        self.usage["prompt_tokens"] += prompt_tokens
        self.usage["completion_tokens"] += completion_tokens
        self.usage["estimated_cost_usd"] = round(
            self.usage["estimated_cost_usd"] + estimated_cost_usd, 6
        )
        if fallback_from:
            self.usage["fallbacks"] += 1
        if rate_limited:
            self.usage["rate_limits"] += 1

        by_model = self.usage.setdefault("by_model", {})
        slot = by_model.setdefault(
            model,
            {"provider": provider, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0},
        )
        slot["prompt_tokens"] += prompt_tokens
        slot["completion_tokens"] += completion_tokens
        slot["cost_usd"] = round(slot["cost_usd"] + estimated_cost_usd, 6)

    def recent_turns(self, limit: int = 6) -> list[dict[str, Any]]:
        """Keep voice prompts compact for free-tier rate limits."""
        return self.transcript[-limit:]


EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]


class EventBus:
    """Non-blocking dispatcher sending events to Postgres & LiveKit/WebSocket brain view."""

    def __init__(self, call_id: str) -> None:
        self.call_id = call_id
        self._listeners: list[EventCallback] = []

    def subscribe(self, cb: EventCallback) -> None:
        self._listeners.append(cb)

    async def emit(self, event_type: str, data: dict[str, Any]) -> None:
        payload = {"call_id": self.call_id, "type": event_type, "data": data}
        if not self._listeners:
            return
        await asyncio.gather(
            *(listener(event_type, payload) for listener in self._listeners),
            return_exceptions=True,
        )

    def emit_background(self, event_type: str, data: dict[str, Any]) -> None:
        """Schedule event delivery without blocking the voice loop."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.emit(event_type, data))
        except RuntimeError:
            pass
