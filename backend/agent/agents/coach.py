"""Background Coach supervisor: whispers live guidance to agent and human team without blocking voice."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from ..llm import LLMRouter
from ..state import CallState, EventBus

logger = logging.getLogger(__name__)


class CoachInsight(BaseModel):
    confusion: bool = False
    reason: str = ""
    objection_type: str | None = None
    buying_signal: str | None = None
    competitor_mentioned: str | None = None
    intent_delta: int = 0
    hint_for_agent: str = ""
    hint_for_human: str = ""


class CoachSupervisor:
    """Evaluates prospect turns asynchronously after speech completes."""

    def __init__(self, llm_router: LLMRouter | None = None) -> None:
        self.llm = llm_router or LLMRouter()

    async def analyze_turn(
        self,
        *,
        prospect_text: str,
        state: CallState,
        bus: EventBus,
        product_map: dict[str, Any],
    ) -> CoachInsight:
        clean = prospect_text.strip()
        providers = self.llm.config.available_llm_providers()
        # Use rule heuristics for mock mode or short navigation utterances to avoid false alerts and extra API load.
        if providers == ["mock"] or providers[0] == "mock" or len(clean.split()) <= 4:
            insight = self._heuristic_analyze(prospect_text, state, product_map)
        else:
            insight = await self._llm_analyze(prospect_text, state)

        # Apply state updates safely with real wall-clock UTC timestamps
        now_ts = datetime.now(UTC).isoformat()
        if insight.confusion:
            state.confusion_flags.append(
                {
                    "ts": now_ts,
                    "reason": insight.reason or "Prospect expressed confusion",
                    "quote": prospect_text[:180],
                }
            )
            await bus.emit(
                "coach.confusion",
                {"reason": insight.reason, "quote": prospect_text[:180], "ts": now_ts},
            )

        if insight.objection_type:
            state.objections.append(
                {
                    "ts": now_ts,
                    "type": insight.objection_type,
                    "text": prospect_text[:200],
                    "resolved": False,
                }
            )

        if insight.buying_signal and insight.buying_signal not in state.buying_signals:
            state.buying_signals.append(insight.buying_signal)

        state.intent_score = max(0, min(100, state.intent_score + insight.intent_delta))
        state.coach_hint = insight.hint_for_agent

        await bus.emit(
            "coach.whisper",
            {
                "confusion": insight.confusion,
                "reason": insight.reason,
                "objection_type": insight.objection_type,
                "buying_signal": insight.buying_signal,
                "competitor_mentioned": insight.competitor_mentioned,
                "intent_score": state.intent_score,
                "hint_for_agent": insight.hint_for_agent,
                "hint_for_human": insight.hint_for_human,
                "bant": state.bant,
            },
        )
        return insight

    async def _llm_analyze(self, prospect_text: str, state: CallState) -> CoachInsight:
        prompt = (
            "You are a silent sales coach listening to a live B2B product demo. "
            "Set confusion=true ONLY if the prospect explicitly says they are confused, lost, or asks you to slow down/re-explain (never on normal navigation commands or short replies). "
            "Respond ONLY with valid JSON matching keys: confusion (bool), reason (str), "
            "objection_type (str|null), buying_signal (str|null), competitor_mentioned (str|null), "
            "intent_delta (int between -15 and 20), hint_for_agent (str), hint_for_human (str)."
        )
        turns_text = "\n".join(f"{t['speaker']}: {t['text']}" for t in state.recent_turns(6))
        user_msg = (
            f"Current intent_score={state.intent_score}, features_shown={state.features_shown}.\n"
            f"Recent transcript:\n{turns_text}\nLatest prospect turn: {prospect_text}"
        )
        try:
            res = await self.llm.complete_turn(
                system_prompt=prompt,
                messages=[{"role": "user", "content": user_msg}],
                tier="fast",
                mock_context={"user_text": prospect_text},
            )
            raw = res.text.strip().strip("`")
            if raw.startswith("json"):
                raw = raw[4:].strip()
            return CoachInsight.model_validate(json.loads(raw))
        except Exception as exc:
            logger.debug("Coach LLM fallback to rules (%s)", type(exc).__name__)
            return self._heuristic_analyze(prospect_text, state, {})

    def _heuristic_analyze(
        self, prospect_text: str, state: CallState, product_map: dict[str, Any]
    ) -> CoachInsight:
        lower = prospect_text.lower()
        confusion = any(
            w in lower
            for w in (
                "confused",
                "don't understand",
                "dont understand",
                "what do you mean",
                "lost",
                "wait how",
                "explain again",
                "unclear",
            )
        )
        objection_type: str | None = None
        if any(w in lower for w in ("expensive", "too much", "budget", "cheaper", "discount")):
            objection_type = "price"
        elif any(
            w in lower
            for w in (
                "already use",
                "spreadsheet",
                "excel",
                "hubspot",
                "zoho",
                "salesforce",
                "migrate",
            )
        ):
            objection_type = "switching"

        competitor: str | None = None
        for comp in ("hubspot", "salesforce", "zoho", "pipedrive", "excel", "spreadsheet"):
            if comp in lower:
                competitor = comp.title()
                break

        buying_signal: str | None = None
        intent_delta = 3
        if any(w in lower for w in ("pricing", "price", "plan", "cost", "how much")):
            buying_signal = "Asked about pricing plans"
            intent_delta = 10
        elif any(
            w in lower
            for w in (
                "discount",
                "contract",
                "rollout",
                "team",
                "seats",
                "trial",
                "book",
                "meeting",
            )
        ):
            buying_signal = f"Commercial engagement: {prospect_text[:70]}"
            intent_delta = 14
        elif any(w in lower for w in ("show", "lead", "deal", "report", "roi")):
            buying_signal = "Requested live product walkthrough"
            intent_delta = 8

        if confusion:
            intent_delta = -3

        hint_agent = (
            "Slow down, re-explain in one plain sentence, and highlight the target element."
            if confusion
            else (
                "Propose a concrete next step (trial or sales meeting)."
                if state.intent_score >= 65 and not state.next_step
                else "Keep demo tailored to their team workflow and BANT."
            )
        )
        hint_human = (
            f"Prospect asked about {competitor} or switching — mention 48h CSV migration."
            if competitor
            else (
                "Confusion detected: reassure and confirm regional/workflow expectations."
                if confusion
                else f"Intent {min(100, state.intent_score + intent_delta)}/100. Features shown: {', '.join(state.features_shown) or 'none yet'}. Suggest confirming timeline."
            )
        )
        return CoachInsight(
            confusion=confusion,
            reason="Prospect requested clarification" if confusion else "",
            objection_type=objection_type,
            buying_signal=buying_signal,
            competitor_mentioned=competitor,
            intent_delta=intent_delta,
            hint_for_agent=hint_agent,
            hint_for_human=hint_human,
        )
