"""Typed environment configuration and mock-mode detection for MetaMate API."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

MockMode = Literal["auto", "on", "off"]

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _has_secret(value: SecretStr | str | None) -> bool:
    if value is None:
        return False
    raw = value.get_secret_value() if isinstance(value, SecretStr) else value
    return bool(raw.strip())


class Settings(BaseSettings):
    """Application settings loaded from environment variables and repo-root `.env`."""

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: SecretStr = SecretStr("")
    database_pooler_url: SecretStr = SecretStr("")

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
    gemini_model: str = ""
    openrouter_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    azure_ai_base_url: str = ""
    azure_ai_api_key: SecretStr = SecretStr("")
    claude_fast_model: str = "claude-haiku-5-5"
    claude_smart_model: str = "claude-sonnet-5-5"

    # Speech
    deepgram_api_key: SecretStr = SecretStr("")
    cartesia_api_key: SecretStr = SecretStr("")
    elevenlabs_api_key: SecretStr = SecretStr("")
    spitch_api_key: SecretStr = SecretStr("")
    sarvam_api_key: SecretStr = SecretStr("")

    # Handoff & messaging
    slack_webhook_url: SecretStr = SecretStr("")
    # Google Calendar is read with an API key (no service account): teammates' calendars must be
    # shared publicly with at least "See only free/busy". Bookings are stored in our database.
    google_calendar_api_key: SecretStr = SecretStr("")
    google_calendar_ids: str = ""
    resend_api_key: SecretStr = SecretStr("")
    email_from: str = ""

    # Admin console login (Setup / Team Console / Analytics) + post-call report emails
    admin_email: str = ""
    admin_password: SecretStr = SecretStr("")
    admin_session_secret: SecretStr = SecretStr("")  # optional; derived from password if empty
    admin_session_hours: int = 12
    admin_report_emails: str = ""  # comma-separated; defaults to ADMIN_EMAIL
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_use_ssl: bool = False  # True for port 465; otherwise STARTTLS

    # Demo product (never expose demo_pass to LLM/UI/logs)
    demo_app_url: str = "http://localhost:3001"
    demo_user: str = "demo@orbitcrm.test"
    demo_pass: SecretStr = SecretStr("")
    demo_reset_token: SecretStr = SecretStr("")
    # Launch Chromium at startup so the first call's product screen does not wait for it.
    browser_prewarm: bool = True

    # App behavior
    mock_mode: MockMode = "auto"
    api_url: str = "http://localhost:8000"
    web_url: str = "http://localhost:3000"
    app_timezone: str = "Asia/Kolkata"
    prospect_timezone: str = "Africa/Lagos"
    default_currency: str = "NGN"

    def _active_llm_key_present(self) -> tuple[str, bool]:
        provider = self.llm_provider.strip().lower()
        if provider == "anthropic":
            ok = _has_secret(self.anthropic_api_key) or (
                _has_secret(self.azure_ai_api_key) and bool(self.azure_ai_base_url.strip())
            )
            return "ANTHROPIC_API_KEY/AZURE_AI_API_KEY", ok
        mapping: dict[str, tuple[str, SecretStr]] = {
            "groq": ("GROQ_API_KEY", self.groq_api_key),
            "gemini": ("GEMINI_API_KEY", self.gemini_api_key),
            "openrouter": ("OPENROUTER_API_KEY", self.openrouter_api_key),
        }
        env_name, secret = mapping.get(provider, ("GROQ_API_KEY", self.groq_api_key))
        return env_name, _has_secret(secret)

    def mocked_services(self) -> dict[str, bool]:
        """Return whether each external integration is running in mock mode."""
        if self.mock_mode == "on":
            return {"llm": True, "livekit": True, "speech": True, "slack": True}
        if self.mock_mode == "off":
            return {"llm": False, "livekit": False, "speech": False, "slack": False}

        _, llm_ok = self._active_llm_key_present()
        livekit_ok = (
            bool(self.livekit_url.strip())
            and _has_secret(self.livekit_api_key)
            and _has_secret(self.livekit_api_secret)
        )
        speech_ok = (
            any(
                _has_secret(k)
                for k in (
                    self.deepgram_api_key,
                    self.cartesia_api_key,
                    self.elevenlabs_api_key,
                    self.spitch_api_key,
                    self.sarvam_api_key,
                )
            )
            or livekit_ok
        )
        slack_ok = _has_secret(self.slack_webhook_url)
        return {
            "llm": not llm_ok,
            "livekit": not livekit_ok,
            "speech": not speech_ok,
            "slack": not slack_ok,
        }

    def log_mock_warnings(self, target_logger: logging.Logger) -> list[str]:
        """Log one clear warning per missing service key when MOCK_MODE=auto."""
        warnings: list[str] = []
        if self.mock_mode == "on":
            msg = "MOCK_MODE=on – all external services forced to mock mode"
            target_logger.warning(msg)
            return [msg]
        if self.mock_mode == "off":
            return []

        mocked = self.mocked_services()
        llm_env_name, _ = self._active_llm_key_present()
        if mocked["llm"]:
            warnings.append(f"{llm_env_name} missing – using mock LLM")
        if mocked["livekit"]:
            warnings.append("LIVEKIT keys missing – using mock LiveKit")
        if mocked["speech"]:
            warnings.append("Speech API keys missing – using mock STT/TTS")
        if mocked["slack"]:
            warnings.append("SLACK_WEBHOOK_URL missing – using mock Slack")

        for msg in warnings:
            target_logger.warning(msg)
        return warnings


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
