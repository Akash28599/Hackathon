"""LiveKit Agents 1.9.1 worker entrypoint for MetaMate real-time audio/video rooms."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import sys
from pathlib import Path
from typing import Any

# Allow running directly as `python backend/agent/main.py` or `python -m agent.main`
_BACKEND_DIR = str(Path(__file__).resolve().parents[1])
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

# ruff: noqa: E402
import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
from livekit import agents, rtc
from livekit.agents import AgentServer, AgentSession, JobContext
from livekit.plugins import anthropic as lk_anthropic
from livekit.plugins import groq as lk_groq
from livekit.plugins import openai as lk_openai
from livekit.plugins import silero

from agent.agents.ava import AvaLiveKitAgent
from agent.agents.metamate import MetaMateLiveKitAgent
from agent.browser.controller import BrowserController
from agent.config import get_agent_config
from agent.speech.language_router import build_speech_engines, normalize_voice_gender
from agent.state import CallState, EventBus
from agent.tools.demo_tools import DemoToolExecutor
from agent.tools.scheduling import ApiMeetingStore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("metamate.worker")

server = AgentServer()


async def _fetch_active_setup(api_url: str) -> dict[str, Any]:
    cfg = get_agent_config()
    base = api_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            headers: dict[str, str] = {}
            admin_email = cfg.admin_email.strip()
            admin_pass = cfg.admin_password.get_secret_value()
            if admin_email and admin_pass:
                login_resp = await client.post(
                    f"{base}/api/admin/login",
                    json={"email": admin_email, "password": admin_pass},
                )
                if login_resp.status_code == 200:
                    tok = str(login_resp.json().get("token") or "")
                    if tok:
                        headers["Authorization"] = f"Bearer {tok}"
            resp = await client.get(f"{base}/api/setup", headers=headers)
            if resp.status_code == 200:
                return dict(resp.json())
    except Exception as exc:
        logger.warning("Could not fetch setup from API (%s); using defaults", type(exc).__name__)
    return {}


def _build_livekit_llm(tier: str = "fast") -> Any:
    cfg = get_agent_config()
    azure_key = cfg.azure_ai_api_key.get_secret_value().strip()
    azure_url = cfg.azure_ai_base_url.strip()
    if cfg.llm_provider == "anthropic" and (
        azure_key or cfg.anthropic_api_key.get_secret_value().strip()
    ):
        model = cfg.claude_fast_model if tier == "fast" else cfg.claude_smart_model
        if azure_key and azure_url:
            import anthropic

            foundry_cls = getattr(anthropic, "AsyncAnthropicFoundry", None)
            if foundry_cls is not None:
                return lk_anthropic.LLM(
                    model=model,
                    client=foundry_cls(api_key=azure_key, base_url=azure_url),
                    caching="ephemeral",
                )
            return lk_anthropic.LLM(model=model, api_key=azure_key, base_url=azure_url)
        return lk_anthropic.LLM(
            model=model,
            api_key=cfg.anthropic_api_key.get_secret_value(),
            caching="ephemeral",
        )
    if cfg.groq_api_key.get_secret_value().strip():
        model = cfg.groq_fast_model if tier == "fast" else cfg.groq_smart_model
        return lk_groq.LLM(
            model=model,
            api_key=cfg.groq_api_key.get_secret_value(),
        )
    if cfg.openrouter_api_key.get_secret_value().strip():
        return lk_openai.LLM(
            model="openrouter/free",
            base_url="https://openrouter.ai/api/v1",
            api_key=cfg.openrouter_api_key.get_secret_value(),
        )
    return None


@server.rtc_session(agent_name="metamate-agent")
async def entrypoint(ctx: JobContext) -> None:
    cfg = get_agent_config()
    cfg.log_startup_warnings(logger)
    await ctx.connect()

    setup = await _fetch_active_setup(cfg.api_url)
    product_map = setup.get("product_map") or {
        "product": "Orbit CRM",
        "summary": "B2B CRM for Nigerian and global revenue teams.",
        "features": [],
        "plans": [],
        "approved_faq": [],
        "objections": [],
    }
    team_members = setup.get("team_members") or []
    routing_rules = setup.get("routing_rules") or []

    call_id = ctx.room.name or "livekit-call"
    state = CallState(
        call_id=call_id,
        room_name=ctx.room.name,
        voice_gender=normalize_voice_gender(cfg.agent_voice),
    )
    bus = EventBus(call_id=call_id)

    async def _publish_data_event(_event_type: str, payload: dict[str, Any]) -> None:
        with contextlib.suppress(Exception):
            await ctx.room.local_participant.publish_data(
                json.dumps(payload).encode("utf-8"),
                reliable=True,
                topic="metamate.events",
            )

    bus.subscribe(_publish_data_event)

    # Launch Playwright 1280x720 browser and publish video track "metamate-screen"
    browser = BrowserController(cfg)
    video_source = rtc.VideoSource(BrowserController.WIDTH, BrowserController.HEIGHT)
    browser.attach_livekit_video_source(video_source)
    track = rtc.LocalVideoTrack.create_video_track("metamate-screen", video_source)
    await ctx.room.local_participant.publish_track(
        track,
        rtc.TrackPublishOptions(
            source=rtc.TrackSource.SOURCE_SCREENSHARE,
            video_encoding=rtc.VideoEncoding(max_framerate=15, max_bitrate=1_500_000),
        ),
    )
    asyncio.create_task(browser.start())

    executor = DemoToolExecutor(
        state=state,
        bus=bus,
        product_map=product_map,
        browser=browser,
        team_members=team_members,
        routing_rules=routing_rules,
        config=cfg,
        # Bookings go through the FastAPI scheduling endpoints (shared database + invites)
        meeting_store=ApiMeetingStore(cfg),
    )

    @ctx.room.on("data_received")
    def _on_data(packet: rtc.DataPacket) -> None:
        if packet.topic != "metamate.commands":
            return
        try:
            cmd = json.loads(packet.data.decode("utf-8"))
            action = str(cmd.get("command", ""))
            args = dict(cmd.get("args") or {})
            asyncio.create_task(executor.execute(action, args))
        except Exception:
            pass

    stt_engine, tts_engine = build_speech_engines(
        state.language, agent_persona="metamate", voice_gender=state.voice_gender, config=cfg
    )
    llm_engine = _build_livekit_llm("fast")

    session: AgentSession[Any] = AgentSession(
        vad=silero.VAD.load(),
        stt=stt_engine,
        llm=llm_engine,
        tts=tts_engine,
    )

    def _make_ava() -> AvaLiveKitAgent:
        return AvaLiveKitAgent(
            executor=executor,
            product_map=product_map,
            metamate_factory=_make_metamate,
        )

    def _make_metamate() -> MetaMateLiveKitAgent:
        return MetaMateLiveKitAgent(
            executor=executor,
            product_map=product_map,
            ava_factory=_make_ava,
        )

    await session.start(room=ctx.room, agent=_make_metamate())


if __name__ == "__main__":
    agents.cli.run_app(server)
