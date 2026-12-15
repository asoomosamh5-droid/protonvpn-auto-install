from datetime import datetime
from typing import Optional

from pydantic import AliasChoices, BaseModel, EmailStr, Field, field_validator


def _check_password_policy(v: str) -> str:
    if len(v) < 10:
        raise ValueError("Password must be at least 10 characters")
    if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
        raise ValueError("Password must contain at least one letter and one digit")
    return v


class UserBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None
    # Part 22: optional unique username (login by username OR email).
    username: Optional[str] = Field(default=None, min_length=3, max_length=100)


class UserCreate(UserBase):
    password: str = Field(..., min_length=10, max_length=128)

    @field_validator("password")
    @classmethod
    def password_policy(cls, v: str) -> str:
        return _check_password_policy(v)


class UserLogin(BaseModel):
    """login_id accepts a username OR an email address. The legacy field
    name `email` is still accepted for backward compatibility."""

    login_id: str = Field(
        ...,
        min_length=1,
        max_length=255,
        validation_alias=AliasChoices("login_id", "identifier", "email"),
    )
    password: str

    model_config = {"populate_by_name": True}


class UserRead(UserBase):
    id: int
    is_active: bool
    is_superuser: bool
    # Part 22 account lifecycle + forced-change flag.
    account_status: str = "active"
    must_change_password: bool = False
    roles: list[str] = []
    last_login: Optional[datetime] = None
    avatar_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    # Part 22: frontend redirects to change-password when true.
    must_change_password: bool = False
    account_status: str = "active"


class TokenPayload(BaseModel):
    sub: Optional[str] = None
    type: Optional[str] = None
    exp: Optional[int] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_policy(cls, v: str) -> str:
        return _check_password_policy(v)


class PasswordResetRequest(BaseModel):
    """Always answered generically (no account enumeration)."""

    login_id: str = Field(
        ..., min_length=1, max_length=255,
        validation_alias=AliasChoices("login_id", "identifier", "email"))
    model_config = {"populate_by_name": True}


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_policy(cls, v: str) -> str:
        return _check_password_policy(v)
