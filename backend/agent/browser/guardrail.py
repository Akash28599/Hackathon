"""Code-level guardrails blocking destructive, billing, or credential-leaking actions."""

from __future__ import annotations

from pydantic import BaseModel

BLOCKED_ACTION_KEYWORDS: tuple[str, ...] = (
    "delete",
    "remove",
    "drop ",
    "drop table",
    "drop database",
    "wipe",
    "destroy",
    "payment",
    "billing",
    "credit card",
    "checkout",
    "cancel subscription",
    "reset workspace",
    "settings",
    "payout",
    "api key",
)


class GuardrailDecision(BaseModel):
    allowed: bool
    reason: str
    blocked_keyword: str | None = None


def check_action_allowed(action_text: str, *, safe: bool = False) -> GuardrailDecision:
    """Block destructive/billing actions unless explicitly marked safe in product map."""
    if safe:
        return GuardrailDecision(allowed=True, reason="Explicitly marked safe in product map")

    lower = action_text.lower()
    for kw in BLOCKED_ACTION_KEYWORDS:
        if kw in lower:
            return GuardrailDecision(
                allowed=False,
                reason=f"Guardrail blocked sensitive/destructive action matching '{kw.strip()}'",
                blocked_keyword=kw.strip(),
            )
    return GuardrailDecision(allowed=True, reason="Action passed guardrail allowlist")
