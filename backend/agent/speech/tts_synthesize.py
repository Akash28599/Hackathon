"""Direct TTS audio synthesis helper for WebSocket / chat turns (Deepgram Aura-2, Spitch, Sarvam)."""

from __future__ import annotations

import base64
import logging
from typing import Literal

import httpx

from ..config import AgentConfig, get_agent_config

logger = logging.getLogger(__name__)


async def synthesize_speech_b64(
    text: str,
    *,
    language: str = "en-NG",
    persona: str = "metamate",
    config: AgentConfig | None = None,
) -> tuple[str | None, str]:
    """Synthesize spoken audio as (base64_audio, mime_type) for browser playback."""
    cfg = config or get_agent_config()
    clean_text = text.strip()
    if not clean_text or cfg.mock_mode == "on":
        return None, ""

    # 1. Yoruba / Hausa / Igbo via Spitch
    if language in {"yo", "ha", "ig"}:
        spitch_key = cfg.spitch_api_key.get_secret_value().strip()
        if spitch_key:
            try:
                from spitch import Spitch

                voice: Literal["sade", "funmi"] = "sade" if persona == "metamate" else "funmi"
                spitch_client = Spitch(api_key=spitch_key)
                resp = spitch_client.speech.generate(
                    text=clean_text,
                    language=language,
                    voice=voice,
                    format="mp3",
                )
                return base64.b64encode(resp.read()).decode("ascii"), "audio/mpeg"
            except Exception as exc:
                logger.warning("Spitch TTS failed (%s)", type(exc).__name__)

    # 2. Hindi via Sarvam AI
    if language == "hi":
        sarvam_key = cfg.sarvam_api_key.get_secret_value().strip()
        if sarvam_key:
            try:
                async with httpx.AsyncClient(timeout=10.0) as sarvam_client:
                    r = await sarvam_client.post(
                        "https://api.sarvam.ai/text-to-speech",
                        headers={
                            "api-subscription-key": sarvam_key,
                            "Content-Type": "application/json",
                        },
                        json={
                            "inputs": [clean_text],
                            "target_language_code": "hi-IN",
                            "speaker": "anant" if persona == "metamate" else "meera",
                            "speech_sample_rate": 24000,
                            "model": "bulbul:v1",
                        },
                    )
                    r.raise_for_status()
                    audios = r.json().get("audios", [])
                    if audios:
                        return str(audios[0]), "audio/wav"
            except Exception as exc:
                logger.warning("Sarvam TTS failed (%s)", type(exc).__name__)

    # 3. Deepgram Aura-2 TTS (English / Pidgin / general fallback)
    dg_key = cfg.deepgram_api_key.get_secret_value().strip()
    if dg_key:
        model = "aura-2-andromeda-en" if persona == "metamate" else "aura-2-luna-en"
        try:
            async with httpx.AsyncClient(timeout=10.0) as dg_client:
                r = await dg_client.post(
                    f"https://api.deepgram.com/v1/speak?model={model}",
                    headers={
                        "Authorization": f"Token {dg_key}",
                        "Content-Type": "application/json",
                    },
                    json={"text": clean_text},
                )
                r.raise_for_status()
                content_type = r.headers.get("content-type", "audio/mpeg").split(";")[0].strip()
                return base64.b64encode(r.content).decode("ascii"), content_type
        except Exception as exc:
            logger.warning("Deepgram TTS failed (%s)", type(exc).__name__)

    return None, ""
