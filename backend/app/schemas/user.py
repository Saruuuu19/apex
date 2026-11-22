from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.types import UsernameStr


class UserCreate(BaseModel):
    username: UsernameStr
    email: EmailStr
    password: str = Field(min_length=15, max_length=128)


class UserLogin(BaseModel):
    identifier: UsernameStr | EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: UsernameStr
    email: EmailStr
    created_at: datetime

class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: UsernameStr
