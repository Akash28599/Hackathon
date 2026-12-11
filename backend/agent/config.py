"""Configuration, model pricing, and provider fallback configuration for MetaMate Agent."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

MockMode = Literal["auto", "on", "off"]
_REPO_ROOT = Path(__file__).resolve().parents[2]

# Estimated USD per 1M tokens (input, output). Free tiers are $0.00.
MODEL_COSTS_PER_1M: dict[str, tuple[float, float]] = {
    "qwen/qwen3.8-27b": (0.0, 0.0),
    "openai/gpt-oss-120b": (0.0, 0.0),
    "llama-3.1-8b-instant": (0.0, 0.0),
    "gemini-2.5-flash": (0.0, 0.0),
    "gemini-2.0-flash": (0.0, 0.0),
    "openrouter/free": (0.0, 0.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "mock-llm": (0.0, 0.0),
}


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Compute estimated USD cost from token counts and configured pricing."""
    in_price, out_price = MODEL_COSTS_PER_1M.get(model, (0.0, 0.0))
    cost = (prompt_tokens / 1_000_000.0) * in_price + (completion_tokens / 1_000_000.0) * out_price
    return round(cost, 6)


def _has_secret(secret: SecretStr | str | None) -> bool:
    if secret is None:
        return False
    val = secret.get_secret_value() if isinstance(secret, SecretStr) else secret
    return bool(val.strip())


class AgentConfig(BaseSettings):
    """Environment configuration for LiveKit worker, LLMs, speech, browser, and handoffs."""

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LiveKit
    livekit_url: str = ""
    livekit_api_key: SecretStr = SecretStr("")
    livekit_api_secret: SecretStr = SecretStr("")

    # LLM providers
    llm_provider: str = "groq"
    groq_api_key: SecretStr = SecretStr("")
    groq_fast_model: str = "qwen/qwen3.8-27b"
    groq_smart_model: str = "openai/gpt-oss-120b"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-2.5-flash"
    openrouter_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    azure_ai_base_url: str = ""
    azure_ai_api_key: SecretStr = SecretStr("")
    claude_fast_model: str = "claude-haiku-5-5"
    claude_smart_model: str = "claude-sonnet-5-5"

    # Speech
    deepgram_api_key: SecretStr = SecretStr("")
    nvidia_api_key: SecretStr = SecretStr("")
    nvidia_llm_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    stt_provider: str = "deepgram"
    cartesia_api_key: SecretStr = SecretStr("")
    elevenlabs_api_key: SecretStr = SecretStr("")
    agent_voice: str = "female"
    spitch_api_key: SecretStr = SecretStr("")
    sarvam_api_key: SecretStr = SecretStr("")

    # Handoff & integrations
    slack_webhook_url: SecretStr = SecretStr("")
    # Teams channel "Workflows" webhook (Post to a channel when a webhook request is received)
    teams_webhook_url: SecretStr = SecretStr("")
    # Google Calendar is read with an API key (no service account): teammates' calendars must be
    # shared publicly with at least "See only free/busy". Bookings are stored in our database.
    google_calendar_api_key: SecretStr = SecretStr("")
    google_calendar_ids: str = ""
    resend_api_key: SecretStr = SecretStr("")
    email_from: str = ""

    # Demo product (never expose demo_pass to LLM/UI/logs)
    demo_app_url: str = "http://localhost:3001"
    demo_user: str = "demo@orbitcrm.test"
    demo_pass: SecretStr = SecretStr("")
    demo_reset_token: SecretStr = SecretStr("")

    # App
    mock_mode: MockMode = "auto"
    api_url: str = "http://localhost:8000"
    web_url: str = "http://localhost:3000"
    # Where MetaMate's own web app is served, besides web_url (comma-separated). When a
    # prospect asks MetaMate to demo itself, these open its curated self-demo map.
    metamate_site_urls: str = "https://web-production-edbbfec1.up.railway.app"
    admin_email: str = ""
    admin_password: SecretStr = SecretStr("")
    app_timezone: str = "Asia/Kolkata"
    prospect_timezone: str = "Africa/Lagos"
    default_currency: str = "NGN"

    def available_llm_providers(self) -> list[str]:
        """Return ordered list of providers that have API keys configured."""
        if self.mock_mode == "on":
            return ["mock"]

        preferred = self.llm_provider.strip().lower()
        candidates = [preferred, "groq", "gemini", "openrouter", "anthropic"]
        seen: list[str] = []
        key_present = {
            "groq": _has_secret(self.groq_api_key),
            "gemini": _has_secret(self.gemini_api_key),
            "openrouter": _has_secret(self.openrouter_api_key),
            "anthropic": _has_secret(self.anthropic_api_key)
            or (_has_secret(self.azure_ai_api_key) and bool(self.azure_ai_base_url.strip())),
        }
        for name in candidates:
            if name in key_present and name not in seen and key_present[name]:
                seen.append(name)

        if self.mock_mode == "auto":
            seen.append("mock")
        return seen

    def has_livekit(self) -> bool:
        return (
            self.mock_mode != "on"
            and bool(self.livekit_url.strip())
            and _has_secret(self.livekit_api_key)
            and _has_secret(self.livekit_api_secret)
        )

    def log_startup_warnings(self, target_logger: logging.Logger) -> None:
        if self.mock_mode == "on":
            target_logger.warning("MOCK_MODE=on – agent using mock LLM/speech/handoffs")
            return
        if self.mock_mode == "auto":
            if not _has_secret(self.groq_api_key):
                target_logger.warning("GROQ_API_KEY missing – using mock/fallback LLM")
            if not self.has_livekit():
                target_logger.warning("LIVEKIT keys missing – using mock LiveKit bridge")
            if not _has_secret(self.spitch_api_key):
                target_logger.warning("SPITCH_API_KEY missing – Yoruba/Hausa/Igbo speech mocked")
            if not _has_secret(self.sarvam_api_key):
                target_logger.warning("SARVAM_API_KEY missing – Hindi speech mocked")
            if not _has_secret(self.slack_webhook_url):
                target_logger.warning("SLACK_WEBHOOK_URL missing – using mock Slack cards")
            if not _has_secret(self.teams_webhook_url):
                target_logger.warning("TEAMS_WEBHOOK_URL missing – using mock Teams alerts")
            if not _has_secret(self.google_calendar_api_key):
                target_logger.warning(
                    "GOOGLE_CALENDAR_API_KEY missing – scheduling uses team roster + booked meetings only"
                )
            if self.stt_provider.strip().lower() == "nvidia":
                target_logger.info(
                    "STT_PROVIDER=nvidia configured – WebSocket STT using Deepgram Nova-3 live fallback"
                )


@lru_cache
def get_agent_config() -> AgentConfig:
    """Return cached AgentConfig."""
    return AgentConfig()
