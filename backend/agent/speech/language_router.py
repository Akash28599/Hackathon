"""Language metadata and LiveKit STT/TTS provider switching for 6 supported languages."""

from __future__ import annotations

import logging
import re
from typing import Any

from ..config import AgentConfig, get_agent_config
from .sarvam_plugin import SarvamSTT, SarvamTTS
from .spitch_plugin import SpitchSTT, SpitchTTS, spitch_voice_for

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES: dict[str, dict[str, Any]] = {
    "en-NG": {
        "label": "Nigerian English",
        "short": "EN-NG",
        "provider": "deepgram/cartesia",
        "beta": False,
    },
    "en-IN": {
        "label": "Indian English",
        "short": "EN-IN",
        "provider": "deepgram/cartesia",
        "beta": False,
    },
    "pcm": {
        "label": "Nigerian Pidgin",
        "short": "PIDGIN",
        "provider": "deepgram/cartesia",
        "beta": True,
    },
    "yo": {"label": "Yorùbá", "short": "YO", "provider": "spitch", "beta": False},
    "ha": {"label": "Hausa", "short": "HA", "provider": "spitch", "beta": True},
    "ig": {"label": "Igbo", "short": "IG", "provider": "spitch", "beta": True},
    "hi": {"label": "Hindi", "short": "HI", "provider": "sarvam", "beta": True},
}

LANGUAGE_LABELS: dict[str, str] = {
    code: str(meta["label"]) for code, meta in SUPPORTED_LANGUAGES.items()
}

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_YORUBA_CHARS_RE = re.compile(r"[ẹọṣẸỌṢńŃ]|gbọ́|káàrọ̀|báwo")
_IGBO_CHARS_RE = re.compile(r"[ịụṅỊỤṄ]")
_HAUSA_CHARS_RE = re.compile(r"[ɓɗƙƴƁƊƘƳ]")


def _switch_to(lang: str, extra_prefix: str = "") -> str:
    """A request to use ``lang``: "speak / switch to / continue in Yoruba", or "... in Yoruba"
    ending the sentence. A language merely named mid-sentence ("support for Yoruba speakers",
    "for Hausa customers") is not a switch.
    """
    prefixes = "in|to" + (f"|{extra_prefix}" if extra_prefix else "")
    return (
        r"(?:speak|reply|talk|continue|answer|respond|explain|switch(?:\s+to)?|change\s+to)"
        rf"\s+(?:(?:in|to|with\s+me\s+in)\s+)?{lang}\b"
        rf"|\b(?:{prefixes})\s+{lang}(?=\s*(?:please|abeg|biko|now|too)?\s*[.!?]*\s*$)"
    )


_LANGUAGE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "hi",
        re.compile(
            r"\b(?:namaste|namaskar|kaise\s+hai|kya\s+hai|kitna\s+hai|batao|dikhao|samjhao|kripya|chahiye)\b"
            rf"|{_switch_to('hindi')}",
            re.IGNORECASE,
        ),
    ),
    (
        "yo",
        re.compile(
            r"\b(?:bawo\s+ni|e\s+kaaro|e\s+kaabo|se\s+o\s+le|mo\s+fe|fi\s+han\s+mi|jowo|odabo|o\s+se|n[ií]\s+yor[uù]b[aá])\b"
            rf"|{_switch_to('yor[uù]b[aá]')}",
            re.IGNORECASE,
        ),
    ),
    (
        "ig",
        re.compile(
            r"\b(?:kedu|ndewo|biko|daalu|nnoo|imela|gosi\s+m|asụsụ\s+igbo)\b"
            rf"|{_switch_to('igbo')}",
            re.IGNORECASE,
        ),
    ),
    (
        "ha",
        re.compile(
            r"\b(?:sannu|ina\s+kwana|yaya\s+aiki|barka\s+da|nagode|nuna\s+mini|don\s+allah)\b"
            rf"|{_switch_to('hausa', extra_prefix='a')}",
            re.IGNORECASE,
        ),
    ),
    (
        "pcm",
        re.compile(
            # "How far" only as the Pidgin greeting, not "how far back does reporting go?"
            r"\b(?:abeg|wetin|no\s+wahala|dey\s+work|na\s+how\s+much|make\s+i|make\s+we|wan\s+see"
            r"|wan\s+check|sharp\s+sharp|una|dis\s+app)\b"
            r"|\bhow\s+far\b(?=\s*(?:[,!?.]|$|o\b|boss\b|my\s+guy\b|bros?\b|sis\b))"
            rf"|{_switch_to('pidgin')}",
            re.IGNORECASE,
        ),
    ),
    ("en-NG", re.compile(r"\b(?:nigerian\s+english|switch\s+to\s+en-ng)\b", re.IGNORECASE)),
    (
        "en-IN",
        re.compile(
            r"\b(?:back\s+to\s+english|speak\s+english|in\s+english|indian\s+english|switch\s+to\s+en-in)\b",
            re.IGNORECASE,
        ),
    ),
)


def detect_utterance_language(text: str, *, current_lang: str = "en-IN") -> str | None:
    """Detect code-switching in an utterance without dropdown interaction; None if unchanged."""
    clean = text.strip()
    if not clean:
        return None

    detected: str | None = None
    if _DEVANAGARI_RE.search(clean):
        detected = "hi"
    elif _IGBO_CHARS_RE.search(clean):
        # Before Yoruba: Igbo also writes ọ, but ị / ụ / ṅ are Igbo only.
        detected = "ig"
    elif _YORUBA_CHARS_RE.search(clean):
        detected = "yo"
    elif _HAUSA_CHARS_RE.search(clean):
        detected = "ha"
    else:
        for code, pat in _LANGUAGE_PATTERNS:
            if pat.search(clean):
                detected = code
                break

    if not detected or detected == current_lang:
        return None
    return detected


_MALE_VOICE_RE = re.compile(
    r"\b(?:male|man|boy|guy|gentleman|masculine)\s+voice\b"
    r"|\bvoice\s+(?:to|in|as)\s+(?:a\s+)?(?:male|man|guy)\b"
    r"|\b(?:sound|speak|talk)\s+(?:like\s+a|in\s+a|with\s+a)\s+(?:male|man|guy)\b",
    re.IGNORECASE,
)
_FEMALE_VOICE_RE = re.compile(
    r"\b(?:female|woman|girl|lady|feminine)\s+voice\b"
    r"|\bvoice\s+(?:to|in|as)\s+(?:a\s+)?(?:female|woman|girl|lady)\b"
    r"|\b(?:sound|speak|talk)\s+(?:like\s+a|in\s+a|with\s+a)\s+(?:female|woman|girl|lady)\b",
    re.IGNORECASE,
)


def normalize_voice_gender(gender: str | None) -> str:
    return "male" if str(gender or "").strip().lower() == "male" else "female"


def deepgram_tts_model_for(persona: str = "metamate", voice_gender: str = "female") -> str:
    """Return verified Deepgram Aura-2 voice model matching persona and gender."""
    if normalize_voice_gender(voice_gender) == "male":
        return "aura-2-apollo-en" if persona == "metamate" else "aura-2-arcas-en"
    return "aura-2-andromeda-en" if persona == "metamate" else "aura-2-luna-en"


def sarvam_speaker_for(persona: str = "metamate", voice_gender: str = "female") -> str:
    """Return a Sarvam Bulbul v3 Hindi speaker for the persona and gender (v1 voices are retired)."""
    if normalize_voice_gender(voice_gender) == "male":
        return "rahul" if persona == "metamate" else "aditya"
    return "priya" if persona == "metamate" else "neha"


def detect_voice_gender_preference(text: str, *, current_gender: str = "female") -> str | None:
    """Detect user request to switch agent speaking voice gender; None if unchanged."""
    clean = text.strip()
    if not clean:
        return None
    curr = normalize_voice_gender(current_gender)
    requested: str | None = None
    if _FEMALE_VOICE_RE.search(clean):
        requested = "female"
    elif _MALE_VOICE_RE.search(clean):
        requested = "male"
    if not requested or requested == curr:
        return None
    return requested


def build_speech_engines(
    language: str,
    *,
    agent_persona: str = "metamate",
    voice_gender: str = "female",
    config: AgentConfig | None = None,
) -> tuple[Any, Any]:
    """Return (stt_plugin, tts_plugin) for the requested language, persona, and gender."""
    cfg = config or get_agent_config()
    code = language if language in SUPPORTED_LANGUAGES else "en-IN"
    gender = normalize_voice_gender(voice_gender)

    if code in {"yo", "ha", "ig"}:
        spitch_key = cfg.spitch_api_key.get_secret_value().strip()
        if spitch_key:
            voice = spitch_voice_for(code, agent_persona, voice_gender=gender)
            return SpitchSTT(api_key=spitch_key, language=code), SpitchTTS(
                api_key=spitch_key, language=code, voice=voice
            )
        logger.warning(
            "SPITCH_API_KEY missing for %s; falling back to default speech/captions", code
        )

    if code == "hi":
        sarvam_key = cfg.sarvam_api_key.get_secret_value().strip()
        if sarvam_key:
            speaker = sarvam_speaker_for(agent_persona, gender)
            return SarvamSTT(api_key=sarvam_key), SarvamTTS(api_key=sarvam_key, speaker=speaker)
        logger.warning("SARVAM_API_KEY missing for Hindi; falling back to default speech/captions")

    stt_plugin: Any = None
    tts_plugin: Any = None
    dg_key = cfg.deepgram_api_key.get_secret_value().strip()
    if dg_key:
        try:
            from livekit.plugins import deepgram

            if code in {"en-NG", "en"} and hasattr(deepgram, "STTv2"):
                stt_plugin = deepgram.STTv2(
                    model="flux-general-en",
                    eot_threshold=0.7,
                    eot_timeout_ms=5000,
                    api_key=dg_key,
                )
            else:
                dg_lang = "en-IN" if code == "en-IN" else "en"
                stt_plugin = deepgram.STT(api_key=dg_key, language=dg_lang)
        except Exception as exc:
            logger.warning("Deepgram STT init failed (%s)", type(exc).__name__)
    elif cfg.has_livekit():
        try:
            from livekit.agents import inference

            stt_plugin = inference.STT(
                "deepgram/nova-3",
                language="en",
                api_key=cfg.livekit_api_key.get_secret_value(),
                api_secret=cfg.livekit_api_secret.get_secret_value(),
            )
        except Exception as exc:
            logger.warning("LiveKit Inference STT init failed (%s)", type(exc).__name__)

    cartesia_key = cfg.cartesia_api_key.get_secret_value().strip()
    el_key = cfg.elevenlabs_api_key.get_secret_value().strip()
    if cartesia_key:
        try:
            from livekit.plugins import cartesia

            # Distinct voice IDs for MetaMate vs Ava
            voice_id = (
                "a0e99841-438c-4a64-b679-ae501e7d6091"
                if agent_persona == "metamate"
                else "79a125e8-cd45-4c13-8a67-188112f4dd22"
            )
            tts_plugin = cartesia.TTS(api_key=cartesia_key, voice=voice_id)
        except Exception as exc:
            logger.warning("Cartesia TTS init failed (%s)", type(exc).__name__)
    elif el_key:
        try:
            from livekit.plugins import elevenlabs

            tts_plugin = elevenlabs.TTS(api_key=el_key)
        except Exception as exc:
            logger.warning("ElevenLabs TTS init failed (%s)", type(exc).__name__)
    elif dg_key:
        try:
            from livekit.plugins import deepgram

            voice_model = deepgram_tts_model_for(agent_persona, gender)
            tts_plugin = deepgram.TTS(model=voice_model, api_key=dg_key)
        except Exception as exc:
            logger.warning("Deepgram TTS init failed (%s)", type(exc).__name__)
    elif cfg.has_livekit():
        try:
            from livekit.agents import inference

            tts_plugin = inference.TTS(
                "cartesia/sonic-3",
                language="en",
                api_key=cfg.livekit_api_key.get_secret_value(),
                api_secret=cfg.livekit_api_secret.get_secret_value(),
            )
        except Exception as exc:
            logger.warning("LiveKit Inference TTS init failed (%s)", type(exc).__name__)

    return stt_plugin, tts_plugin
