"""Admin console authentication: env-configured credentials + stateless signed session tokens.

Credentials come from ADMIN_EMAIL / ADMIN_PASSWORD. A successful login returns a bearer token
`<b64 payload>.<b64 hmac-sha256>` that expires after ADMIN_SESSION_HOURS. HTTP routes read it
from `Authorization: Bearer`, WebSocket routes from the `token` query parameter (browsers
cannot set headers on WebSockets).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from fastapi import HTTPException, WebSocketException, status
from starlette.requests import HTTPConnection
from starlette.websockets import WebSocket

from app.config import Settings


def admin_configured(settings: Settings) -> bool:
    return bool(settings.admin_email.strip() and settings.admin_password.get_secret_value())


def _signing_key(settings: Settings) -> bytes:
    explicit = settings.admin_session_secret.get_secret_value().strip()
    if explicit:
        return explicit.encode()
    # Derived key: changing ADMIN_PASSWORD invalidates every outstanding session.
    material = f"metamate-admin:{settings.admin_email.strip().lower()}:{settings.admin_password.get_secret_value()}"
    return hashlib.sha256(material.encode()).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def check_admin_credentials(settings: Settings, email: str, password: str) -> bool:
    if not admin_configured(settings):
        return False
    email_ok = hmac.compare_digest(
        email.strip().lower().encode(), settings.admin_email.strip().lower().encode()
    )
    pass_ok = hmac.compare_digest(
        password.encode(), settings.admin_password.get_secret_value().encode()
    )
    return email_ok and pass_ok


def issue_admin_token(settings: Settings) -> tuple[str, int]:
    expires_at = int(time.time()) + max(1, settings.admin_session_hours) * 3600
    payload = _b64(
        json.dumps({"sub": settings.admin_email.strip().lower(), "exp": expires_at}).encode()
    )
    sig = _b64(hmac.new(_signing_key(settings), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}", expires_at


def verify_admin_token(settings: Settings, token: str) -> dict[str, Any] | None:
    if not token or not admin_configured(settings) or "." not in token:
        return None
    payload, sig = token.rsplit(".", 1)
    expected = _b64(hmac.new(_signing_key(settings), payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        claims = json.loads(_unb64(payload))
    except (ValueError, json.JSONDecodeError):
        return None
    if int(claims.get("exp", 0)) < time.time():
        return None
    if claims.get("sub") != settings.admin_email.strip().lower():
        return None
    return dict(claims)


def _token_from(conn: HTTPConnection) -> str:
    auth = conn.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return conn.query_params.get("token", "")


async def require_admin(conn: HTTPConnection) -> dict[str, Any]:
    """FastAPI dependency guarding admin HTTP routes and WebSockets."""
    settings: Settings = conn.app.state.settings
    claims = verify_admin_token(settings, _token_from(conn))
    if claims is not None:
        return claims
    if isinstance(conn, WebSocket) or conn.scope.get("type") == "websocket":
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION, reason="Admin login required"
        )
    detail = "Admin login required" if admin_configured(settings) else "Admin login not configured"
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )
