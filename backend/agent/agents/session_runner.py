"""Unified conversation turn runner shared by WebSocket call room, eval suite, and LiveKit."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any

from ..browser.controller import BrowserController
from ..browser.locate import get_visible_page_text
from ..config import AgentConfig, get_agent_config
from ..llm import LLMResult, LLMRouter, ToolCallRequest
from ..speech.language_router import LANGUAGE_LABELS, detect_utterance_language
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
            llm_router=self.llm,
        )
        self.executor.set_product_map_hook(self._on_product_map_updated)
        self._has_introduced = False
        self._background_tasks: set[asyncio.Task[Any]] = set()
        self._turn_seq = 0

    def _on_product_map_updated(self, new_map: dict[str, Any]) -> None:
        self.product_map = new_map

    def cancel_active_turn(self) -> None:
        """Signal any running multi-step browser walkthrough to stop immediately."""
        self._turn_seq += 1

    async def start(self, *, start_browser: bool = True) -> dict[str, Any]:
        """Return instantly with a localized greeting while warming browser + voice in parallel."""
        product = str(self.product_map.get("product", "Orbit CRM"))
        is_external = self.product_map.get("mode") == "external"
        prospect_name = str(self.state.prospect.get("name") or "").strip()
        name_prefix = (
            f" {prospect_name}" if prospect_name and prospect_name != "Lagos Prospect" else ""
        )
        if is_external:
            if self.product_map.get("blocked_by_bot"):
                greeting_text = (
                    f"Hello{name_prefix}! I'm MetaMate, an AI product guide. May I record this session? "
                    f"{product} blocks automated browsing directly, so ask me anything from its public pages or tell me another URL."
                )
            else:
                summary_snippet = str(self.product_map.get("summary") or "").strip()
                greeting_text = (
                    f"Hello{name_prefix}! I'm MetaMate, an AI assistant. May I record this call? "
                    f"I've just studied {product} — {summary_snippet or 'want a 60-second live tour or should I open pricing or features?'}"
                )
        else:
            greetings = {
                "en-NG": (
                    f"Hello{name_prefix}, welcome! I'm MetaMate, an AI assistant for {product}. "
                    "May I record this demo while we explore what you'd like to achieve?"
                ),
                "en-IN": (
                    f"Hello{name_prefix}, welcome! I'm MetaMate, an AI assistant for {product}. "
                    "May I record this demo while we explore what you'd like to achieve?"
                ),
                "pcm": (
                    f"How far{name_prefix}, welcome! I be MetaMate, AI assistant for {product}. "
                    "Abeg, make I record dis demo as I dey show you how everything dey work?"
                ),
                "yo": (
                    f"Ẹ káàbọ̀{name_prefix}! Èmi ni MetaMate, olùrànlọ́wọ́ AI fún {product}. "
                    "Ṣé mo lè gba àfihàn yìí sílẹ̀ bí a ṣe ń ṣàwárí ohun tí ẹ fẹ́?"
                ),
                "ha": (
                    f"Sannu{name_prefix}, barka da zuwa! Ni ne MetaMate, mataimakin AI na {product}. "
                    "Zan iya nadar wannan demo yayin da muke duba abin da kuke buƙata?"
                ),
                "ig": (
                    f"Nnọọ{name_prefix}! Abụ m MetaMate, onye inyeaka AI maka {product}. "
                    "Biko m nwere ike ịdekọ ngosi a ka anyị na-ele ihe ị chọrọ?"
                ),
                "hi": (
                    f"नमस्ते{name_prefix}, स्वागत है! मैं MetaMate हूँ, {product} का AI सहायक। "
                    "क्या मैं इस लाइव डेमो को रिकॉर्ड कर सकता हूँ?"
                ),
            }
            greeting_text = greetings.get(self.state.language, greetings["en-NG"])
        self._has_introduced = True

        turn_entry = self.state.add_transcript_turn(
            speaker="MetaMate",
            role="metamate",
            text=greeting_text,
            lang=self.state.language,
            latency_ms=None,
        )

        async def _warmup() -> None:
            async def _start_browser() -> None:
                if start_browser and self.browser is not None:
                    await self.browser.start()

            await asyncio.gather(
                self._emit_spoken_turn(turn_entry),
                _start_browser(),
                return_exceptions=True,
            )

        task = asyncio.create_task(_warmup())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

        return {
            "reply": greeting_text,
            "speaker": "MetaMate",
            "agent": "metamate",
            "language": self.state.language,
            "latency_ms": None,
            "provider": "instant-greeting",
            "model": "instant-welcome",
            "tools": [],
            "intent_score": self.state.intent_score,
        }

    async def handle_prospect_message(
        self,
        text: str,
        *,
        speaker_name: str | None = None,
        speaker_role: str = "prospect",
        record_prospect_turn: bool = True,
    ) -> dict[str, Any]:
        """Process one utterance/message with quiet human-in-loop mode + parallel tool execution."""
        t0 = time.perf_counter()
        self._turn_seq += 1
        my_turn = self._turn_seq
        secrets_list = [self.config.demo_pass.get_secret_value()]

        role_norm = "team" if speaker_role == "team" else "prospect"
        if role_norm == "prospect" and speaker_name:
            team_names = {
                str(p.get("name", "")).strip().lower()
                for p in self.state.participants
                if p.get("role") == "team"
            }
            if speaker_name.strip().lower() in team_names:
                role_norm = "team"

        display_speaker = (
            speaker_name
            or ((self.state.owner or {}).get("name") if role_norm == "team" else None)
            or self.state.prospect.get("name")
            or ("Teammate" if role_norm == "team" else "Prospect")
        )

        if record_prospect_turn:
            self.state.add_transcript_turn(
                speaker=str(display_speaker),
                role=role_norm,
                text=text,
                extra_secrets=secrets_list,
            )
            await self.bus.emit(
                "transcript.turn",
                {
                    "speaker": str(display_speaker),
                    "role": role_norm,
                    "text": self.state.transcript[-1]["text"],
                    "lang": self.state.language,
                },
            )

        clean_strip = text.strip()
        wake_ai = bool(
            re.search(
                r"^(?:@?metamate|hey\s+metamate|@?ava|hey\s+ava|back\s+to\s+metamate)\b|\b(?:metamate|ava),",
                clean_strip,
                re.IGNORECASE,
            )
        )

        # Stay quiet once a human specialist has joined unless addressed as "MetaMate, ..." or "Hey Ava"
        if (role_norm == "team" or self.state.active_agent == "human") and not wake_ai:
            if record_prospect_turn and role_norm == "prospect":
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
            await self.bus.emit("orb.state", {"state": "idle", "agent": self.state.active_agent})
            return {
                "reply": "",
                "quiet_mode": True,
                "speaker": str(display_speaker),
                "agent": self.state.active_agent,
                "language": self.state.language,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "tools": [],
                "intent_score": self.state.intent_score,
            }

        if self.state.active_agent == "human" and re.search(
            r"\b(?:back to metamate|resume demo|hand back|metamate take over)\b",
            clean_strip,
            re.IGNORECASE,
        ):
            self.state.active_agent = "metamate"
            await self.bus.emit("agent.switched", {"agent": "metamate", "color": "violet"})

        await self.bus.emit("orb.state", {"state": "thinking", "agent": self.state.active_agent})

        is_ava = self.state.active_agent == "ava"
        history = [
            {
                "role": "user" if turn["role"] == "prospect" else "assistant",
                "content": turn["text"],
            }
            for turn in self.state.recent_turns(4)
        ]
        if not history:
            history = [{"role": "user", "content": text}]

        prev_lang = self.state.language
        auto_lang = detect_utterance_language(text, current_lang=prev_lang)

        hint_for_turn = self.state.coach_hint if self._has_introduced else ""
        if self._has_introduced and "recording" not in hint_for_turn.lower():
            hint_for_turn = (
                f"{hint_for_turn} (Already introduced; answer directly without re-asking recording consent.)"
            ).strip()
        if auto_lang:
            lang_label = LANGUAGE_LABELS.get(auto_lang, auto_lang)
            hint_for_turn = (
                f"{hint_for_turn} (The prospect just code-switched to {lang_label} [{auto_lang}]. "
                f"Reply naturally in {lang_label} matching their switch while keeping Orbit CRM feature names exact.)"
            ).strip()

        system_prompt = (
            build_ava_system_prompt(self.product_map, coach_hint=hint_for_turn)
            if is_ava
            else build_metamate_system_prompt(self.product_map, coach_hint=hint_for_turn)
        )

        fast_nav = (
            self._maybe_fast_nav_result(text)
            if self._has_introduced and auto_lang is None
            else None
        )
        if fast_nav is not None:
            result = fast_nav
        else:
            llm_messages = [dict(m) for m in history]
            if llm_messages and llm_messages[-1]["role"] == "user":
                screen_note = f"Current screen: {self.state.current_page}"
                if self.browser is not None and self.browser.page is not None:
                    excerpt = await get_visible_page_text(self.browser.page, limit=420)
                    if excerpt:
                        screen_note = f"{screen_note} | Visible: {excerpt}"
                llm_messages[-1]["content"] = f"[{screen_note}] {llm_messages[-1]['content']}"
            result = await self.llm.complete_turn(
                system_prompt=system_prompt,
                messages=llm_messages,
                tools=openai_tool_definitions(include_transfer_to_ava=not is_ava),
                tool_schemas=TOOL_SCHEMAS,
                tier="smart" if is_ava else "fast",
                mock_context={
                    "user_text": text,
                    "agent_role": self.state.active_agent,
                    "language": prev_lang,
                    "prospect": self.state.prospect,
                    "has_introduced": self._has_introduced,
                    "product_map": self.product_map,
                },
            )
            if not result.text and not result.tool_calls:
                result = self.llm.mock.generate_turn(
                    user_text=text,
                    agent_role=self.state.active_agent,
                    language=prev_lang,
                    prospect=self.state.prospect,
                    has_introduced=self._has_introduced,
                    product_map=self.product_map,
                )
        self._has_introduced = True

        # Run TTS audio synthesis and Playwright/tool execution concurrently for Karumi-speed parallel response.
        raw_predicted = result.text or self._predict_reply_from_calls(result.tool_calls)
        predicted_text = "" if self._is_meta_commentary(raw_predicted) else raw_predicted
        if not predicted_text and result.tool_calls:
            predicted_text = self._predict_reply_from_calls(result.tool_calls)
        target_lang = auto_lang or self.state.language
        has_explicit_set_lang = any(tc.name == "set_language" for tc in result.tool_calls)
        if auto_lang and not has_explicit_set_lang:
            self.state.language = auto_lang
            self.state.prospect["language"] = auto_lang
            await self.bus.emit(
                "language.switched",
                {
                    "code": auto_lang,
                    "label": LANGUAGE_LABELS.get(auto_lang, auto_lang),
                    "auto_detected": True,
                },
            )
        target_persona = self.state.active_agent
        for tc in result.tool_calls:
            if tc.name == "set_language" and tc.arguments.get("code"):
                target_lang = str(tc.arguments["code"])
            elif tc.name == "transfer_to_ava":
                target_persona = "ava"
            elif tc.name == "transfer_to_metamate":
                target_persona = "metamate"

        spoken_via_plan = False
        plan_audio_b64: str | None = None
        plan_audio_mime = ""
        plan_turn_entry: dict[str, Any] = {}

        async def _speak_plan_narration(narration_text: str) -> None:
            nonlocal spoken_via_plan, plan_audio_b64, plan_audio_mime, plan_turn_entry
            clean_narr = self._clean_agent_reply(narration_text.strip(), tool_outputs=[])
            if not clean_narr or spoken_via_plan:
                return
            spoken_via_plan = True
            if self.enable_tts_audio:
                plan_audio_b64, plan_audio_mime = await synthesize_speech_b64(
                    clean_narr,
                    language=target_lang,
                    persona=target_persona,
                    config=self.config,
                )
                if plan_audio_b64:
                    self.latest_audio_b64 = plan_audio_b64
                    self.latest_audio_mime = plan_audio_mime
            plan_latency = round((time.perf_counter() - t0) * 1000.0, 2)
            plan_turn_entry = self.state.add_transcript_turn(
                speaker="Ava" if target_persona == "ava" else "MetaMate",
                role=target_persona,
                text=clean_narr,
                lang=target_lang,
                latency_ms=plan_latency,
                extra_secrets=secrets_list,
            )
            await self.bus.emit("orb.state", {"state": "speaking", "agent": target_persona})
            await self.bus.emit(
                "transcript.turn",
                {**plan_turn_entry, "audio_b64": plan_audio_b64, "audio_mime": plan_audio_mime},
            )

        # Avoid running both show_feature and freeform_action simultaneously on the same browser page.
        has_show_feature = any(tc.name == "show_feature" for tc in result.tool_calls)
        if has_show_feature and any(tc.name == "freeform_action" for tc in result.tool_calls):
            result.tool_calls = [tc for tc in result.tool_calls if tc.name != "freeform_action"]

        has_freeform = any(tc.name == "freeform_action" for tc in result.tool_calls)
        has_multi_step_skill = any(
            tc.name == "show_feature"
            and len(
                (
                    find_feature(
                        self.product_map,
                        str((tc.arguments or {}).get("feature_id", "")),
                    )
                    or {}
                ).get("steps")
                or []
            )
            > 1
            for tc in result.tool_calls
        )

        step_spoken_texts: list[str] = []
        last_step_turn: dict[str, Any] = {}
        last_step_audio_b64: str | None = None
        last_step_audio_mime = ""

        async def _speak_step(step_text: str) -> float:
            nonlocal last_step_turn, last_step_audio_b64, last_step_audio_mime
            if self._turn_seq != my_turn:
                return 0.0
            clean_step = self._clean_agent_reply(step_text.strip(), tool_outputs=[])
            if not clean_step:
                return 0.0
            s_audio: str | None = None
            s_mime = ""
            if self.enable_tts_audio:
                s_audio, s_mime = await synthesize_speech_b64(
                    clean_step,
                    language=target_lang,
                    persona=target_persona,
                    config=self.config,
                )
                if s_audio:
                    self.latest_audio_b64 = s_audio
                    self.latest_audio_mime = s_mime
                    last_step_audio_b64 = s_audio
                    last_step_audio_mime = s_mime
            if self._turn_seq != my_turn:
                return 0.0
            step_latency = (
                round((time.perf_counter() - t0) * 1000.0, 2) if not step_spoken_texts else None
            )
            last_step_turn = self.state.add_transcript_turn(
                speaker="Ava" if target_persona == "ava" else "MetaMate",
                role=target_persona,
                text=clean_step,
                lang=target_lang,
                latency_ms=step_latency,
                extra_secrets=secrets_list,
            )
            step_spoken_texts.append(clean_step)
            await self.bus.emit("orb.state", {"state": "speaking", "agent": target_persona})
            await self.bus.emit(
                "transcript.turn",
                {
                    **last_step_turn,
                    "audio_b64": s_audio,
                    "audio_mime": s_mime,
                    "step_sync": True,
                },
            )
            if not self.enable_tts_audio:
                return 0.0
            words = max(1, len(clean_step.split()))
            return round(max(1.8, min(4.6, words * 0.37)), 2)

        async def _run_tts() -> tuple[str | None, str]:
            if (
                not (self.enable_tts_audio and predicted_text)
                or has_freeform
                or has_multi_step_skill
            ):
                return None, ""
            return await synthesize_speech_b64(
                predicted_text,
                language=target_lang,
                persona=target_persona,
                config=self.config,
            )

        async def _run_tools() -> list[dict[str, Any] | BaseException]:
            if not result.tool_calls:
                return []
            self.executor.set_narration_hook(_speak_plan_narration)
            self.executor.set_step_hooks(
                on_step_speak=_speak_step,
                is_cancelled=lambda: self._turn_seq != my_turn,
            )
            try:
                return list(
                    await asyncio.gather(
                        *(self.executor.execute(tc.name, tc.arguments) for tc in result.tool_calls),
                        return_exceptions=True,
                    )
                )
            finally:
                self.executor.set_narration_hook(None)
                self.executor.set_step_hooks(on_step_speak=None, is_cancelled=None)

        ui_tool_names = {"show_feature", "show_roi"}
        has_ui_tools = any(tc.name in ui_tool_names for tc in result.tool_calls)
        has_lookup = any(tc.name == "answer_from_knowledge" for tc in result.tool_calls)
        early_voice = bool(
            predicted_text
            and has_ui_tools
            and not has_freeform
            and not has_multi_step_skill
            and not has_lookup
            and not self._is_deferred_text(predicted_text)
        )

        emitted_early = False
        reply_text = result.text or ""
        turn_entry: dict[str, Any] = {}
        active_speaker = "Ava" if target_persona == "ava" else "MetaMate"

        if early_voice:
            # Synthesize and start voice playback FIRST, then immediately walk UI steps in sync.
            audio_b64, audio_mime = await _run_tts()
            if self._turn_seq != my_turn:
                return {"reply": "", "cancelled": True}
            if audio_b64:
                self.latest_audio_b64 = audio_b64
                self.latest_audio_mime = audio_mime
            voice_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            reply_text = predicted_text
            turn_entry = self.state.add_transcript_turn(
                speaker=active_speaker,
                role=target_persona,
                text=reply_text,
                lang=target_lang,
                latency_ms=voice_latency_ms,
                extra_secrets=secrets_list,
            )
            await self.bus.emit("orb.state", {"state": "speaking", "agent": target_persona})
            await self.bus.emit(
                "transcript.turn",
                {**turn_entry, "audio_b64": audio_b64, "audio_mime": audio_mime},
            )
            emitted_early = True
            exec_results = await _run_tools()
        else:
            audio_pair, exec_results = await asyncio.gather(_run_tts(), _run_tools())
            audio_b64, audio_mime = audio_pair

        if self._turn_seq != my_turn:
            return {"reply": "", "cancelled": True}

        tool_outputs: list[dict[str, Any]] = []
        if result.tool_calls:
            for tc, out in zip(result.tool_calls, exec_results, strict=True):
                payload = out if isinstance(out, dict) else {"error": str(out)}
                tool_outputs.append({"tool": tc.name, "args": tc.arguments, "result": payload})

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

        if step_spoken_texts and last_step_turn:
            reply_text = " ".join(step_spoken_texts)
            turn_entry = {**last_step_turn, "text": reply_text}
            audio_b64 = last_step_audio_b64
            audio_mime = last_step_audio_mime
            await self.bus.emit("orb.state", {"state": "idle", "agent": self.state.active_agent})
        elif spoken_via_plan and plan_turn_entry:
            reply_text = str(plan_turn_entry.get("text", ""))
            turn_entry = plan_turn_entry
            audio_b64 = plan_audio_b64
            audio_mime = plan_audio_mime
        elif emitted_early:
            providers = self.llm.config.available_llm_providers()
            already_refused = any(
                w in reply_text.lower()
                for w in ("cannot", "can't", "blocked", "restricted", "not able")
            )
            failed_outputs = [
                o
                for o in tool_outputs
                if isinstance(o.get("result"), dict)
                and (o["result"].get("success") is False or o["result"].get("blocked"))
            ]
            if failed_outputs and providers and providers[0] != "mock" and not already_refused:
                corr_text = await self._synthesize_grounded_reply(
                    user_text=text,
                    initial_text=reply_text,
                    tool_outputs=failed_outputs,
                    language=target_lang,
                )
                if corr_text and corr_text != reply_text:
                    corr_turn = self.state.add_transcript_turn(
                        speaker=active_speaker,
                        role=target_persona,
                        text=corr_text,
                        lang=target_lang,
                        latency_ms=total_latency_ms,
                        extra_secrets=secrets_list,
                    )
                    await self._emit_spoken_turn(corr_turn)
                    reply_text = corr_text
                    turn_entry = corr_turn
        else:
            reply_text = result.text or self._fallback_reply_from_tools(tool_outputs)
            if tool_outputs and self._should_synthesize_tool_reply(result.text, tool_outputs):
                reply_text = await self._synthesize_grounded_reply(
                    user_text=text,
                    initial_text=result.text,
                    tool_outputs=tool_outputs,
                    language=target_lang,
                )
            reply_text = self._clean_agent_reply(reply_text, tool_outputs=tool_outputs)
            if self.enable_tts_audio and (reply_text != predicted_text or not audio_b64):
                audio_b64, audio_mime = await synthesize_speech_b64(
                    reply_text,
                    language=self.state.language,
                    persona=self.state.active_agent,
                    config=self.config,
                )
            if self._turn_seq != my_turn:
                return {"reply": "", "cancelled": True}
            if audio_b64:
                self.latest_audio_b64 = audio_b64
                self.latest_audio_mime = audio_mime

            active_speaker = "Ava" if self.state.active_agent == "ava" else "MetaMate"
            turn_entry = self.state.add_transcript_turn(
                speaker=active_speaker,
                role=self.state.active_agent,
                text=reply_text,
                lang=self.state.language,
                latency_ms=total_latency_ms,
                extra_secrets=secrets_list,
            )

            await self.bus.emit(
                "orb.state", {"state": "speaking", "agent": self.state.active_agent}
            )
            await self.bus.emit(
                "transcript.turn",
                {**turn_entry, "audio_b64": audio_b64, "audio_mime": audio_mime},
            )

        trace_model = result.model
        if has_freeform and self.config.claude_smart_model and "anthropic" in result.provider:
            trace_model = f"{result.model} -> {self.config.claude_smart_model}"
        await self.bus.emit(
            "brain.trace",
            {
                "intent_score": self.state.intent_score,
                "provider": result.provider,
                "model": trace_model,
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

    async def handle_remote_click(self, x: int, y: int) -> dict[str, Any]:
        """Execute a prospect's interactive canvas click in Playwright with guardrails and brief co-narration."""
        self.cancel_active_turn()
        if self.browser is None:
            return {"ok": False, "blocked": False, "error": "Shared browser is not active"}

        click_res = await self.browser.remote_click_at(x, y)
        if click_res.get("blocked"):
            reason = str(click_res.get("reason") or "Restricted action blocked by guardrail")
            await self.bus.emit(
                "guardrail.blocked",
                {"action": "remote_click", "reason": reason, "label": click_res.get("label", "")},
            )
            if self.state.active_agent != "human":
                msg = (
                    f"Guardrail blocked {click_res.get('label') or 'that action'} — "
                    "destructive and billing controls stay disabled during live demos."
                )
                turn = self.state.add_transcript_turn(
                    speaker="Ava" if self.state.active_agent == "ava" else "MetaMate",
                    role=self.state.active_agent,
                    text=msg,
                    lang=self.state.language,
                )
                await self._emit_spoken_turn(turn)
            return click_res

        if click_res.get("current_page"):
            self.state.current_page = str(click_res["current_page"])
        label = str(click_res.get("label") or "").strip()
        if click_res.get("page_changed") or click_res.get("interactive"):
            await self.bus.emit(
                "skill.executed",
                {
                    "feature_id": "remote_click",
                    "name": label or self.state.current_page,
                    "page": self.state.current_page,
                    "verified": True,
                },
            )
            if self.state.active_agent != "human" and (click_res.get("page_changed") or label):
                if click_res.get("page_changed"):
                    note = (
                        f"You opened {self.state.current_page} — feel free to click around or ask "
                        "me to walk through any section here."
                    )
                else:
                    note = (
                        f"You clicked {label} — go ahead and try it out or ask me if you have a question."
                    )
                turn = self.state.add_transcript_turn(
                    speaker="Ava" if self.state.active_agent == "ava" else "MetaMate",
                    role=self.state.active_agent,
                    text=note,
                    lang=self.state.language,
                )
                await self._emit_spoken_turn(turn)
        return click_res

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

    def _maybe_fast_nav_result(self, text: str) -> LLMResult | None:
        """Ultra-low-latency direct routing for short explicit UI navigation commands."""
        if (
            self.state.language not in {"en-NG", "en-IN", "en"}
            or self.state.active_agent != "metamate"
            or not text.isascii()
        ):
            return None
        lower = text.lower().strip()
        words = lower.split()
        if not words or len(words) > 7 or "?" in lower:
            return None
        blocked_words = {
            "how",
            "why",
            "what",
            "price",
            "pricing",
            "discount",
            "delete",
            "remove",
            "human",
            "add",
            "create",
            "click",
            "export",
            "filter",
            "search",
            "advance",
            "fill",
            "press",
            "download",
            "roi",
            "yoruba",
            "pidgin",
            "hausa",
            "igbo",
            "hindi",
            "abeg",
            "wetin",
            "sannu",
            "biko",
            "kedu",
            "namaste",
            "bawo",
        }
        token_words = set(re.findall(r"[a-z]+", lower))
        if (token_words & blocked_words) or "how far" in lower:
            return None

        target_map: tuple[tuple[tuple[str, ...], str, str], ...] = (
            (
                ("reports", "report", "analytics", "forecast"),
                "revenue_reports",
                "Sure — I'm gliding over to Revenue Reports so you can see the monthly Naira forecast and branch breakdown.",
            ),
            (
                ("leads", "lead", "prospects"),
                "view_leads",
                "Here is the Leads workspace — your inbound Nigerian prospects are organized by stage and Naira value here.",
            ),
            (
                ("deals", "deal", "pipeline", "kanban"),
                "deals_pipeline",
                "Opening the Deals pipeline now so you can track every opportunity from Discovery to Closed Won.",
            ),
            (
                ("dashboard", "overview", "home"),
                "dashboard_overview",
                "Switching back to the main Revenue Dashboard so you have the executive overview in view.",
            ),
        )
        for keywords, feat_id, spoken in target_map:
            if any(k in lower for k in keywords) and find_feature(self.product_map, feat_id):
                return LLMResult(
                    text=spoken,
                    tool_calls=[
                        ToolCallRequest(
                            id="fast-nav-1",
                            name="show_feature",
                            arguments={"feature_id": feat_id},
                        )
                    ],
                    provider="fast-nav",
                    model="direct-skill",
                    latency_ms=1.0,
                )

        # Dynamically match any discovered page/feature when demonstrating external websites
        if self.product_map.get("mode") == "external":
            for feat in self.product_map.get("features", []) or []:
                f_id = str(feat.get("id", ""))
                f_name = str(feat.get("name", "")).lower()
                f_page = str(feat.get("page", "")).strip("/").lower()
                if f_id and (
                    (f_page and len(f_page) > 2 and f_page in lower)
                    or (f_name and len(f_name) > 2 and f_name in lower)
                ):
                    return LLMResult(
                        text=f"Opening {feat.get('name', f_page or 'that section')} on screen now.",
                        tool_calls=[
                            ToolCallRequest(
                                id="fast-nav-ext",
                                name="show_feature",
                                arguments={"feature_id": f_id},
                            )
                        ],
                        provider="fast-nav",
                        model="dynamic-site-map",
                        latency_ms=1.0,
                    )
        return None

    def _predict_reply_from_calls(self, tool_calls: list[Any]) -> str:
        if not tool_calls:
            return ""
        first = tool_calls[0]
        if getattr(first, "name", "") == "show_feature":
            feat_id = str((getattr(first, "arguments", {}) or {}).get("feature_id") or "")
            feat = find_feature(self.product_map, feat_id)
            if feat:
                name = str(feat.get("name", "this view")).strip()
                benefit = str(feat.get("benefit", "")).strip()
                if benefit:
                    return f"Here is {name} live on screen — {benefit}. What would you like me to highlight next?"
                return f"I've opened {name} for you here. Would you like me to walk through the details?"
        return ""

    @staticmethod
    def _is_meta_commentary(text: str) -> bool:
        """Detect internal third-person LLM reasoning/language analysis that should never be spoken."""
        lower = text.lower().strip()
        if not lower:
            return False
        if re.match(
            r"^(?:the\s+(?:user|prospect|caller|speaker)\b|it\s+(?:looks|seems)\s+like\s+the\s+user)",
            lower,
        ):
            return True
        return bool(
            re.search(
                r"\b(?:"
                r"the\s+user\s+is|the\s+prospect\s+is|"
                r"user\s+is\s+speaking|prospect\s+is\s+speaking|"
                r"speaking\s+(?:tamil|hindi|yoruba|hausa|igbo|pidgin)\s*\(?mixed|"
                r"mixed\s+with\s+english|"
                r"likely\s+asking|seems\s+to\s+be\s+asking|appears\s+to\s+be\s+asking|"
                r"audio\s+transcription\s+(?:is|looks)|"
                r"garbled\s+(?:speech|audio|transcript)"
                r")\b",
                lower,
            )
        )

    def _clean_agent_reply(self, text: str, *, tool_outputs: list[dict[str, Any]]) -> str:
        """Strip third-person meta-commentary so captions always contain crisp direct speech."""
        cleaned = (text or "").strip()
        if not cleaned or self._is_meta_commentary(cleaned):
            if tool_outputs:
                return self._fallback_reply_from_tools(tool_outputs)
            return (
                "Sorry, I didn't quite catch that — could you say that again, "
                "or tell me which part of Orbit CRM you'd like to explore?"
            )
        return cleaned

    @staticmethod
    def _is_deferred_text(text: str) -> bool:
        lower = text.lower().strip()
        if ConversationSession._is_meta_commentary(lower):
            return True
        return any(
            p in lower
            for p in (
                "let me check",
                "first, let me",
                "i haven't",
                "let me find out",
                "checking now",
                "one moment",
                "the prospect is",
                "the user is",
                "i'll check",
                "i will check",
                "for that view",
            )
        )

    def _should_synthesize_tool_reply(
        self, initial_text: str, tool_outputs: list[dict[str, Any]]
    ) -> bool:
        """Detect when tool output needs to be spoken explicitly instead of a generic placeholder."""
        providers = self.llm.config.available_llm_providers()
        if not providers or providers[0] == "mock":
            return False
        lower = initial_text.lower().strip()
        if not lower:
            return True
        deferred = self._is_deferred_text(lower)
        ran_lookup = any(
            o["tool"] in {"answer_from_knowledge", "explore_website"} for o in tool_outputs
        )
        ran_dynamic_ui = any(o["tool"] == "freeform_action" for o in tool_outputs)
        failed_action = any(
            isinstance(o.get("result"), dict) and o["result"].get("success") is False
            for o in tool_outputs
        )
        return failed_action or deferred or ran_lookup or (ran_dynamic_ui and not lower)

    async def _synthesize_grounded_reply(
        self,
        *,
        user_text: str,
        initial_text: str,
        tool_outputs: list[dict[str, Any]],
        language: str,
    ) -> str:
        """Turn actual tool execution & knowledge outputs into a direct 1-2 sentence reply."""
        compact = [
            {
                "tool": o["tool"],
                "success": o["result"].get("success") if isinstance(o["result"], dict) else None,
                "blocked": o["result"].get("blocked") if isinstance(o["result"], dict) else None,
                "answer": o["result"].get("answer") if isinstance(o["result"], dict) else None,
                "message": o["result"].get("message") if isinstance(o["result"], dict) else None,
                "page": o["result"].get("current_page") if isinstance(o["result"], dict) else None,
            }
            for o in tool_outputs
        ]
        synth_prompt = (
            f"Reply directly to the user ('you') in 1-2 short spoken sentences in language '{language}'. "
            "Never refer to the user in third person ('The prospect'). Use ONLY the verified tool "
            "results below to report the exact facts, numbers, and outcome cleanly."
        )
        try:
            synth = await self.llm.complete_turn(
                system_prompt=synth_prompt,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"Prospect asked: {user_text}\n"
                            f"Verified tool outputs: {json.dumps(compact, ensure_ascii=False)}"
                        ),
                    }
                ],
                tools=None,
                tier="smart",
            )
            if synth.text.strip():
                return self._clean_agent_reply(synth.text.strip(), tool_outputs=tool_outputs)
        except Exception:
            pass
        return self._clean_agent_reply(
            initial_text or self._fallback_reply_from_tools(tool_outputs),
            tool_outputs=tool_outputs,
        )

    def _fallback_reply_from_tools(self, tool_outputs: list[dict[str, Any]]) -> str:
        product = str(self.product_map.get("product") or "Orbit CRM")
        if not tool_outputs:
            return f"Tell me what you'd like to see in {product} and I'll walk you through it."
        answers = [
            str(o["result"]["answer"])
            for o in tool_outputs
            if isinstance(o.get("result"), dict) and o["result"].get("answer")
        ]
        if answers:
            return " ".join(answers)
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
        if tool_name == "freeform_action":
            if res.get("message"):
                return str(res["message"])
            return "I've updated the screen for you. Let me know what you'd like to explore next."
        if res.get("message"):
            return str(res["message"])
        return "Done — what would you like me to explain or walk through next?"

    async def close(self) -> None:
        for task in list(self._background_tasks):
            task.cancel()
        if self.browser is not None:
            await self.browser.close()
