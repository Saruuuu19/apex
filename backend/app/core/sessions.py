from datetime import datetime
from hashlib import sha256

from fastapi import Response

from app.core.time import utc_now

SESSION_COOKIE_NAME = "__Host-session"


def hash_session_token(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def set_session_cookie(response: Response, token: str, expires_at: datetime) -> None:
    remaining = expires_at - utc_now()
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=max(0, int(remaining.total_seconds())),
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
