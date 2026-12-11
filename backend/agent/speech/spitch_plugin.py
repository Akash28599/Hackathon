"""Custom async LiveKit STT/TTS plugin wrapper and helpers for Spitch (Yoruba, Hausa, Igbo)."""

from __future__ import annotations

import asyncio
import io
import logging
import os
import wave
from typing import Any, Literal, cast

from livekit.agents import (
    DEFAULT_API_CONNECT_OPTIONS,
    NOT_GIVEN,
    APIConnectOptions,
    LanguageCode,
    NotGivenOr,
    stt,
    tts,
)
from livekit.agents.utils import AudioBuffer

logger = logging.getLogger(__name__)

SpitchVoice = Literal[
    "sade",
    "segun",
    "femi",
    "funmi",
    "amina",
    "aliyu",
    "hasan",
    "zainab",
    "john",
    "jude",
    "lina",
    "lucy",
    "henry",
    "kani",
    "remi",
    "kingsley",
    "ngozi",
    "amara",
    "obinna",
    "ebuka",
    "hana",
    "haile",
    "tena",
    "tesfaye",
    "ufoma",
    "tega",
    "justice",
    "boma",
]

# Verified native per-language female/male voices in spitch.types.speech_generate_params.SpeechGenerateParams
SPITCH_VOICES: dict[str, dict[str, tuple[SpitchVoice, SpitchVoice]]] = {
    "yo": {"female": ("sade", "funmi"), "male": ("segun", "femi")},
    "ha": {"female": ("amina", "zainab"), "male": ("aliyu", "hasan")},
    "ig": {"female": ("ngozi", "amara"), "male": ("obinna", "ebuka")},
}

_ASYNC_SPITCH_CLIENTS: dict[tuple[int, str], Any] = {}


def spitch_voice_for(
    language: str, persona: str = "metamate", voice_gender: str = "female"
) -> SpitchVoice:
    """Return the native Spitch voice for Yoruba (yo), Hausa (ha), or Igbo (ig) by gender."""
    gender = "male" if str(voice_gender).strip().lower() == "male" else "female"
    lang_map = SPITCH_VOICES.get(language, SPITCH_VOICES["yo"])
    pair = lang_map.get(gender, lang_map["female"])
    return pair[0] if persona == "metamate" else pair[1]


def get_async_spitch_client(api_key: str) -> Any:
    """Reuse an AsyncSpitch client per event loop so synthesis and STT never block screencasts."""
    from spitch import AsyncSpitch

    resolved_key = api_key or os.environ.get("SPITCH_API_KEY", "")
    loop_id = id(asyncio.get_running_loop())
    cache_key = (loop_id, resolved_key)
    client = _ASYNC_SPITCH_CLIENTS.get(cache_key)
    if client is None:
        client = AsyncSpitch(api_key=resolved_key, timeout=15.0)
        _ASYNC_SPITCH_CLIENTS[cache_key] = client
    return client


class SpitchSTT(stt.STT[Any]):
    """Async LiveKit STT plugin wrapping AsyncSpitch for yo/ha/ig."""

    def __init__(self, *, api_key: str, language: str = "yo") -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        self._api_key = api_key
        self._language = language

    async def _recognize_impl(
        self,
        buffer: AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.SpeechEvent:
        target_lang = language if isinstance(language, str) else self._language
        wav_bytes = (
            buffer.to_wav_bytes() if hasattr(buffer, "to_wav_bytes") else _pcm_to_wav(buffer)
        )
        client = get_async_spitch_client(self._api_key)
        res = await client.speech.transcribe(
            content=("audio.wav", wav_bytes, "audio/wav"),
            language=target_lang,
        )
        text = str(getattr(res, "text", "") or "").strip()
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[stt.SpeechData(language=LanguageCode(target_lang), text=text)],
        )


class _SpitchChunkedStream(tts.ChunkedStream):
    def __init__(
        self,
        *,
        tts_instance: SpitchTTS,
        input_text: str,
        conn_options: APIConnectOptions,
    ) -> None:
        super().__init__(tts=tts_instance, input_text=input_text, conn_options=conn_options)
        self._spitch_tts = tts_instance

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(
            request_id=f"spitch-{self._spitch_tts.language}",
            sample_rate=self._spitch_tts.sample_rate,
            num_channels=1,
            mime_type="audio/wav",
        )
        client = get_async_spitch_client(self._spitch_tts.api_key)
        resp = await client.speech.generate(
            text=self._input_text,
            language=self._spitch_tts.language,
            voice=cast(SpitchVoice, self._spitch_tts.voice),
            format="wav",
        )
        audio_bytes = await resp.read()
        output_emitter.push(audio_bytes)
        output_emitter.flush()


class SpitchTTS(tts.TTS[Any]):
    """Async LiveKit TTS plugin wrapping Spitch speech synthesis for Yoruba, Hausa, Igbo."""

    def __init__(
        self,
        *,
        api_key: str,
        language: str = "yo",
        voice: str | None = None,
        sample_rate: int = 24000,
    ) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=sample_rate,
            num_channels=1,
        )
        self.api_key = api_key
        self.language = language
        self.voice = voice or spitch_voice_for(language)

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> _SpitchChunkedStream:
        return _SpitchChunkedStream(tts_instance=self, input_text=text, conn_options=conn_options)


def _pcm_to_wav(buffer: Any) -> bytes:
    buf = io.BytesIO()
    frame = buffer[0] if isinstance(buffer, list) else buffer
    sample_rate = int(getattr(frame, "sample_rate", 16000))
    channels = int(getattr(frame, "num_channels", 1))
    data = bytes(getattr(frame, "data", b""))
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(data)
    return buf.getvalue()
