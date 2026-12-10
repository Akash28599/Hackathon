"""Custom LiveKit STT/TTS plugin wrapper for Sarvam AI (Hindi)."""

from __future__ import annotations

import base64
import io
import wave
from typing import Any

import httpx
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


class SarvamSTT(stt.STT[Any]):
    """LiveKit STT plugin for Sarvam AI Saaras (Hindi / Hinglish)."""

    def __init__(self, *, api_key: str, language_code: str = "hi-IN") -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        self._api_key = api_key
        self._language_code = language_code

    async def _recognize_impl(
        self,
        buffer: AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.SpeechEvent:
        target_lang = language if isinstance(language, str) else self._language_code
        wav_bytes = buffer.to_wav_bytes() if hasattr(buffer, "to_wav_bytes") else _to_wav(buffer)
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": self._api_key},
                files={"file": ("audio.wav", wav_bytes, "audio/wav")},
                data={"model": "saaras:v4", "language_code": target_lang},
            )
            resp.raise_for_status()
            text = str(resp.json().get("transcript", "")).strip()
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[stt.SpeechData(language=LanguageCode(target_lang), text=text)],
        )


class _SarvamChunkedStream(tts.ChunkedStream):
    def __init__(
        self,
        *,
        tts_instance: SarvamTTS,
        input_text: str,
        conn_options: APIConnectOptions,
    ) -> None:
        super().__init__(tts=tts_instance, input_text=input_text, conn_options=conn_options)
        self._sarvam = tts_instance

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(
            request_id="sarvam-hi",
            sample_rate=self._sarvam.sample_rate,
            num_channels=1,
            mime_type="audio/wav",
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.sarvam.ai/text-to-speech",
                headers={
                    "api-subscription-key": self._sarvam.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "inputs": [self._input_text],
                    "target_language_code": "hi-IN",
                    "speaker": self._sarvam.speaker,
                    "speech_sample_rate": self._sarvam.sample_rate,
                    "model": "bulbul:v1",
                },
            )
            resp.raise_for_status()
            audios = resp.json().get("audios", [])
        if audios:
            output_emitter.push(base64.b64decode(audios[0]))
        output_emitter.flush()


class SarvamTTS(tts.TTS[Any]):
    """LiveKit TTS plugin for Sarvam AI Bulbul (Hindi)."""

    def __init__(
        self,
        *,
        api_key: str,
        speaker: str = "anant",
        sample_rate: int = 24000,
    ) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=sample_rate,
            num_channels=1,
        )
        self.api_key = api_key
        self.speaker = speaker

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> _SarvamChunkedStream:
        return _SarvamChunkedStream(tts_instance=self, input_text=text, conn_options=conn_options)


def _to_wav(buffer: Any) -> bytes:
    buf = io.BytesIO()
    frame = buffer[0] if isinstance(buffer, list) else buffer
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(int(getattr(frame, "num_channels", 1)))
        wf.setsampwidth(2)
        wf.setframerate(int(getattr(frame, "sample_rate", 16000)))
        wf.writeframes(bytes(getattr(frame, "data", b"")))
    return buf.getvalue()
