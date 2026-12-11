"""Tool schemas and execution engine shared by MetaMate, Ava, and the WebSocket bridge."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..browser.controller import BrowserController
from ..config import AgentConfig, get_agent_config
from ..state import CallState, EventBus
from .handoff import (
    build_slack_card,
    check_free_busy_and_maybe_book_async,
    make_team_invite_code,
    select_team_member,
    send_slack_notification,
)
from .knowledge import answer_from_knowledge, find_feature

logger = logging.getLogger(__name__)


class ShowFeatureArgs(BaseModel):
    feature_id: str = Field(description="Feature ID from product map")


class FreeformActionArgs(BaseModel):
    goal: str = Field(description="Goal to perform on the current screen")


class AnswerKnowledgeArgs(BaseModel):
    question: str = Field(description="Prospect question to look up in approved facts")


class UpdateProspectArgs(BaseModel):
    name: str | None = None
    company: str | None = None
    role: str | None = None
    industry: str | None = None
    team_size: int | None = None
    email: str | None = None
    recording_consent: bool | None = None
    budget: str | None = None
    authority: str | None = None
    need: str | None = None
    timeline: str | None = None


class ShowRoiArgs(BaseModel):
    team_size: int = Field(ge=1, le=5000, default=10)
    hours_saved_per_week: float = Field(ge=0.5, le=40.0, default=4.0)
    leads_per_month: int | None = Field(default=None, ge=1, le=50000)
    cold_lead_pct: float = Field(default=20.0, ge=0.0, le=100.0)
    avg_deal_value_ngn: int = Field(default=250000, ge=1000, le=100000000)


class RequestHumanArgs(BaseModel):
    role: Literal["sales", "ba", "account_manager", "product", "operations"] = "sales"
    reason: str = Field(min_length=3)


class SetLanguageArgs(BaseModel):
    code: str = Field(
        description="Language code: en-IN (Indian English, default), en-NG, pcm, yo, ha, ig, or hi"
    )


class SecureNextStepArgs(BaseModel):
    type: Literal["meeting", "trial", "proposal"] = "meeting"
    details: str = ""


TOOL_SCHEMAS: dict[str, type[BaseModel]] = {
    "show_feature": ShowFeatureArgs,
    "freeform_action": FreeformActionArgs,
    "answer_from_knowledge": AnswerKnowledgeArgs,
    "update_prospect": UpdateProspectArgs,
    "show_roi": ShowRoiArgs,
    "request_human": RequestHumanArgs,
    "set_language": SetLanguageArgs,
    "secure_next_step": SecureNextStepArgs,
}


def openai_tool_definitions(*, include_transfer_to_ava: bool = True) -> list[dict[str, Any]]:
    """Compact OpenAI-compatible function tool schemas (small for Groq free-tier token limits)."""

    def _schema(name: str, desc: str, model: type[BaseModel] | None = None) -> dict[str, Any]:
        params = model.model_json_schema() if model else {"type": "object", "properties": {}}
        return {
            "type": "function",
            "function": {"name": name, "description": desc, "parameters": params},
        }

    defs = [
        _schema("show_feature", "Navigate live product to demo a feature_id", ShowFeatureArgs),
        _schema(
            "freeform_action",
            "Dynamically inspect live DOM & execute any multi-step safe UI workflow, click, highlight, filter, or form fill",
            FreeformActionArgs,
        ),
        _schema(
            "answer_from_knowledge", "Look up approved FAQ or product facts", AnswerKnowledgeArgs
        ),
        _schema("update_prospect", "Save prospect profile and BANT fields", UpdateProspectArgs),
        _schema("show_roi", "Display estimated ROI overlay in Naira on screen", ShowRoiArgs),
        _schema("request_human", "Bring a human specialist onto this call", RequestHumanArgs),
        _schema(
            "set_language",
            "Switch STT/TTS/reply language (en-IN default, en-NG, pcm, yo, ha, ig, hi)",
            SetLanguageArgs,
        ),
        _schema(
            "secure_next_step",
            "Log booked meeting, trial, or proposal next step",
            SecureNextStepArgs,
        ),
        _schema("end_call", "Wrap up the call and generate analytics report"),
    ]
    if include_transfer_to_ava:
        defs.append(
            _schema("transfer_to_ava", "Transfer speaking turn to Ava for plans/pricing/closing")
        )
    else:
        defs.append(
            _schema("transfer_to_metamate", "Return speaking turn to MetaMate for product demo")
        )
    return defs


class DemoToolExecutor:
    """Executes tool calls consistently across LiveKit Agents and WebSocket room bridge."""

    def __init__(
        self,
        *,
        state: CallState,
        bus: EventBus,
        product_map: dict[str, Any],
        browser: BrowserController | None = None,
        team_members: list[dict[str, Any]] | None = None,
        routing_rules: list[dict[str, Any]] | None = None,
        config: AgentConfig | None = None,
        llm_router: Any = None,
    ) -> None:
        self.state = state
        self.bus = bus
        self.product_map = product_map
        self.browser = browser
        self.team_members = team_members or []
        self.routing_rules = routing_rules or []
        self.config = config or get_agent_config()
        self.llm_router = llm_router
        self._narration_hook: Any = None
        self._step_speak_hook: Any = None
        self._cancel_check: Any = None

    def set_narration_hook(self, hook: Any | None) -> None:
        """Register an optional per-turn async callback for synced UI-plan narration."""
        self._narration_hook = hook

    def set_step_hooks(
        self, *, on_step_speak: Any | None = None, is_cancelled: Any | None = None
    ) -> None:
        """Register step-by-step voice narration + cancellation hooks for synchronized multi-step demos."""
        self._step_speak_hook = on_step_speak
        self._cancel_check = is_cancelled

    async def execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Dispatch tool call, emit brain-view events, and update CallState."""
        await self.bus.emit("tool.called", {"tool": name, "args": args})

        if name == "show_feature":
            return await self._show_feature(str(args.get("feature_id", "")))
        if name == "freeform_action":
            return await self._freeform_action(str(args.get("goal", "")))
        if name == "answer_from_knowledge":
            return self._answer_knowledge(str(args.get("question", "")))
        if name == "update_prospect":
            return await self._update_prospect(args)
        if name == "show_roi":
            raw_leads = args.get("leads_per_month")
            return await self._show_roi(
                int(args.get("team_size", 10)),
                float(args.get("hours_saved_per_week", 4.0)),
                leads_per_month=int(raw_leads) if raw_leads is not None else None,
                cold_lead_pct=float(args.get("cold_lead_pct", 20.0)),
                avg_deal_value_ngn=int(args.get("avg_deal_value_ngn", 250000)),
            )
        if name == "transfer_to_ava":
            self.state.active_agent = "ava"
            await self.bus.emit("agent.switched", {"agent": "ava", "color": "teal"})
            return {"ok": True, "active_agent": "ava"}
        if name == "transfer_to_metamate":
            self.state.active_agent = "metamate"
            await self.bus.emit("agent.switched", {"agent": "metamate", "color": "violet"})
            return {"ok": True, "active_agent": "metamate"}
        if name == "request_human":
            return await self._request_human(
                str(args.get("role", "sales")),
                str(args.get("reason", "Human assistance requested")),
            )
        if name == "set_language":
            return await self._set_language(str(args.get("code", "en-IN")))
        if name == "secure_next_step":
            return await self._secure_next_step(
                str(args.get("type", "meeting")),
                str(args.get("details", "")),
            )
        if name == "end_call":
            await self.bus.emit("call.ending", {"call_id": self.state.call_id})
            return {"ok": True, "ended": True}

        return {"ok": False, "error": f"Unknown tool: {name}"}

    async def _show_feature(self, feature_id: str) -> dict[str, Any]:
        feat = find_feature(self.product_map, feature_id)
        if feat is None:
            return {"ok": False, "error": f"Feature '{feature_id}' not found in product map"}

        accent = "#14B8A6" if self.state.active_agent == "ava" else "#9147FF"

        async def _on_step(step_info: dict[str, Any]) -> None:
            await self.bus.emit("skill.step", {"feature_id": feat["id"], **step_info})

        if self.browser is not None:
            result = await self.browser.show_feature(
                feat,
                accent_hex=accent,
                on_step=_on_step,
                on_step_speak=self._step_speak_hook,
                is_cancelled=self._cancel_check,
            )
            if result.blocked:
                await self.bus.emit(
                    "guardrail.blocked",
                    {"feature_id": feat["id"], "reason": result.message},
                )
                return result.model_dump()
            if result.current_page:
                self.state.current_page = result.current_page
            if feat["id"] not in self.state.features_shown:
                self.state.features_shown.append(str(feat["id"]))
            await self.bus.emit(
                "skill.executed",
                {
                    "feature_id": feat["id"],
                    "name": feat.get("name"),
                    "page": self.state.current_page,
                    "verified": result.success,
                },
            )
            return result.model_dump()

        # Headless fallback when no browser is attached (e.g. unit tests)
        self.state.current_page = str(feat.get("page", self.state.current_page))
        if feat["id"] not in self.state.features_shown:
            self.state.features_shown.append(str(feat["id"]))
        await self.bus.emit(
            "skill.executed",
            {
                "feature_id": feat["id"],
                "name": feat.get("name"),
                "page": self.state.current_page,
                "verified": True,
            },
        )
        return {"success": True, "feature_id": feat["id"], "current_page": self.state.current_page}

    async def _freeform_action(self, goal: str) -> dict[str, Any]:
        if self.browser is not None:
            accent = "#14B8A6" if self.state.active_agent == "ava" else "#9147FF"

            async def _on_step(step_info: dict[str, Any]) -> None:
                await self.bus.emit("skill.step", {"feature_id": "dynamic_ui", **step_info})

            res = await self.browser.freeform_action(
                goal,
                accent_hex=accent,
                known_pages=list(self.product_map.get("pages") or []),
                llm_router=self.llm_router,
                on_step=_on_step,
                on_narration=self._narration_hook,
                on_step_speak=self._step_speak_hook,
                is_cancelled=self._cancel_check,
            )
            if res.blocked:
                await self.bus.emit("guardrail.blocked", {"goal": goal, "reason": res.message})
            elif res.success:
                if res.current_page:
                    self.state.current_page = res.current_page
                await self.bus.emit(
                    "skill.executed",
                    {
                        "feature_id": "freeform",
                        "name": res.message,
                        "page": self.state.current_page,
                        "verified": True,
                    },
                )
            return res.model_dump()
        from ..browser.guardrail import check_action_allowed

        guard = check_action_allowed(goal, safe=False)
        if not guard.allowed:
            await self.bus.emit("guardrail.blocked", {"goal": goal, "reason": guard.reason})
            return {"success": False, "blocked": True, "message": guard.reason}
        return {"success": True, "message": f"Executed safe action for: {goal}"}

    def _answer_knowledge(self, question: str) -> dict[str, Any]:
        ans = answer_from_knowledge(self.product_map, question)
        self.state.questions.append(
            {
                "ts": datetime.now(UTC).isoformat(),
                "text": question,
                "answered_by": self.state.active_agent if ans["found"] else "human_needed",
            }
        )
        if not ans["found"]:
            self.state.unsure_count += 1
        return ans

    async def _update_prospect(self, fields: dict[str, Any]) -> dict[str, Any]:
        for k in ("name", "company", "role", "industry", "team_size", "email"):
            if fields.get(k) is not None:
                self.state.prospect[k] = fields[k]
        for k in ("budget", "authority", "need", "timeline"):
            if fields.get(k) is not None:
                self.state.bant[k] = fields[k]
        if fields.get("recording_consent") is not None:
            self.state.recording_consent = bool(fields["recording_consent"])
        await self.bus.emit(
            "prospect.updated",
            {
                "prospect": self.state.prospect,
                "bant": self.state.bant,
                "recording_consent": self.state.recording_consent,
            },
        )
        return {"ok": True}

    async def _show_roi(
        self,
        team_size: int,
        hours_saved_per_week: float,
        *,
        leads_per_month: int | None = None,
        cold_lead_pct: float = 20.0,
        avg_deal_value_ngn: int = 250000,
    ) -> dict[str, Any]:
        hourly_ngn = 5000  # Illustrative operational cost benchmark in Lagos
        weekly_hours = round(team_size * hours_saved_per_week, 1)
        time_savings_ngn = int(weekly_hours * 4 * hourly_ngn)

        effective_leads = leads_per_month or max(40, team_size * 10)
        # Estimate conservative 25% recovery of leads going cold after hours / slow follow-up
        revenue_leaking_ngn = int(
            effective_leads * (cold_lead_pct / 100.0) * 0.25 * avg_deal_value_ngn
        )
        total_monthly_value_ngn = time_savings_ngn + revenue_leaking_ngn

        plans = list(self.product_map.get("plans") or [])
        target_plan = (
            plans[1] if (len(plans) > 1 and team_size >= 8) else (plans[0] if plans else {})
        )
        unit_price = 95000 if team_size >= 8 else 45000
        price_match = re.search(r"[\d,]+", str(target_plan.get("public_price", "")))
        if price_match:
            digits = price_match.group(0).replace(",", "")
            if digits.isdigit():
                unit_price = int(digits)
        plan_name = str(target_plan.get("name") or ("Growth" if team_size >= 8 else "Starter"))
        plan_cost_ngn = team_size * unit_price
        net_monthly_value_ngn = total_monthly_value_ngn - plan_cost_ngn
        payback_days = (
            max(1, round((plan_cost_ngn / total_monthly_value_ngn) * 30))
            if total_monthly_value_ngn > 0
            else 0
        )

        payload = {
            "team_size": team_size,
            "hours_saved_per_week": hours_saved_per_week,
            "total_weekly_hours_saved": weekly_hours,
            "leads_per_month": effective_leads,
            "cold_lead_pct": cold_lead_pct,
            "avg_deal_value_ngn": avg_deal_value_ngn,
            "revenue_leaking_ngn": revenue_leaking_ngn,
            "time_savings_ngn": time_savings_ngn,
            "plan_name": plan_name,
            "payback_days": payback_days,
            "currency": self.config.default_currency,
            "estimated_monthly_value_ngn": total_monthly_value_ngn,
            "estimated_plan_cost_ngn": plan_cost_ngn,
            "estimated_net_monthly_ngn": net_monthly_value_ngn,
            "note": (
                f"Estimate only — combines {hours_saved_per_week}h/rep/wk at ₦5,000/hr plus "
                f"25% recovery on ~{effective_leads} leads/mo ({cold_lead_pct:.0f}% cold at "
                f"₦{avg_deal_value_ngn:,}/deal)."
            ),
        }
        await self.bus.emit("roi.overlay", payload)
        return payload

    async def _request_human(self, role: str, reason: str) -> dict[str, Any]:
        member = select_team_member(role, self.team_members, self.routing_rules)
        cal_result = await check_free_busy_and_maybe_book_async(
            member=member,
            prospect_email=str(self.state.prospect.get("email", "")),
            reason=reason,
            config=self.config,
        )
        invite_code = self.state.team_invite_code or make_team_invite_code(
            self.state.call_id, self.config
        )
        self.state.team_invite_code = invite_code
        join_url = (
            f"{self.config.web_url.rstrip('/')}/call/{self.state.call_id}"
            f"?role=team&member={member.get('name', 'Team')}&code={invite_code}"
        )
        card = build_slack_card(
            call_id=self.state.call_id,
            member=member,
            prospect=self.state.prospect,
            features_shown=self.state.features_shown,
            reason=reason,
            intent_score=self.state.intent_score,
            join_url=join_url,
        )
        slack_res = await send_slack_notification(card, config=self.config)

        status = (
            "notified"
            if cal_result["is_free_now"]
            else ("scheduled" if cal_result.get("booked_slot") else "calendar_unavailable")
        )
        handoff_entry = {
            "role": member.get("role", role),
            "team_member_id": member.get("id"),
            "person": member.get("name", "Amaka Okafor"),
            "reason": reason,
            "status": status,
            "calendar_slot": cal_result.get("booked_slot"),
            "slack_card": slack_res.get("payload"),
            "ts": datetime.now(UTC).isoformat(),
        }
        self.state.handoffs.append(handoff_entry)
        self.state.owner = {
            "id": member.get("id"),
            "name": member.get("name"),
            "role": member.get("role", role),
            "email": member.get("email"),
        }
        await self.bus.emit("handoff.requested", handoff_entry)
        return handoff_entry

    async def _set_language(self, code: str) -> dict[str, Any]:
        norm = code.strip()
        labels = {
            "en-NG": "Nigerian English",
            "en-IN": "Indian English",
            "pcm": "Nigerian Pidgin",
            "yo": "Yorùbá",
            "ha": "Hausa",
            "ig": "Igbo",
            "hi": "Hindi",
        }
        self.state.language = norm
        self.state.prospect["language"] = norm
        payload = {"code": norm, "label": labels.get(norm, norm)}
        await self.bus.emit("language.switched", payload)
        return payload

    async def _secure_next_step(self, step_type: str, details: str) -> dict[str, Any]:
        owner = self.state.owner or select_team_member(
            "sales", self.team_members, self.routing_rules
        )
        owner_name = owner.get("name", "Amaka Okafor")
        clean_details = details.strip()
        booked_slot = next(
            (
                h.get("calendar_slot")
                for h in reversed(self.state.handoffs)
                if h.get("calendar_slot")
            ),
            None,
        )
        when_label = (
            booked_slot or (clean_details if clean_details else "Pending owner confirmation")
            if step_type == "meeting"
            else "Immediate follow-up"
        )
        next_step = {
            "type": step_type,
            "details": clean_details,
            "when": when_label,
            "owner": owner_name,
        }
        self.state.next_step = next_step
        self.state.intent_score = min(100, self.state.intent_score + 10)
        await self.bus.emit("next_step.secured", next_step)
        return next_step
