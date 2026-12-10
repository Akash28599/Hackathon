"""Post-call Analyst agent generating structured call report and knowledge suggestions."""

from __future__ import annotations

import json
import logging
from typing import Any

from ..llm import LLMRouter
from ..state import CallState

logger = logging.getLogger(__name__)


async def generate_call_report(
    state: CallState,
    product_map: dict[str, Any],
    *,
    llm_router: LLMRouter | None = None,
) -> dict[str, Any]:
    """Produce structured post-call report JSON and pending knowledge suggestions."""
    router = llm_router or LLMRouter()
    company = state.prospect.get("company") or "the prospect's team"
    prospect_name = state.prospect.get("name") or "there"
    owner_name = (state.owner or {}).get("name") or "Amaka Okafor"
    features = state.features_shown or ["dashboard_overview"]

    # Deterministic baseline report guarantees valid schema even offline/free-tier limit.
    questions = list(state.questions)
    for turn in state.transcript:
        if turn.get("role") == "prospect" and "?" in str(turn.get("text", "")):
            txt = str(turn["text"])
            if not any(q.get("text") == txt for q in questions):
                questions.append(
                    {
                        "ts": turn.get("ts"),
                        "text": txt,
                        "answered_by": "human" if state.handoffs else state.active_agent,
                    }
                )

    knowledge_suggestions: list[dict[str, str]] = []
    for q in questions:
        if q.get("answered_by") in {"human", "human_needed"}:
            knowledge_suggestions.append(
                {
                    "q": str(q.get("text", "")),
                    "a": (
                        f"Handled by {owner_name} during live handoff. Review and approve the "
                        "official answer to add it to approved FAQ."
                    ),
                    "source_quote": str(q.get("text", "")),
                }
            )

    if state.handoffs and not knowledge_suggestions:
        first_h = state.handoffs[0]
        knowledge_suggestions.append(
            {
                "q": str(first_h.get("reason", "Commercial/integration question")),
                "a": f"Escalated to {first_h.get('person', owner_name)} ({first_h.get('role', 'sales')}). Add approved guidance if recurring.",
                "source_quote": str(first_h.get("reason", "")),
            }
        )

    baseline: dict[str, Any] = {
        "summary": (
            f"Live interactive demo for {company} in {state.language}. "
            f"Showed {', '.join(features)} (intent score {state.intent_score}/100). "
            + (
                f"Handed off to {owner_name} for specialist follow-up."
                if state.handoffs
                else "Handled end-to-end by AI demo specialists."
            )
        ),
        "questions": questions,
        "confusion_points": state.confusion_flags,
        "objections": state.objections,
        "handoffs": [
            {
                "ts": h.get("ts"),
                "role": h.get("role"),
                "person": h.get("person"),
                "reason": h.get("reason"),
            }
            for h in state.handoffs
        ],
        "features_shown": features,
        "bant": state.bant,
        "intent_score": state.intent_score,
        "buying_signals": state.buying_signals,
        "next_step": state.next_step
        or {"type": "proposal", "when": "Sent after call", "owner": owner_name},
        "owner": owner_name,
        "follow_up_email": (
            f"Hi {prospect_name},\n\nThank you for exploring {product_map.get('product', 'Orbit CRM')} "
            f"with us today. We covered {', '.join(features)} tailored to {company}.\n\n"
            f"Your dedicated owner {owner_name} will follow up on your next step.\n\nBest regards,\nMetaMate & {product_map.get('product', 'Orbit CRM')} Team"
        ),
        "knowledge_suggestions": knowledge_suggestions,
    }

    providers = router.config.available_llm_providers()
    if providers and providers[0] != "mock":
        try:
            transcript_excerpt = "\n".join(
                f"{t['speaker']}: {t['text']}" for t in state.transcript[-18:]
            )
            prompt = (
                "Summarize this completed sales demo call into valid JSON with keys: "
                "summary (str), follow_up_email (str). Keep facts strictly grounded in transcript."
            )
            res = await router.complete_turn(
                system_prompt=prompt,
                messages=[{"role": "user", "content": transcript_excerpt}],
                tier="smart",
            )
            raw = res.text.strip().strip("`")
            if raw.startswith("json"):
                raw = raw[4:].strip()
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                if parsed.get("summary"):
                    baseline["summary"] = str(parsed["summary"])
                if parsed.get("follow_up_email"):
                    baseline["follow_up_email"] = str(parsed["follow_up_email"])
        except Exception as exc:
            logger.debug("Analyst smart enrichment skipped (%s)", type(exc).__name__)

    return baseline
