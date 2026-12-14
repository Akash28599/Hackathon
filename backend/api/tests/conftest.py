"""Shared pytest fixtures for MetaMate API tests."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from app.config import Settings


@pytest.fixture
def sample_settings() -> Settings:
    """Return isolated settings without reading external secrets.

    Hosts use the reserved `.invalid` TLD so a test that enters the app lifespan
    (e.g. TestClient) can never reach a real Supabase endpoint.
    """
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=SecretStr(
            "postgresql://postgres:secretpass@db.example.invalid:5432/postgres?sslmode=require"
        ),
        database_pooler_url=SecretStr(
            "postgresql://postgres.ref:secretpass@pooler.example.invalid:5432/postgres?sslmode=require"
        ),
        mock_mode="auto",
        llm_provider="groq",
        demo_pass=SecretStr("super-secret-demo-password"),
        browser_prewarm=False,
    )
