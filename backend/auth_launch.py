"""Access4U Utilities launch-token verification + Ramp Assembler session JWTs."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

ALGORITHM = "HS256"
TOKEN_USE_UTILITIES_LAUNCH = "utilities_launch"
TOKEN_USE_SESSION = "ramp_session"

_bearer = HTTPBearer(auto_error=False)


def utilities_launch_secret() -> str:
    return (
        os.environ.get("UTILITIES_LAUNCH_SECRET", "").strip()
        or os.environ.get("ACCESS4U_UTILITIES_LAUNCH_SECRET", "").strip()
    )


def utilities_app_id() -> str:
    return (
        os.environ.get("UTILITIES_APP_ID", "").strip()
        or os.environ.get("ACCESS4U_UTILITIES_APP_ID", "").strip()
        or "ramp_assembler"
    )


def session_secret() -> str:
    """Prefer a dedicated session secret; fall back to the launch secret."""
    dedicated = (
        os.environ.get("SESSION_SECRET", "").strip()
        or os.environ.get("RAMP_ASSEMBLER_SESSION_SECRET", "").strip()
    )
    return dedicated or utilities_launch_secret()


def session_expire_hours() -> int:
    raw = os.environ.get("SESSION_EXPIRE_HOURS", "12").strip()
    try:
        hours = int(raw)
    except ValueError:
        hours = 12
    return max(1, min(hours, 24 * 7))


def auth_required() -> bool:
    """When the launch secret is configured, gate the API behind a session."""
    return bool(utilities_launch_secret())


def verify_utilities_launch_token(token: str) -> dict[str, Any]:
    """
    Verify the short-lived Access4U Utilities launch JWT.

    Expected claims: token_use, app_id, sub, email, role, exp.
    """
    secret = utilities_launch_secret()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Launch auth is not configured (missing UTILITIES_LAUNCH_SECRET).",
        )
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired launch token.",
        ) from exc

    if payload.get("token_use") != TOKEN_USE_UTILITIES_LAUNCH:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not a utilities launch token.",
        )
    expected_app = utilities_app_id()
    if payload.get("app_id") != expected_app:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Launch token is not for this app ({expected_app}).",
        )
    if not payload.get("sub") or not payload.get("email"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Launch token missing required claims.",
        )
    return payload


def create_session_token(*, user_id: str, email: str, role: str) -> tuple[str, int]:
    secret = session_secret()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session auth is not configured.",
        )
    hours = session_expire_hours()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    token = jwt.encode(
        {
            "token_use": TOKEN_USE_SESSION,
            "app_id": utilities_app_id(),
            "sub": str(user_id),
            "email": email,
            "role": role or "",
            "exp": expires_at,
        },
        secret,
        algorithm=ALGORITHM,
    )
    return token, hours * 3600


def decode_session_token(token: str) -> dict[str, Any]:
    secret = session_secret()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session auth is not configured.",
        )
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if payload.get("token_use") != TOKEN_USE_SESSION:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


async def require_session(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Optional[dict[str, Any]]:
    """
    Dependency for protected API routes.

    If UTILITIES_LAUNCH_SECRET is unset, auth is off (local/tests).
    """
    if not auth_required():
        return None
    if credentials is None or not credentials.credentials.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Open Ramp Assembler from the employee portal.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_session_token(credentials.credentials.strip())
    request.state.user = payload
    return payload
