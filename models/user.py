"""
models/user.py — Pydantic models for application users.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

try:
    from pydantic import BaseModel, Field
    try:
        import email_validator  # noqa: F401
        from pydantic import EmailStr
    except ImportError:
        EmailStr = str  # type: ignore # Graceful fallback when email-validator is not installed
except ImportError:
    from models.common import BaseModel, Field  # type: ignore
    EmailStr = str  # type: ignore
    HttpUrl = str  # type: ignore

from models.common import BaseDocument, PyObjectId, utcnow

try:
    from pydantic import field_validator
except ImportError:  # pragma: no cover
    def field_validator(*_a, **_k):  # type: ignore
        return lambda f: f

BCRYPT_MAX_BYTES = 72


def _check_password_bytes(value):
    if value is not None and len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError(f"Password must be at most {BCRYPT_MAX_BYTES} bytes")
    return value


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    interests: List[str] = Field(
        default_factory=list, description="List of topic IDs"
    )

    model_config = {"arbitrary_types_allowed": True}

    _pw_len = field_validator("password")(classmethod(lambda cls, v: _check_password_bytes(v)))


class User(BaseDocument):
    username: str
    email: EmailStr
    password_hash: str
    interests: List[str] = Field(default_factory=list)
    reading_history: List[dict] = Field(default_factory=list)
    is_active: bool = True


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)
    interests: Optional[List[str]] = None
    is_active: Optional[bool] = None

    model_config = {"arbitrary_types_allowed": True}

    _pw_len = field_validator("password")(classmethod(lambda cls, v: _check_password_bytes(v)))


class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    interests: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(
            id=str(user.id),
            username=user.username,
            email=str(user.email),
            interests=user.interests,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


class ReadingHistoryEntry(BaseModel):
    paper_id: str
    read_at: datetime = Field(default_factory=utcnow)
    read_duration_seconds: Optional[int] = None
    scroll_depth_percent: Optional[float] = None
