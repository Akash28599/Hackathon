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
    features = list(state.features_shown)

    def _find_teammate_answer(after_ts: str | None) -> tuple[str, str] | None:
        saw_anchor = after_ts is None
        for idx, t in enumerate(state.transcript):
            if not saw_anchor and str(t.get("ts", "")) >= str(after_ts or ""):
                saw_anchor = True
            if saw_anchor and t.get("role") == "team":
                speaker = str(t.get("speaker") or owner_name)
                ans_text = str(t.get("text") or "").strip()
                if ans_text and not ans_text.lower().startswith(("metamate,", "@metamate")):
                    return speaker, ans_text
            # Also handle prospect follow-up right after a teammate joined cleanly
            if saw_anchor and t.get("role") == "prospect" and "?" in str(t.get("text", "")):
                for nxt in state.transcript[idx + 1 : idx + 3]:
                    if nxt.get("role") == "team":
                        return str(nxt.get("speaker") or owner_name), str(
                            nxt.get("text") or ""
                        ).strip()
        return None

    def _usable_answer(text: str) -> bool:
        # A real teammate answer, not a greeting/one-word ack or a review placeholder
        clean = text.strip()
        return len(clean.split()) >= 3 and "needs human review" not in clean.lower()

    questions = list(state.questions)
    # Learn-from-human only covers questions the AI did NOT answer: its approved-knowledge
    # lookup failed ("human_needed"), or a teammate was the one who replied on the call.
    unanswered: list[dict[str, Any]] = [
        q for q in questions if q.get("answered_by") == "human_needed"
    ]
    for idx, turn in enumerate(state.transcript):
        if turn.get("role") == "prospect" and "?" in str(turn.get("text", "")):
            txt = str(turn["text"])
            if not any(q.get("text") == txt for q in questions):
                # Next speaker, skipping interpreter captions
                nxt_role = next(
                    (
                        t.get("role")
                        for t in state.transcript[idx + 1 :]
                        if t.get("role") != "interpreter"
                    ),
                    state.active_agent,
                )
                ans_by = "human" if nxt_role == "team" else str(nxt_role)
                entry = {"ts": turn.get("ts"), "text": txt, "answered_by": ans_by}
                questions.append(entry)
                if ans_by == "human":
                    unanswered.append(entry)

    knowledge_suggestions: list[dict[str, str]] = []
    seen_questions: set[str] = set()
    for q in unanswered:
        q_text = str(q.get("text", "")).strip()
        if not q_text or q_text.lower() in seen_questions:
            continue
        team_ans = _find_teammate_answer(str(q.get("ts") or ""))
        # No teammate answer on the call -> nothing to learn. Never store a placeholder.
        if team_ans is None or not _usable_answer(team_ans[1]):
            continue
        teammate, real_answer = team_ans
        seen_questions.add(q_text.lower())
        knowledge_suggestions.append(
            {"q": q_text, "a": real_answer, "source_quote": f"{teammate}: {real_answer}"}
        )

    if state.handoffs and not knowledge_suggestions:
        # Escalated question (request_human): learn from the teammate's reply after the handoff
        first_h = state.handoffs[0]
        team_ans = _find_teammate_answer(str(first_h.get("ts") or ""))
        if team_ans is not None and _usable_answer(team_ans[1]):
            teammate, real_answer = team_ans
            knowledge_suggestions.append(
                {
                    "q": str(first_h.get("reason", "Specialist handoff question")),
                    "a": real_answer,
                    "source_quote": f"{teammate}: {real_answer}",
                }
            )

    # Readable page names, never tool or feature ids ("view_leads"), in anything people read.
    names_by_id = {
        str(f.get("id")): str(f.get("name") or "").strip()
        for f in product_map.get("features") or []
        if isinstance(f, dict)
    }
    shown_names: list[str] = []
    for f in features:
        name = names_by_id.get(f) or f.replace("_", " ").strip().capitalize()
        if name and name not in shown_names:
            shown_names.append(name)
    shown_summary = ", ".join(shown_names) if shown_names else "initial discovery"
    user_turns = sum(1 for t in state.transcript if t.get("role") == "prospect")
    agent_turns = sum(1 for t in state.transcript if t.get("role") in {"metamate", "ava"})
    team_turns = sum(1 for t in state.transcript if t.get("role") == "team")
    interpreter_turns = [t for t in state.transcript if t.get("role") == "interpreter"]
    translated_turns_count = len(interpreter_turns)
    interpreter_langs: list[str] = []
    for t in interpreter_turns:
        for code in (t.get("source_lang"), t.get("lang")):
            if isinstance(code, str) and code and code not in interpreter_langs:
                interpreter_langs.append(code)
    interp_latencies = [
        float(t["latency_ms"])
        for t in interpreter_turns
        if isinstance(t.get("latency_ms"), (int, float)) and float(t["latency_ms"]) >= 0
    ]
    avg_interp_latency_ms = (
        round(sum(interp_latencies) / len(interp_latencies), 1) if interp_latencies else 0.0
    )
    interpreter_summary = {
        "enabled": bool(state.interpreter_mode or translated_turns_count > 0),
        "translated_turns": translated_turns_count,
        "languages": interpreter_langs,
        "avg_translation_latency_ms": avg_interp_latency_ms,
        "human_commitments": list(state.human_commitments),
    }
    key_topics: list[str] = []
    for name in shown_names:
        key_topics.append(f"Demonstrated {name}")
    for q in questions[:5]:
        q_txt = str(q.get("text", "")).strip()
        if q_txt:
            key_topics.append(f"Question: {q_txt[:110]}")
    if not key_topics:
        key_topics = ["Product overview & live discovery conversation"]

    action_items: list[str] = []
    if state.next_step:
        action_items.append(
            f"Follow up on {state.next_step.get('type', 'next step')} ({state.next_step.get('when', 'Pending')}) — Owner: {owner_name}"
        )
    for h in state.handoffs:
        action_items.append(
            f"Specialist {h.get('person', owner_name)} ({h.get('role', 'sales')}) follow-up: {h.get('reason', '')}"
        )
    for c in state.human_commitments:
        action_items.append(
            f"Human commitment by {c.get('person', owner_name)}: {c.get('text', '')}"
        )
    if not action_items:
        action_items.append(f"Send tailored summary & proposal for {company}")

    baseline: dict[str, Any] = {
        "summary": (
            f"Live interactive demo for {company} in {state.language}. "
            f"Covered {shown_summary} (intent score {state.intent_score}/100). "
            + (
                f"Handed off to {owner_name} for specialist follow-up."
                if state.handoffs
                else "Handled end-to-end by AI demo specialists."
            )
        ),
        "key_topics": key_topics,
        "action_items": action_items,
        "speaker_stats": {
            "user_turns": user_turns,
            "agent_turns": agent_turns,
            "team_turns": team_turns,
            "interpreter_turns": translated_turns_count,
            "total_turns": len(state.transcript),
        },
        "interpreter": interpreter_summary,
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
        "next_step": state.next_step,
        "owner": owner_name if state.owner or state.handoffs or state.next_step else "Unassigned",
        "follow_up_email": (
            f"Hi {prospect_name},\n\nThank you for exploring {product_map.get('product', 'Orbit CRM')} "
            f"with us today. We covered {shown_summary} tailored to {company}.\n\n"
            + (
                f"Your dedicated owner {owner_name} will follow up on your next step."
                if state.next_step or state.handoffs
                else "Reply to this note whenever you are ready to schedule a walkthrough with our team."
            )
            + f"\n\nBest regards,\nMetaMate & {product_map.get('product', 'Orbit CRM')} Team"
        ),
        "knowledge_suggestions": knowledge_suggestions,
    }

    providers = router.config.available_llm_providers()
    if providers and providers[0] != "mock" and state.transcript:
        try:
            transcript_excerpt = "\n".join(
                f"{t['speaker']}: {t['text']}" for t in state.transcript[-24:]
            )
            prompt = (
                "Summarize this completed sales demo call into valid JSON with keys: "
                "summary (str, 2-3 clear sentences covering everything spoken), "
                "key_topics (array of 3-5 concise strings), "
                "action_items (array of 2-4 concise strings), "
                "follow_up_email (str). Keep all facts strictly grounded in transcript."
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
                if isinstance(parsed.get("key_topics"), list) and parsed["key_topics"]:
                    baseline["key_topics"] = [str(x) for x in parsed["key_topics"][:6]]
                if isinstance(parsed.get("action_items"), list) and parsed["action_items"]:
                    baseline["action_items"] = [str(x) for x in parsed["action_items"][:6]]
                if parsed.get("follow_up_email"):
                    baseline["follow_up_email"] = str(parsed["follow_up_email"])
        except Exception as exc:
            logger.debug("Analyst smart enrichment skipped (%s)", type(exc).__name__)

    return baseline
