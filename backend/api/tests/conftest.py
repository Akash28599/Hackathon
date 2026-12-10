"""Shared pytest fixtures for MetaMate API tests."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from app.config import Settings


@pytest.fixture
def sample_settings() -> Settings:
    """Return isolated settings without reading external secrets."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=SecretStr(
            "postgresql://postgres:secretpass@db.example.supabase.co:5432/postgres?sslmode=require"
        ),
        database_pooler_url=SecretStr(
            "postgresql://postgres.ref:secretpass@aws-1-ap-northeast-2.pooler.supabase.com:5432/postgres?sslmode=require"
        ),
        mock_mode="auto",
        llm_provider="groq",
        demo_pass=SecretStr("super-secret-demo-password"),
    )
