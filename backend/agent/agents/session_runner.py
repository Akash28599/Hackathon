"""Unified conversation turn runner shared by WebSocket call room, eval suite, and LiveKit."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from ..browser.controller import BrowserController
from ..config import AgentConfig, get_agent_config
from ..llm import LLMResult, LLMRouter
from ..speech.tts_synthesize import synthesize_speech_b64
from ..state import CallState, EventBus
from ..tools.demo_tools import TOOL_SCHEMAS, DemoToolExecutor, openai_tool_definitions
from ..tools.knowledge import find_feature
from .ava import build_ava_system_prompt
from .coach import CoachSupervisor
from .metamate import build_metamate_system_prompt

logger = logging.getLogger(__name__)


class ConversationSession:
    """Orchestrates one live demo call across MetaMate, Ava, Coach, Browser, and Handoffs."""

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
        llm_router: LLMRouter | None = None,
        enable_tts_audio: bool = True,
    ) -> None:
        self.config = config or get_agent_config()
        self.state = state
        self.bus = bus
        self.product_map = product_map
        self.browser = browser
        self.enable_tts_audio = enable_tts_audio
        self.latest_audio_b64: str | None = None
        self.latest_audio_mime: str = ""
        self.llm = llm_router or LLMRouter(self.config)
        self.coach = CoachSupervisor(self.llm)
        self.executor = DemoToolExecutor(
            state=state,
            bus=bus,
            product_map=product_map,
            browser=browser,
            team_members=team_members,
            routing_rules=routing_rules,
            config=self.config,
        )
        self._has_introduced = False
        self._background_tasks: set[asyncio.Task[Any]] = set()

    async def start(self, *, start_browser: bool = True) -> dict[str, Any]:
        """Pre-warm browser (if requested) and emit initial MetaMate greeting."""
        if start_browser and self.browser is not None:
            await self.browser.start()
        return await self.handle_prospect_message(
            "Hello, I just joined the live demo.",
            record_prospect_turn=False,
        )

    async def handle_prospect_message(
        self,
        text: str,
        *,
        speaker_name: str | None = None,
        record_prospect_turn: bool = True,
    ) -> dict[str, Any]:
        """Process one prospect utterance/message with parallel tool execution + background Coach."""
        t0 = time.perf_counter()
        secrets_list = [self.config.demo_pass.get_secret_value()]

        if record_prospect_turn:
            self.state.add_transcript_turn(
                speaker=speaker_name or self.state.prospect.get("name") or "Prospect",
                role="prospect",
                text=text,
                extra_secrets=secrets_list,
            )
            await self.bus.emit(
                "transcript.turn",
                {
                    "speaker": speaker_name or self.state.prospect.get("name") or "Prospect",
                    "role": "prospect",
                    "text": self.state.transcript[-1]["text"],
                    "lang": self.state.language,
                },
            )

        await self.bus.emit("orb.state", {"state": "thinking", "agent": self.state.active_agent})

        is_ava = self.state.active_agent == "ava"
        system_prompt = (
            build_ava_system_prompt(self.product_map, coach_hint=self.state.coach_hint)
            if is_ava
            else build_metamate_system_prompt(self.product_map, coach_hint=self.state.coach_hint)
        )
        history = [
            {
                "role": "user" if turn["role"] == "prospect" else "assistant",
                "content": turn["text"],
            }
            for turn in self.state.recent_turns(6)
        ]
        if not history:
            history = [{"role": "user", "content": text}]

        result: LLMResult = await self.llm.complete_turn(
            system_prompt=system_prompt,
            messages=history,
            tools=openai_tool_definitions(include_transfer_to_ava=not is_ava),
            tool_schemas=TOOL_SCHEMAS,
            tier="smart" if is_ava else "fast",
            mock_context={
                "user_text": text,
                "agent_role": self.state.active_agent,
                "language": self.state.language,
                "prospect": self.state.prospect,
                "has_introduced": self._has_introduced,
                "product_map": self.product_map,
            },
        )
        self._has_introduced = True

        # Execute tool calls concurrently while tracking brain trace
        tool_outputs: list[dict[str, Any]] = []
        if result.tool_calls:
            exec_results = await asyncio.gather(
                *(self.executor.execute(tc.name, tc.arguments) for tc in result.tool_calls),
                return_exceptions=True,
            )
            for tc, out in zip(result.tool_calls, exec_results, strict=True):
                payload = out if isinstance(out, dict) else {"error": str(out)}
                tool_outputs.append({"tool": tc.name, "args": tc.arguments, "result": payload})

        reply_text = result.text or self._fallback_reply_from_tools(tool_outputs)
        total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        self.state.record_usage(
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            estimated_cost_usd=result.estimated_cost_usd,
            fallback_from=result.fallback_from,
            rate_limited=result.rate_limited,
        )

        active_speaker = "Ava" if self.state.active_agent == "ava" else "MetaMate"
        turn_entry = self.state.add_transcript_turn(
            speaker=active_speaker,
            role=self.state.active_agent,
            text=reply_text,
            lang=self.state.language,
            latency_ms=total_latency_ms,
            extra_secrets=secrets_list,
        )

        audio_b64, audio_mime = await self._emit_spoken_turn(turn_entry)
        await self.bus.emit(
            "brain.trace",
            {
                "intent_score": self.state.intent_score,
                "provider": result.provider,
                "model": result.model,
                "fallback_from": result.fallback_from,
                "latency_ms": total_latency_ms,
                "tools": tool_outputs,
                "current_page": self.state.current_page,
                "active_agent": self.state.active_agent,
                "language": self.state.language,
            },
        )

        # Schedule Coach asynchronously so voice response returns immediately
        if record_prospect_turn:
            task = asyncio.create_task(
                self.coach.analyze_turn(
                    prospect_text=text,
                    state=self.state,
                    bus=self.bus,
                    product_map=self.product_map,
                )
            )
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        return {
            "reply": turn_entry["text"],
            "speaker": active_speaker,
            "agent": self.state.active_agent,
            "language": self.state.language,
            "latency_ms": total_latency_ms,
            "provider": result.provider,
            "model": result.model,
            "fallback_from": result.fallback_from,
            "tools": tool_outputs,
            "intent_score": self.state.intent_score,
            "audio_b64": audio_b64,
            "audio_mime": audio_mime,
        }

    async def handle_human_command(
        self, command: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Handle live commands sent from the Team Console while a human teammate speaks."""
        data = payload or {}
        if command == "show_feature":
            return await self.executor.execute(
                "show_feature", {"feature_id": str(data.get("feature_id", "view_leads"))}
            )
        if command == "show_roi":
            return await self.executor.execute(
                "show_roi",
                {
                    "team_size": int(
                        data.get("team_size") or self.state.prospect.get("team_size") or 10
                    ),
                    "hours_saved_per_week": float(data.get("hours_saved_per_week") or 4.0),
                },
            )
        if command == "transfer_to_metamate":
            return await self.executor.execute("transfer_to_metamate", {})
        if command == "transfer_to_ava":
            return await self.executor.execute("transfer_to_ava", {})
        if command == "say":
            msg = str(data.get("text", "")).strip()
            if msg:
                turn = self.state.add_transcript_turn(
                    speaker="MetaMate" if self.state.active_agent == "metamate" else "Ava",
                    role=self.state.active_agent,
                    text=msg,
                )
                await self._emit_spoken_turn(turn)
                return {"ok": True, "turn": turn}
        return {"ok": False, "error": f"Unknown command: {command}"}

    async def announce_human_joined(self, member_name: str, member_role: str) -> dict[str, Any]:
        """Deliver a concise 2-sentence warm intro when a teammate joins the call."""
        company = self.state.prospect.get("company") or "our prospect"
        features = ", ".join(self.state.features_shown) or "product discovery"
        intro = (
            f"Welcome {member_name} ({member_role})! {member_name}, {company} has explored {features} "
            f"with an intent score of {self.state.intent_score}/100 — handing the floor to you now."
        )
        self.state.active_agent = "human"
        turn = self.state.add_transcript_turn(speaker="MetaMate", role="metamate", text=intro)
        await self.bus.emit("agent.switched", {"agent": "human", "person": member_name})
        await self._emit_spoken_turn(turn)
        return {"intro": intro, "turn": turn}

    async def _emit_spoken_turn(self, turn_entry: dict[str, Any]) -> tuple[str | None, str]:
        """Synthesize voice for a spoken turn and broadcast transcript + orb state."""
        audio_b64: str | None = None
        audio_mime = ""
        if self.enable_tts_audio:
            audio_b64, audio_mime = await synthesize_speech_b64(
                str(turn_entry.get("text", "")),
                language=self.state.language,
                persona=str(turn_entry.get("role") or self.state.active_agent),
                config=self.config,
            )
            if audio_b64:
                self.latest_audio_b64 = audio_b64
                self.latest_audio_mime = audio_mime

        await self.bus.emit("orb.state", {"state": "speaking", "agent": self.state.active_agent})
        await self.bus.emit(
            "transcript.turn",
            {**turn_entry, "audio_b64": audio_b64, "audio_mime": audio_mime},
        )
        return audio_b64, audio_mime

    def _fallback_reply_from_tools(self, tool_outputs: list[dict[str, Any]]) -> str:
        if not tool_outputs:
            return "Let me walk you through that right away."
        first = tool_outputs[0]
        tool_name = str(first.get("tool", ""))
        args = first.get("args", {}) or {}
        res = first.get("result", {})
        if res.get("blocked"):
            return str(
                res.get("message") or "That action is restricted by MetaMate safety guardrails."
            )
        if tool_name == "show_feature":
            feat_id = str(args.get("feature_id") or "")
            feat = find_feature(self.product_map, feat_id)
            if feat:
                name = str(feat.get("name", "this view")).strip()
                benefit = str(feat.get("benefit", "")).strip()
                if benefit:
                    return f"Here is {name} live on screen — {benefit}. What would you like me to highlight next?"
                return f"I've opened {name} for you here. Would you like me to walk through the numbers or add a record?"
        if res.get("answer"):
            return str(res["answer"])
        if res.get("message"):
            return str(res["message"])
        return "Done — let me know what you'd like to explore next."

    async def close(self) -> None:
        for task in list(self._background_tasks):
            task.cancel()
        if self.browser is not None:
            await self.browser.close()
