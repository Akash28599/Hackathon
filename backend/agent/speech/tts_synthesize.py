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


_MP3_BITRATES_KBPS = {
    1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
_MP3_SAMPLE_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _mp3_seconds(data: bytes) -> float:
    """Sum the durations of the MPEG Layer III frames in ``data`` (constant or variable bitrate)."""
    pos, total = 0, 0.0
    if data[:3] == b"ID3" and len(data) >= 10:
        pos = 10 + ((data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9])
    while pos + 4 <= len(data):
        b1, b2 = data[pos + 1], data[pos + 2]
        version, layer = (b1 >> 3) & 0x3, (b1 >> 1) & 0x3
        bitrate_idx, rate_idx = (b2 >> 4) & 0xF, (b2 >> 2) & 0x3
        if (
            data[pos] != 0xFF
            or (b1 & 0xE0) != 0xE0
            or version == 1
            or layer != 1
            or bitrate_idx in (0, 15)
            or rate_idx == 3
        ):
            pos += 1
            continue
        rate = _MP3_SAMPLE_RATES[version][rate_idx]
        bitrate = _MP3_BITRATES_KBPS[1 if version == 3 else 2][bitrate_idx] * 1000
        frame_len = int((144 if version == 3 else 72) * bitrate / rate) + ((b2 >> 1) & 0x1)
        if frame_len <= 4:
            pos += 1
            continue
        total += (1152 if version == 3 else 576) / rate
        pos += frame_len
    return total


def audio_duration_seconds(audio_b64: str | None, mime: str) -> float | None:
    """Playing time of a synthesized clip (MP3 or PCM WAV), or None when it cannot be read."""
    if not audio_b64:
        return None
    try:
        raw = base64.b64decode(audio_b64)
    except ValueError:
        return None
    kind = mime.lower()
    if "mpeg" in kind or "mp3" in kind:
        seconds = _mp3_seconds(raw)
        return seconds if seconds > 0 else None
    if "wav" in kind and len(raw) > 44 and raw[:4] == b"RIFF":
        byte_rate = int.from_bytes(raw[28:32], "little")
        return (len(raw) - 44) / byte_rate if byte_rate else None
    return None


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
    allow_english_fallback: bool = False,
) -> tuple[str | None, str]:
    """Synthesize spoken audio as (base64_audio, mime_type) for browser playback.

    Yoruba, Hausa, Igbo and Hindi need their own voice (Spitch, Sarvam). Without it this
    returns no audio rather than an English voice reading the text: the browser then shows
    captions (or uses its own Hindi voice).
    """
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
                        "model": "bulbul:v3",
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
