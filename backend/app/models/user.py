"""User schemas (collection: `users`).

Three roles, from least to most privileged in terms of configuration:
officer (watches feeds, handles alerts), manager (analytics, reports),
admin (users, cameras, zones, settings).
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.common import PyObjectId


class Role(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    OFFICER = "officer"


class NotificationPrefs(BaseModel):
    sound: bool = True
    email: bool = False
    min_severity: str = Field("medium", pattern="^(low|medium|high|critical)$")


def _check_password_strength(v: str) -> str:
    # Plain-language rule shown in the UI: 8+ characters with a letter and a number.
    if len(v) < 8 or not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
        raise ValueError("Password must be at least 8 characters and include a letter and a number")
    return v


class UserBase(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=100)
    role: Role = Role.OFFICER

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be blank")
        return v


class UserCreate(UserBase):
    password: str = Field(max_length=128)

    _pw = field_validator("password")(_check_password_strength)


class UserUpdate(BaseModel):
    """Admin edit. Every field optional; only the ones sent are changed."""

    name: str | None = Field(None, min_length=1, max_length=100)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(None, max_length=128)

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str | None) -> str | None:
        return _check_password_strength(v) if v is not None else v


class MeUpdate(BaseModel):
    """What a signed-in user may change about themselves."""

    name: str | None = Field(None, min_length=1, max_length=100)
    notification_prefs: NotificationPrefs | None = None
    tour_completed: bool | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    email: EmailStr
    name: str
    role: Role
    is_active: bool
    notification_prefs: NotificationPrefs = NotificationPrefs()
    tour_completed: bool = False
    last_login_at: datetime | None = None
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    password: str = Field(max_length=128)

    _pw = field_validator("password")(_check_password_strength)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=128)

    _pw = field_validator("new_password")(_check_password_strength)
