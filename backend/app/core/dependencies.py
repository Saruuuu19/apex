from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Response, status
from fastapi.security import APIKeyCookie
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.sessions import (
    SESSION_COOKIE_NAME,
    hash_session_token,
    set_session_cookie,
)
from app.database import get_db
from app.models.auth_session import AuthSession
from app.models.user import User

session_cookie = APIKeyCookie(name=SESSION_COOKIE_NAME, auto_error=False)


def credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired session.",
        headers={"WWW-Authenticate": "APIKey"},
    )


def get_current_session(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Depends(session_cookie)],
) -> AuthSession:
    if not token:
        raise credentials_exception()

    token_hash = hash_session_token(token)
    session = db.get(AuthSession, token_hash)
    if session is None:
        raise credentials_exception()

    now = datetime.now(UTC).replace(tzinfo=None)
    absolute_expiry = session.created_at + timedelta(
        days=settings.SESSION_ABSOLUTE_DAYS
    )
    expires_at = min(session.expires_at, absolute_expiry)
    if expires_at <= now:
        raise credentials_exception()

    idle_window = timedelta(days=settings.SESSION_IDLE_DAYS)
    renew_before = now + idle_window / 2
    new_expiry = min(now + idle_window, absolute_expiry)
    if expires_at < renew_before and new_expiry > expires_at:
        renewed_until = db.execute(
            update(AuthSession)
            .where(
                AuthSession.token_hash == token_hash,
                AuthSession.expires_at > now,
                AuthSession.expires_at < min(renew_before, new_expiry),
            )
            .values(expires_at=new_expiry)
            .returning(AuthSession.expires_at)
        ).scalar_one_or_none()
        db.commit()

        # Reload in case a concurrent logout removed the session.
        session = db.scalar(
            select(AuthSession).where(AuthSession.token_hash == token_hash)
        )
        if session is None:
            raise credentials_exception()
        if renewed_until is not None:
            set_session_cookie(response, token, renewed_until)

    return session


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    session: Annotated[AuthSession, Depends(get_current_session)],
) -> User:
    user = db.get(User, session.user_id)
    if user is None:
        raise credentials_exception()
    return user
