import secrets
from datetime import UTC, datetime, timedelta
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pwdlib import PasswordHash
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user, session_cookie
from app.core.sessions import (
    SESSION_COOKIE_NAME,
    hash_session_token,
    set_session_cookie,
)
from app.database import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.schemas.user import UserCreate, UserLogin, UserResponse

router = APIRouter(prefix="/auth", tags=["User"])

POSTGRES_UNIQUE_VIOLATION = "23505"
password_hasher = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = password_hasher.hash("unused login password")


def verify_password(submitted_password: str, hashed_password: str) -> bool:
    return password_hasher.verify(submitted_password, hashed_password)


def registration_conflict() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Username or email already in use.",
    )


@router.post(
    "/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
def register(user: UserCreate, db: Annotated[Session, Depends(get_db)]):
    # Accounts created before email normalization may still have mixed-case addresses.
    existing_id = db.scalar(
        select(User.id).where(func.lower(User.email) == user.email).limit(1)
    )
    if existing_id is not None:
        raise registration_conflict()

    hashed_password = password_hasher.hash(user.password)

    account = User(
        username=user.username, email=user.email, hashed_password=hashed_password
    )

    db.add(account)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        is_unique_violation = (
            getattr(exc.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_UNIQUE
            or getattr(exc.orig, "sqlstate", None) == POSTGRES_UNIQUE_VIOLATION
        )
        if not is_unique_violation:
            raise
        raise registration_conflict() from exc
    return account


@router.post("/login", response_model=UserResponse, status_code=status.HTTP_200_OK)
def log_in(
    user: UserLogin,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
):
    if "@" in user.identifier:
        match = func.lower(User.email) == user.identifier
    else:
        match = User.username == user.identifier

    accounts = db.scalars(select(User).where(match).limit(2)).all()
    account = accounts[0] if len(accounts) == 1 else None
    stored_hash = account.hashed_password if account else None
    password_valid = verify_password(user.password, stored_hash or DUMMY_PASSWORD_HASH)
    if account is None or not stored_hash or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC).replace(tzinfo=None)
    lifetime_days = min(settings.SESSION_IDLE_DAYS, settings.SESSION_ABSOLUTE_DAYS)
    expires_at = now + timedelta(days=lifetime_days)
    db.add(
        AuthSession(
            token_hash=hash_session_token(token),
            user_id=account.id,
            created_at=now,
            expires_at=expires_at,
            user_agent=request.headers.get("user-agent"),
        )
    )
    db.commit()
    set_session_cookie(response, token, expires_at)
    return account


@router.get("/me", response_model=UserResponse)
def read_current_user(
    response: Response,
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def log_out(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Depends(session_cookie)],
) -> None:
    if token:
        token_hash = hash_session_token(token)
        db.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash))
        db.commit()
        response.delete_cookie(
            SESSION_COOKIE_NAME, path="/", secure=True, httponly=True, samesite="lax"
        )
