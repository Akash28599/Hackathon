"""Direct TTS audio synthesis helper for WebSocket / chat turns (Deepgram Aura-2, Spitch, Sarvam)."""

from __future__ import annotations

import asyncio
import base64
import logging
import re

import httpx

from ..config import AgentConfig, get_agent_config
from .language_router import (
    deepgram_tts_model_for,
    normalize_voice_gender,
    sarvam_speaker_for,
)
from .spitch_plugin import get_async_spitch_client, spitch_voice_for

logger = logging.getLogger(__name__)

_HTTP_CLIENTS: dict[int, httpx.AsyncClient] = {}


def _format_for_tts(text: str, language: str) -> str:
    clean = text.strip()
    if language not in {"yo", "ha", "ig", "hi"}:
        clean = re.sub(r"₦\s*([\d,.]+)", r"\1 Naira", clean)
        clean = clean.replace("₦", "Naira ")
    return clean


def _get_http_client() -> httpx.AsyncClient:
    """Reuse a persistent IPv4-first keep-alive client with short expiry before upstream 5s idle close."""
    loop_id = id(asyncio.get_running_loop())
    client = _HTTP_CLIENTS.get(loop_id)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            timeout=10.0,
            transport=httpx.AsyncHTTPTransport(local_address="0.0.0.0"),
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=3.0,
            ),
        )
        _HTTP_CLIENTS[loop_id] = client
    return client


async def synthesize_speech_b64(
    text: str,
    *,
    language: str = "en-IN",
    persona: str = "metamate",
    voice_gender: str = "female",
    config: AgentConfig | None = None,
    allow_english_fallback: bool = True,
) -> tuple[str | None, str]:
    """Synthesize spoken audio as (base64_audio, mime_type) for browser playback."""
    cfg = config or get_agent_config()
    clean_text = text.strip()
    gender = normalize_voice_gender(voice_gender)
    if not clean_text or cfg.mock_mode == "on":
        return None, ""

    # 1. Yoruba / Hausa / Igbo via non-blocking AsyncSpitch with per-language native voices
    if language in {"yo", "ha", "ig"}:
        spitch_key = cfg.spitch_api_key.get_secret_value().strip()
        if spitch_key:
            try:
                voice = spitch_voice_for(language, persona, voice_gender=gender)
                spitch_client = get_async_spitch_client(spitch_key)
                resp = await spitch_client.speech.generate(
                    text=clean_text,
                    language=language,
                    voice=voice,
                    format="mp3",
                )
                audio_bytes = await resp.read()
                return base64.b64encode(audio_bytes).decode("ascii"), "audio/mpeg"
            except Exception as exc:
                logger.warning("Spitch TTS failed (%s)", type(exc).__name__)
        if not allow_english_fallback:
            return None, ""

    # 2. Hindi via Sarvam AI
    if language == "hi":
        sarvam_key = cfg.sarvam_api_key.get_secret_value().strip()
        if sarvam_key:
            try:
                sarvam_client = _get_http_client()
                r = await sarvam_client.post(
                    "https://api.sarvam.ai/text-to-speech",
                    headers={
                        "api-subscription-key": sarvam_key,
                        "Content-Type": "application/json",
                    },
                    json={
                        "inputs": [clean_text],
                        "target_language_code": "hi-IN",
                        "speaker": sarvam_speaker_for(persona, gender),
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
        if not allow_english_fallback:
            return None, ""

    # 3. Deepgram Aura-2 TTS (English / Pidgin / general fallback; retry once on stale keep-alive socket)
    dg_key = cfg.deepgram_api_key.get_secret_value().strip()
    if dg_key:
        model = deepgram_tts_model_for(persona, gender)
        spoken_text = _format_for_tts(clean_text, language)
        for attempt in range(2):
            try:
                dg_client = _get_http_client()
                r = await dg_client.post(
                    f"https://api.deepgram.com/v1/speak?model={model}",
                    headers={
                        "Authorization": f"Token {dg_key}",
                        "Content-Type": "application/json",
                    },
                    json={"text": spoken_text},
                )
                r.raise_for_status()
                content_type = r.headers.get("content-type", "audio/mpeg").split(";")[0].strip()
                return base64.b64encode(r.content).decode("ascii"), content_type
            except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadTimeout) as exc:
                if attempt == 0:
                    _HTTP_CLIENTS.pop(id(asyncio.get_running_loop()), None)
                    continue
                logger.warning("Deepgram TTS failed (%s)", type(exc).__name__)
            except Exception as exc:
                logger.warning("Deepgram TTS failed (%s)", type(exc).__name__)
                break

    return None, ""
