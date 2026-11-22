from sqlite3 import SQLITE_CONSTRAINT_UNIQUE
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.user import UserCreate, UserResponse

router = APIRouter(prefix="/auth", tags=["User"])

password_hasher = PasswordHash.recommended()

def verify_password(submitted_password: str, hashed_password: str) -> bool:
    return password_hasher.verify(submitted_password, hashed_password)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    user: UserCreate,
    db: Annotated[Session, Depends(get_db)]
):
    hashed_password = password_hasher.hash(user.password)

    account = User(
        username = user.username,
        email = user.email,
        hashed_password = hashed_password
    )

    db.add(account)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlite_errorcode", None) != SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already in use.",
        ) from exc
    return account
