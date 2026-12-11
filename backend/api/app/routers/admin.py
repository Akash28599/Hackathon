"""Admin console login (credentials from ADMIN_EMAIL / ADMIN_PASSWORD in .env)."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.auth import admin_configured, check_admin_credentials, issue_admin_token, require_admin
from app.config import Settings

router = APIRouter(tags=["admin"])

_MAX_FAILURES = 5
_WINDOW_SECONDS = 600
_failures: dict[str, deque[float]] = defaultdict(deque)


class AdminLoginRequest(BaseModel):
    email: str
    password: str


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/api/admin/login")
async def admin_login(body: AdminLoginRequest, request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    if not admin_configured(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin login is not configured. Set ADMIN_EMAIL and ADMIN_PASSWORD in .env.",
        )

    key = _client_key(request)
    now = time.monotonic()
    recent = _failures[key]
    while recent and now - recent[0] > _WINDOW_SECONDS:
        recent.popleft()
    if len(recent) >= _MAX_FAILURES:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Try again in a few minutes.",
        )

    if not check_admin_credentials(settings, body.email, body.password):
        recent.append(now)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )

    recent.clear()
    token, expires_at = issue_admin_token(settings)
    return {"token": token, "expires_at": expires_at, "email": settings.admin_email.strip()}


@router.get("/api/admin/me")
async def admin_me(claims: Annotated[dict[str, Any], Depends(require_admin)]) -> dict[str, Any]:
    return {"email": claims.get("sub"), "expires_at": claims.get("exp")}
