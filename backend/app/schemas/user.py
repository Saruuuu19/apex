from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.schemas.types import UsernameStr

NormalizedEmail = Annotated[EmailStr, AfterValidator(str.lower)]


class UserCreate(BaseModel):
    username: UsernameStr
    email: NormalizedEmail
    password: str = Field(min_length=15, max_length=128)


class UserLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: UsernameStr | NormalizedEmail
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: UsernameStr
    email: EmailStr
    created_at: datetime


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: UsernameStr
