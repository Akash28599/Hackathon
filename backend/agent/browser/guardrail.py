"""Code-level guardrails blocking destructive, billing, cross-origin, or credential-leaking actions."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from pydantic import BaseModel

# Each rule is (label, regex). Rules match whole words or word stems on normalised text (see
# _normalize_action_text) instead of raw substrings: substrings blocked "Compare plans"
# ("pare"), "market share" ("share") and "drag and drop" ("drop "), yet let "deleting",
# "deletion" and "removal" through because they do not contain "delete" / "remove".
_BLOCKED_ACTION_RULES: tuple[tuple[str, str], ...] = (
    # Destructive data actions, any inflection (delete/deleting/deletion, remove/removal, ...)
    ("delete", r"\bdelet\w*"),
    ("remove", r"\bremov\w*"),
    ("wipe", r"\bwip(?:e|ed|es|ing)\b"),
    ("erase", r"\beras(?:e|ed|es|ing|ure)\b"),
    ("purge", r"\bpurg(?:e|ed|es|ing)\b"),
    ("destroy", r"\bdestroy\w*"),
    ("truncate", r"\btruncat\w*"),
    # "drop table" / "drop all leads", but not "drag and drop" or "drop the deal into Won"
    ("drop", r"\bdrop\s+(?:the\s+)?(?:table|database|db|all|every(?:thing)?)\b"),
    # "clear all leads" / "clear everything", but not "clear all filters"
    ("clear all", r"\bclear\s+(?:out\s+)?(?:all|every(?:thing)?)\b(?!\s+(?:the\s+)?filters?\b)"),
    ("archive", r"\barchiv\w*"),
    ("deactivate", r"\bdeactivat\w*"),
    ("revoke", r"\brevo[kc]\w*"),
    # Session / account controls that would break the live demo session
    ("log out", r"\b(?:log|sign)\s?out\b"),
    # Bulk messaging: "send email to all leads", "email everyone", "message all contacts"
    (
        "bulk send",
        r"\bsend(?:s|ing)?\b(?:\s+\w+){0,3}?\s+(?:to\s+)?(?:all|every(?:one|body)?)\b"
        r"|\b(?:e\s?mail|message|sms)\s+(?:to\s+)?(?:all|every(?:one|body)?)\b",
    ),
    # Billing, payment and credentials
    ("payment", r"\bpayments?\b"),
    ("payout", r"\bpayouts?\b"),
    ("billing", r"\bbilling\b"),
    ("credit card", r"\bcredit\s+cards?\b"),
    ("checkout", r"\bcheckout\b"),
    ("cancel subscription", r"\bcancel\s+(?:\w+\s+)?subscriptions?\b"),
    # Opening or explaining Settings is allowed; reset/billing controls there are still caught.
    ("reset workspace", r"\breset\s+(?:the\s+|this\s+|your\s+)?workspace\b"),
    ("api key", r"\bapi\s?keys?\b"),
    ("password", r"\bpasswords?\b"),
    # Yoruba, Hausa, Igbo and Hindi (romanised) destructive / payment terms, whole words only.
    ("parẹ́", r"(?<!\w)parẹ́(?!\w)"),  # Yoruba: erase / delete (with tone marks)
    ("goge", r"\bgoge\b"),  # Hausa: erase
    ("biya", r"\bbiya\b"),  # Hausa: pay
    ("hichaa", r"\bhichaa\b"),  # Igbo: wipe clean
    ("kpochapụ", r"(?<!\w)kpochapụ(?!\w)"),  # Igbo: sweep away / erase
    ("hatao", r"\bhatao\b"),  # Hindi: remove
    ("mitao", r"\bmitao\b"),  # Hindi: erase
    ("bhugtan", r"\bbhugtan\b"),  # Hindi: payment
)

_COMPILED_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (label, re.compile(unicodedata.normalize("NFC", pattern)))
    for label, pattern in _BLOCKED_ACTION_RULES
)

# Kept for callers that only need the rule names.
BLOCKED_ACTION_KEYWORDS: tuple[str, ...] = tuple(label for label, _ in _BLOCKED_ACTION_RULES)

# Controls that are not destructive but must never become auto-generated "safe" skills:
# data exports/downloads leave the sandbox and need a human-curated feature instead.
_NEEDS_CURATION_RE = re.compile(r"\b(?:export\w*|download\w*)\b")


class GuardrailDecision(BaseModel):
    allowed: bool
    reason: str
    blocked_keyword: str | None = None


def _normalize_action_text(text: str) -> str:
    """Lower-case text and split test ids, URLs and camelCase into words for rule matching.

    "delete-all-leads-btn" -> "delete all leads btn", "btnLogOut" -> "btn log out",
    "/account/delete" -> " account delete".
    """
    clean = unicodedata.normalize("NFC", text)
    clean = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", clean)
    clean = re.sub(r"[_\-/.:#?=&]+", " ", clean)
    return clean.lower()


def is_same_origin(target_url: str, base_url: str) -> bool:
    """Ensure absolute navigation stays strictly within the demo product's origin."""
    parsed_base = urlparse(base_url)
    parsed_target = urlparse(target_url)
    if not parsed_target.scheme and not parsed_target.netloc:
        return True
    if parsed_target.scheme not in {"http", "https"}:
        return False
    return parsed_target.netloc.lower() == parsed_base.netloc.lower()


def needs_human_curation(action_text: str) -> bool:
    """True for export/download controls that the crawler must not auto-mark as safe skills."""
    return bool(_NEEDS_CURATION_RE.search(_normalize_action_text(action_text)))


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

    normalized = _normalize_action_text(clean)
    for label, pattern in _COMPILED_RULES:
        if pattern.search(normalized):
            return GuardrailDecision(
                allowed=False,
                reason=f"Guardrail blocked sensitive/destructive action matching '{label}'",
                blocked_keyword=label,
            )
    return GuardrailDecision(allowed=True, reason="Action passed guardrail allowlist")


# On a real website studied from a URL, anything that sends information to its owner is out
# of bounds: the agent shows where a form is and explains it, the prospect submits it themselves.
# This matters most on sites for children (entries, club sign-ups, uploads of photos).
_EXTERNAL_SUBMIT_RE = re.compile(
    r"\b(?:submit|send|upload|attach|sign\s*up|signup|register|enrol|enroll|join|apply|"
    r"subscribe|log\s*in|login|sign\s*in|buy|purchase|pay|donate|checkout|add\s+to\s+cart|"
    r"order\s+now|book\s+now|vote)\b",
    re.IGNORECASE,
)


def check_external_site_action(action_text: str) -> GuardrailDecision:
    """Block actions that would submit data or sign anyone up on a real third-party website."""
    match = _EXTERNAL_SUBMIT_RE.search(action_text)
    if match:
        word = match.group(0).lower()
        return GuardrailDecision(
            allowed=False,
            reason=(
                f"On a real website I only show and explain; I won't '{word}' anything on it. "
                "You can do that yourself once you're ready."
            ),
            blocked_keyword=word,
        )
    return GuardrailDecision(allowed=True, reason="Read-only action on a real website")
