"""Tool schemas and execution engine shared by MetaMate, Ava, and the WebSocket bridge."""

from __future__ import annotations

import ipaddress
import logging
import re
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal, cast
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator

from ..browser.controller import BrowserController
from ..browser.scroll import ScrollDirection
from ..config import AgentConfig, get_agent_config
from ..crawler.build_map import build_product_map_from_crawl, enrich_product_map_descriptions
from ..crawler.crawl import crawl_product
from ..demo_progress import normalize_line
from ..speech.language_router import LANGUAGE_LABELS, normalize_voice_gender
from ..state import CallState, EventBus
from .handoff import (
    build_slack_card,
    build_teams_card,
    check_team_calendars_and_route_async,
    make_team_invite_code,
    select_team_member,
    send_email_notification,
    send_slack_notification,
    send_teams_notification,
)
from .knowledge import answer_from_knowledge, find_feature
from .scheduling import (
    SEARCH_DAYS,
    InMemoryMeetingStore,
    MeetingStore,
    SlotTakenError,
    collect_busy,
    compute_open_slots,
    format_slot_label,
    members_for_role,
    parse_day,
    resolve_requested_slot,
    roster_for,
    within_roster,
)
from .self_demo import SELF_DEMO_RE, is_metamate_url, metamate_product_map

logger = logging.getLogger(__name__)


class StartGuidedTourArgs(BaseModel):
    from_start: bool = Field(
        default=False,
        description="true when the user asks to see the demo again from the beginning",
    )


class ShowFeatureArgs(BaseModel):
    feature_id: str = Field(description="Feature ID from product map")
    walk: bool = Field(
        default=False,
        description=(
            "Website pages only: true to scroll through and explain every section of the page "
            "top to bottom; false just opens it so you can answer the question yourself"
        ),
    )


class ScrollPageArgs(BaseModel):
    direction: Literal["down", "up", "top", "bottom"] = Field(
        default="down",
        description="down/up: one screen; top/bottom: glide to the end (stops when told)",
    )
    section: str = Field(
        default="",
        description="Optional section heading on the current page to scroll to, e.g. 'Pricing'",
    )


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
    role: Literal["sales", "marketing", "ba", "account_manager", "product", "operations"] = "sales"
    reason: str = Field(min_length=3)


# Languages the call can actually run in (STT/TTS/reply). Anything else is rejected.
SUPPORTED_LANGUAGE_CODES: tuple[str, ...] = ("en-IN", "en-NG", "pcm", "yo", "ha", "ig", "hi")
_ENGLISH_CODES = ("en-IN", "en-NG")
_LANGUAGE_ALIASES: dict[str, str] = {
    "en-in": "en-IN",
    "indian english": "en-IN",
    "en-ng": "en-NG",
    "nigerian english": "en-NG",
    "pcm": "pcm",
    "pidgin": "pcm",
    "nigerian pidgin": "pcm",
    "naija": "pcm",
    "yo": "yo",
    "yoruba": "yo",
    "yorùbá": "yo",
    "ha": "ha",
    "hausa": "ha",
    "ig": "ig",
    "igbo": "ig",
    "hi": "hi",
    "hindi": "hi",
}


def normalize_language_code(code: str, current: str | None = None) -> str | None:
    """Map "hi-IN", "Hindi", "Yoruba", "en-NG"... to a supported code; None if unsupported.

    A bare "en"/"English" (or another English region) keeps the current English variant.
    """
    raw = " ".join(str(code or "").strip().lower().replace("_", "-").split())
    if not raw:
        return None
    if raw in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[raw]
    base = raw.split("-", 1)[0]
    if base in {"en", "eng", "english"}:
        return current if current in _ENGLISH_CODES else "en-IN"
    if base in {"pcm", "yo", "ha", "ig", "hi"}:  # e.g. "hi-IN", "yo-NG"
        return base
    return None


class SetLanguageArgs(BaseModel):
    code: str = Field(
        description="Language code: en-IN (Indian English, default), en-NG, pcm, yo, ha, ig, or hi"
    )

    @field_validator("code")
    @classmethod
    def _supported_code(cls, value: str) -> str:
        norm = normalize_language_code(value)
        if norm is None:
            raise ValueError(
                f"unsupported language {value!r}; use one of {', '.join(SUPPORTED_LANGUAGE_CODES)}"
            )
        return norm


class SetVoiceArgs(BaseModel):
    gender: Literal["female", "male"] = Field(
        description="Requested speaking voice gender: 'female' or 'male'"
    )


class ExploreWebsiteArgs(BaseModel):
    url: str = Field(
        description="Domain or URL to open, study, and demo live (e.g. https://munchitnigeria.ng or munchitnigeria.ng)"
    )


class SecureNextStepArgs(BaseModel):
    type: Literal["meeting", "trial", "proposal"] = "meeting"
    details: str = ""


_TEAM_ROLES = Literal["sales", "marketing", "ba", "account_manager", "product", "operations"]


class CheckAvailabilityArgs(BaseModel):
    role: _TEAM_ROLES = "sales"
    day: str = Field(
        default="",
        description="Day the prospect asked for: today, tomorrow, thursday, 18 dec, 2026-12-18; empty = next 7 days",
    )
    time_of_day: Literal["any", "morning", "afternoon", "evening"] = "any"
    duration_minutes: int = Field(default=30, ge=15, le=120)


class ScheduleCallArgs(BaseModel):
    slot: str = Field(
        description="The prospect's choice: an offered slot id (S1, S2...), 'option 2', or a day and time like 'thursday 3pm'"
    )
    role: _TEAM_ROLES = "sales"
    email: str = Field(
        default="", description="Prospect email for the invite, if they just said it"
    )
    name: str = ""
    topic: str = ""
    duration_minutes: int = Field(default=30, ge=15, le=120)


TOOL_SCHEMAS: dict[str, type[BaseModel]] = {
    "show_feature": ShowFeatureArgs,
    "scroll_page": ScrollPageArgs,
    "freeform_action": FreeformActionArgs,
    "explore_website": ExploreWebsiteArgs,
    "answer_from_knowledge": AnswerKnowledgeArgs,
    "update_prospect": UpdateProspectArgs,
    "show_roi": ShowRoiArgs,
    "request_human": RequestHumanArgs,
    "set_language": SetLanguageArgs,
    "set_voice": SetVoiceArgs,
    "secure_next_step": SecureNextStepArgs,
    "check_availability": CheckAvailabilityArgs,
    "schedule_call": ScheduleCallArgs,
}


def openai_tool_definitions(
    *, include_transfer_to_ava: bool = True, tour_controls: bool = True
) -> list[dict[str, Any]]:
    """Compact OpenAI-compatible function tool schemas (small for Groq free-tier token limits).

    ``tour_controls`` adds holding the tour and starting it over, which only mean something once
    the tour has begun: before that the model gets the shorter list.
    """

    def _schema(name: str, desc: str, model: type[BaseModel] | None = None) -> dict[str, Any]:
        params = model.model_json_schema() if model else {"type": "object", "properties": {}}
        return {
            "type": "function",
            "function": {"name": name, "description": desc, "parameters": params},
        }

    defs = [
        _schema("show_feature", "Navigate live product to demo a feature_id", ShowFeatureArgs),
        _schema(
            "scroll_page",
            "Scroll the current page only (down/up a screen, top/bottom, or to a section); "
            "changes nothing on the page",
            ScrollPageArgs,
        ),
        _schema(
            "close_dialog",
            "Close the open form, modal or pop-up on screen (Cancel / Escape, nothing saved)",
        ),
        _schema(
            "freeform_action",
            "Dynamically inspect live DOM & execute any multi-step safe UI workflow, click, highlight, filter, or form fill",
            FreeformActionArgs,
        ),
        _schema(
            "explore_website",
            "Open and learn ANY website URL or domain live on screen (e.g. munchitnigeria.ng)",
            ExploreWebsiteArgs,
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
            "set_voice",
            "Switch agent speaking voice gender between 'female' and 'male'",
            SetVoiceArgs,
        ),
        _schema(
            "secure_next_step",
            "Log a trial or proposal next step (use schedule_call to book a meeting)",
            SecureNextStepArgs,
        ),
        _schema(
            "check_availability",
            "Find open meeting times on the team roster + calendars when the prospect wants to schedule a call",
            CheckAvailabilityArgs,
        ),
        _schema(
            "schedule_call",
            "Book the meeting slot the prospect picked and email the invite",
            ScheduleCallArgs,
        ),
        _schema("end_call", "Wrap up the call and generate analytics report"),
    ]
    if tour_controls:
        defs.insert(
            len(defs) - 1,
            _schema(
                "explain_only_on_request",
                "Hold the guided tour and stop explaining pages unasked, until the user asks to "
                "resume the demo; call when the user says, in any words or language, that they "
                "don't want to be walked through the product, only want what they ask about "
                "explained, or want the demo paused or held",
            ),
        )
    if include_transfer_to_ava:
        defs.append(
            _schema("transfer_to_ava", "Transfer speaking turn to Ava for plans/pricing/closing")
        )
        defs.append(
            _schema(
                "start_guided_tour",
                "Start (or resume) the step-by-step guided tour that opens and explains every "
                "product page in order; call when the user agrees to the walkthrough or asks for "
                "a full demo, in any words or language",
                StartGuidedTourArgs if tour_controls else None,
            )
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
        meeting_store: MeetingStore | None = None,
    ) -> None:
        self.state = state
        self.bus = bus
        self.product_map = product_map
        self._initial_product_map = dict(product_map)
        self.browser = browser
        self.team_members = team_members or []
        self.routing_rules = routing_rules or []
        self.config = config or get_agent_config()
        self.llm_router = llm_router
        # Booked meetings: the API injects its database store; memory is the safe default.
        self.meeting_store: MeetingStore = meeting_store or InMemoryMeetingStore()
        self._narration_hook: Any = None
        self._step_speak_hook: Any = None
        self._cancel_check: Any = None
        self._product_map_hook: Any = None

    def set_product_map_hook(self, hook: Any | None) -> None:
        """Notify session whenever explore_website swaps the active product map live."""
        self._product_map_hook = hook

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
            return await self._show_feature(str(args.get("feature_id", "")), args)
        if name == "scroll_page":
            return await self._scroll_page(
                str(args.get("direction") or "down"), str(args.get("section") or "")
            )
        if name == "close_dialog":
            return await self._close_dialog()
        if name == "freeform_action":
            return await self._freeform_action(str(args.get("goal", "")))
        if name == "explore_website":
            return await self._explore_website(str(args.get("url", "")))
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
            await self._leave_human_mode()
            self.state.active_agent = "ava"
            await self.bus.emit("agent.switched", {"agent": "ava", "color": "teal"})
            return {"ok": True, "active_agent": "ava"}
        if name == "transfer_to_metamate":
            await self._leave_human_mode()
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
        if name == "set_voice":
            return await self._set_voice(str(args.get("gender", "female")))
        if name == "secure_next_step":
            return await self._secure_next_step(
                str(args.get("type", "meeting")),
                str(args.get("details", "")),
            )
        if name == "check_availability":
            return await self._check_availability(
                role=str(args.get("role") or "sales"),
                day=str(args.get("day") or ""),
                time_of_day=str(args.get("time_of_day") or "any"),
                duration_minutes=int(args.get("duration_minutes") or 30),
            )
        if name == "schedule_call":
            return await self._schedule_call(
                slot=str(args.get("slot") or ""),
                role=str(args.get("role") or self.state.offered_slots_role or "sales"),
                email=str(args.get("email") or ""),
                name=str(args.get("name") or ""),
                topic=str(args.get("topic") or ""),
                duration_minutes=int(args.get("duration_minutes") or 30),
            )
        if name == "end_call":
            await self.bus.emit("call.ending", {"call_id": self.state.call_id})
            return {"ok": True, "ended": True}

        return {"ok": False, "error": f"Unknown tool: {name}"}

    async def _leave_human_mode(self) -> None:
        """An AI agent taking the turn back ends Interpreter Mode (it only runs while a human leads)."""
        if self.state.active_agent == "human" or self.state.interpreter_mode:
            self.state.interpreter_mode = False
            await self.bus.emit(
                "interpreter.toggled",
                {
                    "enabled": False,
                    "prospect_lang": self.state.language,
                    "team_lang": self.state.team_language,
                },
            )

    def feature_steps_for(self, feat: dict[str, Any], args: dict[str, Any]) -> list[dict[str, Any]]:
        """The steps one show_feature call runs.

        A website page's section walk (`point` steps) runs when asked for (the guided tour, or
        ``walk``) or to finish a walk that was cut off, unless the prospect wants explanations
        only on request. Opening a page to answer a question only navigates, so the model's own
        answer is what gets spoken.
        """
        steps = list(feat.get("steps") or [])
        if not feat.get("walk") or args.get("walk"):
            return steps
        earlier = self.state.demo.feature(str(feat.get("id", "")))
        if earlier is not None and earlier.status == "partial" and not self.state.on_request_only:
            return steps
        return [s for s in steps if str(s.get("action")) != "point"]

    async def _show_feature(self, feature_id: str, args: dict[str, Any]) -> dict[str, Any]:
        feat = find_feature(self.product_map, feature_id)
        if feat is None:
            return {"ok": False, "error": f"Feature '{feature_id}' not found in product map"}

        accent = "#14B8A6" if self.state.active_agent == "ava" else "#9147FF"
        fid = str(feat["id"])
        demo = self.state.demo
        earlier = demo.feature(fid)
        actions_already_done = earlier is not None and earlier.actions_finished
        run_steps = self.feature_steps_for(feat, args)  # before start_feature changes the status
        demo.start_feature(fid, name=str(feat.get("name") or fid), page=str(feat.get("page") or ""))
        run_feat = {**feat, "steps": run_steps}
        if actions_already_done:
            # Every click, fill and save already happened (e.g. the lead was saved before the
            # prospect cut in): going back must not repeat them, only return to the page.
            # `point` only scrolls and explains, so unheard sections are still walked.
            nav_steps = [s for s in run_steps if str(s.get("action")) in ("goto", "point")]
            run_feat = {**feat, "steps": nav_steps}

        async def _on_step(step_info: dict[str, Any]) -> None:
            await self.bus.emit("skill.step", {"feature_id": feat["id"], **step_info})

        # Re-opening a feature restores the screen (every action runs again) but only narrates
        # the steps the prospect has not heard yet, so an interrupted walkthrough resumes.
        speak_hook = self._step_speak_hook
        already_heard = demo.heard_lines(fid)
        step_speak: Any = speak_hook
        if speak_hook is not None and already_heard:

            async def _speak_unheard(text: str) -> float:
                if normalize_line(text) in already_heard:
                    return 0.0
                spoken: float = await speak_hook(text)
                return spoken

            step_speak = _speak_unheard

        async def _on_repaired(repair_info: dict[str, Any]) -> None:
            await self.bus.emit(
                "skill.repaired",
                {"feature_id": feat["id"], "name": feat.get("name"), **repair_info},
            )

        if self.browser is not None:
            result = await self.browser.show_feature(
                run_feat,
                accent_hex=accent,
                llm_router=self.llm_router,
                on_step=_on_step,
                on_step_speak=step_speak,
                on_repaired=_on_repaired,
                is_cancelled=self._cancel_check,
            )
            stopped = result.cancelled
            demo.finish_actions(
                fid, completed=actions_already_done or (result.success and not stopped)
            )
            if result.blocked:
                await self.bus.emit(
                    "guardrail.blocked",
                    {"feature_id": feat["id"], "reason": result.message},
                )
                return result.model_dump()
            if result.current_page:
                self.state.current_page = result.current_page
            if result.success and not stopped and fid not in self.state.features_shown:
                self.state.features_shown.append(fid)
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
        demo.finish_actions(fid, completed=True)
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

    async def _scroll_page(self, direction: str, section: str) -> dict[str, Any]:
        """Move the view only: no walkthrough, no clicks, nothing changed on the page."""
        if direction not in ("down", "up", "top", "bottom"):
            direction = "down"
        if self.browser is None:
            result: dict[str, Any] = {
                "ok": True,
                "success": True,
                "message": f"Scrolled {direction}.",
            }
        else:
            result = await self.browser.scroll_page(
                direction=cast(ScrollDirection, direction),
                section=section,
                is_cancelled=self._cancel_check,
            )
        await self.bus.emit(
            "page.scrolled",
            {
                "direction": direction,
                "section": section,
                "scroll_y": result.get("scroll_y"),
                "success": bool(result.get("success")),
                "page": self.state.current_page,
            },
        )
        return result

    async def _close_dialog(self) -> dict[str, Any]:
        """Close the open form or pop-up (Escape / its Cancel button): nothing is saved."""
        if self.browser is None:
            result: dict[str, Any] = {"ok": True, "success": True, "closed": [], "message": "Closed."}
        else:
            accent = "#14B8A6" if self.state.active_agent == "ava" else "#9147FF"
            result = await self.browser.close_dialog(accent_hex=accent)
        await self.bus.emit(
            "dialog.closed",
            {
                "closed": result.get("closed") or [],
                "success": bool(result.get("success")),
                "page": self.state.current_page,
            },
        )
        return result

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
                read_only=self.product_map.get("mode") == "external",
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

    @staticmethod
    def _normalize_external_url(raw: str, orbit_url: str) -> tuple[str, bool, str | None]:
        clean = raw.strip().rstrip(".,!?;:")
        if not clean:
            return "", False, "Please provide a valid website domain or URL."
        if "orbit" in clean.lower() and "." not in clean:
            return orbit_url, True, None
        if not clean.startswith(("http://", "https://")):
            clean = f"https://{clean}"
        parsed = urlparse(clean)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return "", False, f"Invalid URL: {raw}"
        host = (parsed.hostname or "").lower()
        orbit_host = (urlparse(orbit_url).hostname or "").lower()
        if host == orbit_host and parsed.port == urlparse(orbit_url).port:
            return clean, True, None
        if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or "." not in host:
            return "", False, "Internal hosts cannot be browsed as external websites."
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return "", False, "Private network addresses cannot be browsed externally."
        except ValueError:
            pass
        return clean, False, None

    async def _explore_website(self, url: str) -> dict[str, Any]:
        import asyncio as _asyncio

        if is_metamate_url(url, self.config) or (
            "." not in url and "/" not in url and SELF_DEMO_RE.search(url)
        ):
            return await self._open_self_demo(url if is_metamate_url(url, self.config) else "")
        norm_url, is_orbit, err = self._normalize_external_url(url, self.config.demo_app_url)
        if err:
            return {"ok": False, "success": False, "message": err}

        if is_orbit:
            if self._initial_product_map.get("mode") != "external":
                self.product_map = dict(self._initial_product_map)
                if self._product_map_hook is not None:
                    self._product_map_hook(self.product_map)
            if self.browser is not None:
                await self.browser.open_site(
                    norm_url,
                    demo_user=self.config.demo_user,
                    demo_pass=self.config.demo_pass.get_secret_value(),
                )
            self.state.current_page = "/dashboard"
            await self.bus.emit(
                "skill.executed",
                {
                    "feature_id": "explore_website",
                    "name": "Orbit CRM",
                    "page": "/dashboard",
                    "verified": True,
                },
            )
            return {
                "ok": True,
                "success": True,
                "url": norm_url,
                "message": "Switched back to Orbit CRM.",
            }

        domain_label = urlparse(norm_url).netloc.replace("www.", "") or norm_url

        async def _crawl() -> dict[str, Any]:
            try:
                return await crawl_product(norm_url, max_pages=5)
            except Exception as exc:
                logger.warning(
                    "External crawl failed for %s (%s)", domain_label, type(exc).__name__
                )
                return {"root_url": norm_url, "pages": [], "blocked_by_bot": False}

        async def _open() -> dict[str, Any]:
            if self.browser is None:
                return {"ok": False, "blocked_by_bot": False}
            return await self.browser.open_site(norm_url)

        open_res, crawl_data = await _asyncio.gather(_open(), _crawl())
        blocked = bool(open_res.get("blocked_by_bot") or crawl_data.get("blocked_by_bot"))
        built = build_product_map_from_crawl(
            crawl_data,
            product_name=domain_label,
            base_template=None,
        )
        built = await enrich_product_map_descriptions(
            built, llm_router=self.llm_router, curated_ids=set()
        )
        built["blocked_by_bot"] = blocked

        # Preserve curated Orbit map backup inside default or swap active map for external site exploration
        self.product_map = built
        if self._product_map_hook is not None:
            self._product_map_hook(built)

        self.state.current_page = "/"
        self.state.prospect["target_url"] = norm_url
        await self.bus.emit(
            "skill.executed",
            {
                "feature_id": "explore_website",
                "name": domain_label,
                "page": urlparse(str(open_res.get("url") or norm_url)).path or "/",
                "verified": not blocked,
            },
        )
        pages_count = len(built.get("pages") or [])
        facts_sample: list[str] = []
        for wf in (built.get("website_facts") or [])[:2]:
            for f in (wf.get("facts") or [])[:2]:
                facts_sample.append(str(f))
        if blocked:
            msg = (
                f"{domain_label} has automated bot protection enabled, so I can't control its live "
                "browser directly without blocking. Ask me about Orbit CRM or try another public website."
            )
            return {
                "ok": False,
                "success": False,
                "blocked": True,
                "url": norm_url,
                "message": msg,
            }
        facts_blurb = " ".join(facts_sample[:2])[:260]
        msg = (
            f"I've opened {domain_label} on your screen and analyzed {max(1, pages_count)} pages. "
            f"{facts_blurb or built.get('summary', '')}"
        ).strip()
        return {
            "ok": True,
            "success": True,
            "url": norm_url,
            "product": domain_label,
            "pages_count": pages_count,
            "summary": built.get("summary", ""),
            "facts": facts_sample,
            "message": msg,
        }

    async def _open_self_demo(self, url: str) -> dict[str, Any]:
        """MetaMate demoing itself: open its public site with the curated self-demo map."""
        built = metamate_product_map(url, self.config)
        site = str(built["target_url"])
        if self.browser is not None:
            await self.browser.open_site(site)  # public visitor: no credentials are typed
        self.product_map = built
        if self._product_map_hook is not None:
            self._product_map_hook(built)
        self.state.current_page = "/"
        self.state.prospect["target_url"] = site
        await self.bus.emit(
            "skill.executed",
            {"feature_id": "explore_website", "name": "MetaMate", "page": "/", "verified": True},
        )
        return {
            "ok": True,
            "success": True,
            "url": site,
            "product": "MetaMate",
            "message": "I've opened MetaMate's own website on your screen.",
            "summary": built["summary"],
        }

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
        if self.product_map.get("mode") == "external" and not plans:
            return {
                "ok": False,
                "message": (
                    "No published pricing tiers were found on this website to compute an ROI estimate — "
                    "I can highlight their plans page or bring in a specialist."
                ),
            }
        target_plan = (
            plans[1] if (len(plans) > 1 and team_size >= 8) else (plans[0] if plans else {})
        )
        foreign_price = re.search(
            r"[$€£]|\b(?:USD|EUR|GBP|INR)\b|₹", str(target_plan.get("public_price", ""))
        )
        if self.product_map.get("mode") == "external" and foreign_price:
            return {
                "ok": False,
                "message": (
                    "This product's published prices aren't in Naira, so I won't convert them into "
                    "an ROI estimate. I can open their pricing page or bring in a specialist."
                ),
            }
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
        import asyncio as _asyncio

        cal_result = await check_team_calendars_and_route_async(
            role=role,
            team_members=self.team_members,
            routing_rules=self.routing_rules,
            prospect_email=str(self.state.prospect.get("email", "")),
            reason=reason,
            config=self.config,
        )
        member = cal_result["member"]
        checked_candidates = list(cal_result.get("checked_candidates") or [])
        invite_code = self.state.team_invite_code or make_team_invite_code(
            self.state.call_id, self.config
        )
        self.state.team_invite_code = invite_code
        join_url = (
            f"{self.config.web_url.rstrip('/')}/call/{self.state.call_id}"
            f"?role=team&member={quote(str(member.get('name', 'Team')))}&code={invite_code}"
        )
        card = build_slack_card(
            call_id=self.state.call_id,
            member=member,
            prospect=self.state.prospect,
            features_shown=self.state.features_shown,
            reason=reason,
            intent_score=self.state.intent_score,
            join_url=join_url,
            checked_candidates=checked_candidates,
        )
        teams_card = build_teams_card(
            member=member,
            prospect=self.state.prospect,
            features_shown=self.state.features_shown,
            reason=reason,
            intent_score=self.state.intent_score,
            join_url=join_url,
            checked_candidates=checked_candidates,
        )
        slack_res, teams_res, email_res = await _asyncio.gather(
            send_slack_notification(card, config=self.config),
            send_teams_notification(teams_card, config=self.config),
            send_email_notification(
                to_email=str(member.get("email", "")),
                member_name=str(member.get("name", "Specialist")),
                role=str(member.get("role", role)),
                prospect=self.state.prospect,
                reason=reason,
                join_url=join_url,
                config=self.config,
            ),
        )

        # Only a real calendar event counts as booked; a roster/mock slot is just proposed.
        booked_slot = cal_result.get("booked_slot") if cal_result.get("calendar_booked") else None
        proposed_slot = None if booked_slot else cal_result.get("proposed_slot")
        if cal_result["is_free_now"]:
            status = "notified"
        elif booked_slot:
            status = "scheduled"
        elif proposed_slot:
            status = "proposed"
        else:
            status = "calendar_unavailable"
        checked_summary = ", ".join(
            f"{c.get('name')} ({'free' if c.get('available_now') else 'busy'})"
            for c in checked_candidates
        )
        person_name = str(member.get("name", "Amaka Okafor"))
        teams_sent = bool(teams_res.get("delivered"))
        via = " on Microsoft Teams" if teams_sent else ""
        if cal_result["is_free_now"]:
            msg = (
                f"Checked {checked_summary} — {person_name} is free right now, "
                f"so I am alerting them{via} with a link to join our live call now."
                if checked_summary
                else f"Alerting {person_name} ({role}){via} to join our live call now."
            )
        elif booked_slot:
            msg = (
                f"Checked {checked_summary} — everyone on {role} is in meetings right now, "
                f"so I booked {person_name}'s next open slot at {booked_slot} and alerted the team."
            )
        elif proposed_slot:
            # Nothing was booked and no invite was sent: say so honestly.
            busy_note = (
                f"Checked {checked_summary} — everyone on {role} is busy right now. "
                if checked_summary
                else f"{person_name} is busy right now. "
            )
            msg = (
                f"{busy_note}I've alerted {person_name}{via}; {proposed_slot} is a proposed time "
                "that a teammate will confirm with you."
            )
        else:
            # Name only the channels that actually delivered (mock Slack is not "sent").
            channels = ["Team Console"]
            if teams_sent:
                channels.append("Microsoft Teams")
            if slack_res.get("delivered"):
                channels.append("Slack")
            if email_res.get("delivered"):
                channels.append("email")
            msg = f"Alerted {person_name} ({role}) via {', '.join(channels)} to join."

        handoff_entry = {
            "role": member.get("role", role),
            "team_member_id": member.get("id"),
            "person": person_name,
            "reason": reason,
            "status": status,
            "calendar_slot": booked_slot or proposed_slot,
            "calendar_booked": bool(booked_slot),
            "calendar_mode": cal_result.get("calendar_mode", cal_result.get("mode", "mock")),
            "checked_candidates": checked_candidates,
            "email_delivered": bool(email_res.get("delivered")),
            "slack_card": slack_res.get("payload"),
            "teams_delivered": teams_sent,
            "teams_mode": teams_res.get("mode"),
            "message": msg,
            "ts": datetime.now(UTC).isoformat(),
        }
        self.state.handoffs.append(handoff_entry)
        self.state.owner = {
            "id": member.get("id"),
            "name": person_name,
            "role": member.get("role", role),
            "email": member.get("email"),
        }
        await self.bus.emit("handoff.requested", handoff_entry)
        return handoff_entry

    async def _set_language(self, code: str) -> dict[str, Any]:
        norm = normalize_language_code(code, current=self.state.language)
        if norm is None:
            # Unsupported language: keep the current one instead of breaking STT/TTS
            return {
                "ok": False,
                "error": f"Unsupported language: {code.strip()[:40]}",
                "supported": list(SUPPORTED_LANGUAGE_CODES),
                "code": self.state.language,
            }
        self.state.language = norm
        self.state.prospect["language"] = norm
        payload = {"code": norm, "label": LANGUAGE_LABELS.get(norm, norm)}
        await self.bus.emit("language.switched", payload)
        if self.state.active_agent == "human":
            is_english = norm in {"en-IN", "en-NG", "en"}
            if not is_english and not self.state.interpreter_mode:
                self.state.interpreter_mode = True
                await self.bus.emit(
                    "interpreter.started",
                    {
                        "prospect_lang": norm,
                        "team_lang": self.state.team_language,
                        "member_name": str((self.state.owner or {}).get("name") or "Teammate"),
                        "member_role": str((self.state.owner or {}).get("role") or "Sales"),
                    },
                )
            elif is_english and self.state.interpreter_mode:
                self.state.interpreter_mode = False
                await self.bus.emit(
                    "interpreter.toggled",
                    {
                        "enabled": False,
                        "prospect_lang": norm,
                        "team_lang": self.state.team_language,
                    },
                )
        return payload

    async def _set_voice(self, gender: str) -> dict[str, Any]:
        norm = normalize_voice_gender(gender)
        self.state.voice_gender = norm
        self.state.prospect["voice_gender"] = norm
        payload = {
            "gender": norm,
            "label": "Male Voice" if norm == "male" else "Female Voice",
        }
        await self.bus.emit("voice.switched", payload)
        return payload

    async def _secure_next_step(self, step_type: str, details: str) -> dict[str, Any]:
        owner = self.state.owner or select_team_member(
            "sales", self.team_members, self.routing_rules
        )
        owner_name = owner.get("name", "Amaka Okafor")
        clean_details = details.strip()
        # Only a slot with a real calendar event is "booked"; a proposed slot stays unconfirmed.
        booked_slot = next(
            (
                h.get("calendar_slot")
                for h in reversed(self.state.handoffs)
                if h.get("calendar_slot") and h.get("calendar_booked")
            ),
            None,
        )
        proposed_slot = next(
            (
                h.get("calendar_slot")
                for h in reversed(self.state.handoffs)
                if h.get("calendar_slot") and not h.get("calendar_booked")
            ),
            None,
        )
        unbooked_label = (
            clean_details
            or (
                f"Proposed {proposed_slot} (to be confirmed by {owner_name})"
                if proposed_slot
                else ""
            )
            or "Pending owner confirmation"
        )
        when_label = (
            booked_slot or unbooked_label if step_type == "meeting" else "Immediate follow-up"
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

    # ------------------------------------------------------------------
    # Meeting scheduling (roster + Google busy via API key + booked meetings)
    # ------------------------------------------------------------------

    def _schedule_candidates(self, role: str) -> list[dict[str, Any]]:
        """Teammates for a role in routing-priority order (only real roster rows with an id)."""
        return members_for_role(role, self.team_members, self.routing_rules)

    def _display_tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.config.prospect_timezone)
        except Exception:
            return ZoneInfo("UTC")

    async def _search_slots(
        self,
        members: list[dict[str, Any]],
        *,
        day: datetime | None,
        time_of_day: str,
        duration_minutes: int,
    ) -> tuple[list[dict[str, Any]], dict[str, str]]:
        tz = self._display_tz()
        now = datetime.now(UTC)
        if day is not None:
            start, end = day, day + timedelta(days=1)
        else:
            start, end = now, now + timedelta(days=SEARCH_DAYS)
        busy, sources = await collect_busy(
            members, self.meeting_store, start, end, config=self.config
        )
        slots = compute_open_slots(
            members,
            busy,
            now=now,
            window_start=start,
            window_end=end,
            duration_minutes=duration_minutes,
            display_tz=tz,
            default_timezone=self.config.app_timezone,
            time_of_day=time_of_day,
            max_per_day=6 if day is not None else 2,
        )
        return slots, sources

    async def _check_availability(
        self, *, role: str, day: str, time_of_day: str, duration_minutes: int
    ) -> dict[str, Any]:
        role = (
            role
            if role in {"sales", "marketing", "ba", "account_manager", "product", "operations"}
            else "sales"
        )
        members = self._schedule_candidates(role)
        if not members:
            return {
                "ok": False,
                "message": f"There's no one on the {role} roster yet, so I can't offer times. "
                "I'll pass your request to the team instead.",
            }
        tz = self._display_tz()
        today = datetime.now(UTC).astimezone(tz).date()
        wanted = parse_day(day, today=today) if day else None
        day_start = datetime.combine(wanted, time.min, tzinfo=tz) if wanted else None

        slots, sources = await self._search_slots(
            members, day=day_start, time_of_day=time_of_day, duration_minutes=duration_minutes
        )
        note = ""
        if wanted is not None and not slots:
            # Nothing that day: offer the nearest days instead of a dead end.
            slots, sources = await self._search_slots(
                members, day=None, time_of_day=time_of_day, duration_minutes=duration_minutes
            )
            note = f"Nothing is open on {wanted.strftime('%A %d %b')}. "

        self.state.offered_slots = slots
        self.state.offered_slots_role = role
        payload = {
            "role": role,
            "slots": slots,
            "timezone": self.config.prospect_timezone,
            "duration_minutes": duration_minutes,
            "calendar_sources": sources,
        }
        await self.bus.emit("availability.offered", payload)
        if not slots:
            return {
                "ok": False,
                **payload,
                "message": f"{note}I couldn't find an open {duration_minutes}-minute slot with "
                f"our {role} team in the next {SEARCH_DAYS} days. I'll ask a teammate to reach out.",
            }
        spoken = ", ".join(s["label"] for s in slots[:3])
        return {
            "ok": True,
            **payload,
            "message": f"{note}Our {role} team is free at {spoken}. Which works best for you?",
        }

    async def _schedule_call(
        self,
        *,
        slot: str,
        role: str,
        email: str,
        name: str,
        topic: str,
        duration_minutes: int,
    ) -> dict[str, Any]:
        role = (
            role
            if role in {"sales", "marketing", "ba", "account_manager", "product", "operations"}
            else "sales"
        )
        tz = self._display_tz()
        if email.strip():
            self.state.prospect["email"] = email.strip()
        if name.strip() and not self.state.prospect.get("name"):
            self.state.prospect["name"] = name.strip()
        slot = slot.strip() or self.state.pending_meeting_slot
        prospect_email = str(self.state.prospect.get("email") or "").strip()
        if "@" not in prospect_email:
            self.state.pending_meeting_slot = slot
            return {
                "ok": False,
                "needs": "email",
                "message": "Happy to book that. What email address should I send the invite to?",
            }

        members = self._schedule_candidates(role)
        if not members:
            return {
                "ok": False,
                "message": f"There's no one on the {role} roster to book with yet.",
            }

        start, offered = resolve_requested_slot(
            slot, self.state.offered_slots, now=datetime.now(UTC), tz=tz
        )
        if start is None:
            alt = await self._check_availability(
                role=role, day=slot, time_of_day="any", duration_minutes=duration_minutes
            )
            return {
                **alt,
                "ok": False,
                "message": "I couldn't pin down that time. " + str(alt.get("message", "")),
            }
        end = start + timedelta(minutes=duration_minutes)
        if start < datetime.now(UTC) + timedelta(minutes=15):
            return {
                "ok": False,
                "message": "That time has already passed or is too soon. Could you pick a later time?",
            }

        # Re-check right before booking: offered slots can go stale while the prospect decides.
        preferred = list((offered or {}).get("member_ids") or [])
        ordered = sorted(
            members,
            key=lambda m: (
                preferred.index(str(m["id"])) if str(m["id"]) in preferred else len(preferred)
            ),
        )
        busy, _ = await collect_busy(ordered, self.meeting_store, start, end, config=self.config)
        free = [
            m
            for m in ordered
            if within_roster(roster_for(m, self.config.app_timezone), start, end)
            and not any(b_s < end and b_e > start for b_s, b_e in busy.get(str(m["id"]), []))
        ]
        meeting: dict[str, Any] | None = None
        member: dict[str, Any] | None = None
        for cand in free:
            try:
                meeting = await self.meeting_store.create_meeting(
                    {
                        "call_id": self.state.call_id,
                        "team_member_id": str(cand["id"]),
                        "role": role,
                        "start_at": start.astimezone(UTC).isoformat(),
                        "end_at": end.astimezone(UTC).isoformat(),
                        "timezone": self.config.prospect_timezone,
                        "prospect_name": str(self.state.prospect.get("name") or ""),
                        "prospect_email": prospect_email,
                        "prospect_company": str(self.state.prospect.get("company") or ""),
                        "topic": topic.strip()
                        or f"{self.product_map.get('product', 'Product')} follow-up call",
                        "created_by": self.state.active_agent,
                    }
                )
                member = cand
                break
            except SlotTakenError:
                continue

        label = format_slot_label(start, tz)
        if meeting is None or member is None:
            alt = await self._check_availability(
                role=role,
                day=start.astimezone(tz).date().isoformat(),
                time_of_day="any",
                duration_minutes=duration_minutes,
            )
            return {
                **alt,
                "ok": False,
                "message": f"{label} isn't free on the {role} roster. "
                + str(alt.get("message", "")),
            }

        person = str(member.get("name") or "our team")
        invited = bool(meeting.get("invite_delivered"))
        entry = {
            "id": meeting.get("id"),
            "role": role,
            "team_member_id": member.get("id"),
            "person": person,
            "start": start.astimezone(UTC).isoformat(),
            "end": end.astimezone(UTC).isoformat(),
            "label": label,
            "prospect_email": prospect_email,
            "invite_delivered": invited,
        }
        self.state.meetings.append(entry)
        self.state.offered_slots = []
        self.state.pending_meeting_slot = ""
        self.state.owner = {
            "id": member.get("id"),
            "name": person,
            "role": member.get("role", role),
            "email": member.get("email"),
        }
        self.state.next_step = {
            "type": "meeting",
            "details": entry["label"],
            "when": label,
            "owner": person,
            "booked": True,
        }
        self.state.intent_score = min(100, self.state.intent_score + 10)
        await self.bus.emit("meeting.scheduled", entry)
        await self.bus.emit("next_step.secured", self.state.next_step)
        invite_note = (
            f"The calendar invite is on its way to {prospect_email}."
            if invited
            else f"{person} will send the invite to {prospect_email}."
        )
        return {
            "ok": True,
            **entry,
            "message": f"You're booked with {person} from {role} on {label}. {invite_note}",
        }
