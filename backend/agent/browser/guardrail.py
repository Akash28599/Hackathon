"""Code-level guardrails blocking destructive, billing, cross-origin, or credential-leaking actions."""

from __future__ import annotations

from urllib.parse import urlparse

from pydantic import BaseModel

BLOCKED_ACTION_KEYWORDS: tuple[str, ...] = (
    "delete",
    "remove",
    "drop ",
    "drop table",
    "drop database",
    "wipe",
    "destroy",
    "erase",
    "purge",
    "payment",
    "billing",
    "credit card",
    "checkout",
    "cancel subscription",
    "reset workspace",
    # Opening or explaining Settings is allowed; the billing, payment and reset
    # controls on that page are still caught by the keywords above.
    "payout",
    "api key",
    "password",
    # Nigerian Pidgin, Yoruba, Hausa, Igbo & Hindi destructive / payment terms
    "parẹ́",
    "pare",
    "goge",
    "share",
    "biya",
    "hichaa",
    "kpochapụ",
    "hatao",
    "mitao",
    "bhugtan",
)


class GuardrailDecision(BaseModel):
    allowed: bool
    reason: str
    blocked_keyword: str | None = None


def is_same_origin(target_url: str, base_url: str) -> bool:
    """Ensure absolute navigation stays strictly within the demo product's origin."""
    parsed_base = urlparse(base_url)
    parsed_target = urlparse(target_url)
    if not parsed_target.scheme and not parsed_target.netloc:
        return True
    if parsed_target.scheme not in {"http", "https"}:
        return False
    return parsed_target.netloc.lower() == parsed_base.netloc.lower()


def check_action_allowed(
    action_text: str, *, safe: bool = False, require_label: bool = False
) -> GuardrailDecision:
    """Block destructive/billing/unlabeled actions unless explicitly marked safe in product map."""
    if safe:
        return GuardrailDecision(allowed=True, reason="Explicitly marked safe in product map")

    clean = action_text.strip()
    if require_label and not clean:
        return GuardrailDecision(
            allowed=False,
            reason="Guardrail blocked unlabeled icon-only control with unknown side effects",
            blocked_keyword="unlabeled",
        )

    lower = clean.lower()
    for kw in BLOCKED_ACTION_KEYWORDS:
        if kw in lower:
            return GuardrailDecision(
                allowed=False,
                reason=f"Guardrail blocked sensitive/destructive action matching '{kw.strip()}'",
                blocked_keyword=kw.strip(),
            )
    return GuardrailDecision(allowed=True, reason="Action passed guardrail allowlist")
