"""Custom LiveKit STT/TTS plugin wrapper for Spitch (Yoruba, Hausa, Igbo)."""

from __future__ import annotations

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


class SpitchSTT(stt.STT[Any]):
    """LiveKit STT plugin wrapping the Spitch Python SDK for yo/ha/ig."""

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
        from spitch import Spitch

        target_lang = language if isinstance(language, str) else self._language
        wav_bytes = (
            buffer.to_wav_bytes() if hasattr(buffer, "to_wav_bytes") else _pcm_to_wav(buffer)
        )
        client = Spitch(api_key=self._api_key or os.environ.get("SPITCH_API_KEY", ""))
        file_obj = io.BytesIO(wav_bytes)
        file_obj.name = "audio.wav"
        res = client.speech.transcribe(content=file_obj, language=target_lang)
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
        from spitch import Spitch

        output_emitter.initialize(
            request_id=f"spitch-{self._spitch_tts.language}",
            sample_rate=self._spitch_tts.sample_rate,
            num_channels=1,
            mime_type="audio/wav",
        )
        client = Spitch(api_key=self._spitch_tts.api_key or os.environ.get("SPITCH_API_KEY", ""))
        resp = client.speech.generate(
            text=self._input_text,
            language=self._spitch_tts.language,
            voice=cast(SpitchVoice, self._spitch_tts.voice),
            format="wav",
        )
        audio_bytes = resp.read()
        output_emitter.push(audio_bytes)
        output_emitter.flush()


class SpitchTTS(tts.TTS[Any]):
    """LiveKit TTS plugin wrapping Spitch speech synthesis for Yoruba, Hausa, Igbo."""

    def __init__(
        self,
        *,
        api_key: str,
        language: str = "yo",
        voice: str = "sade",
        sample_rate: int = 24000,
    ) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=sample_rate,
            num_channels=1,
        )
        self.api_key = api_key
        self.language = language
        self.voice = voice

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
