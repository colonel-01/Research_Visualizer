"""
routers/users.py — FastAPI router for user management.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from utils.logger import logger

from config import settings
from database.repositories.user_repository import (
    create_user,
    delete_user,
    get_reading_history,
    get_user_by_email,
    get_user_by_id,
    get_user_by_username,
    list_users,
    record_reading_history,
    update_interests,
    update_user,
    verify_password,
)
from models.user import ReadingHistoryEntry, UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["Users"])


class LoginRequest(BaseModel):
    username_or_email: str
    password: str


def _create_access_token(user_id: str) -> Optional[str]:
    try:
        from jose import jwt

        payload = {
            "sub": user_id,
            "exp": datetime.now(tz=timezone.utc) + timedelta(hours=24),
        }
        return jwt.encode(payload, settings.secret_key, algorithm="HS256")
    except Exception:
        return None


@router.get("/", response_model=List[UserResponse])
def list_users_endpoint(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    """List registered users."""
    return [UserResponse.from_user(u) for u in list_users(skip=skip, limit=limit)]


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user_endpoint(user: UserCreate):
    """Register a new user."""
    try:
        created = create_user(user)
        return UserResponse.from_user(created)
    except Exception as exc:
        logger.error(f"Error creating user: {exc}")
        if "duplicate" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email or username already exists")
        raise HTTPException(status_code=500, detail="Failed to create user")


@router.post("/login")
def login_endpoint(body: LoginRequest):
    """Authenticate a user by username or email and return profile + JWT token."""
    identifier = body.username_or_email.strip()
    user = get_user_by_username(identifier) or get_user_by_email(identifier)
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="User account is inactive")
    token = _create_access_token(str(user.id))
    return {
        "user": UserResponse.from_user(user),
        "access_token": token,
        "token_type": "bearer" if token else None,
    }


@router.get("/{user_id}", response_model=UserResponse)
def get_user_endpoint(user_id: str):
    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.from_user(user)


@router.put("/{user_id}", response_model=UserResponse)
def update_user_endpoint(user_id: str, update: UserUpdate):
    user = update_user(user_id, update)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.from_user(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_endpoint(user_id: str):
    success = delete_user(user_id)
    if not success:
        raise HTTPException(status_code=404, detail="User not found")


@router.post("/{user_id}/interests", response_model=UserResponse)
def update_interests_endpoint(user_id: str, topic_ids: List[str]):
    """Replace the user's interest topics."""
    user = update_interests(user_id, topic_ids)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.from_user(user)


@router.post("/{user_id}/reading-history", status_code=status.HTTP_201_CREATED)
def record_reading_history_endpoint(user_id: str, entry: ReadingHistoryEntry):
    """Record a paper view in the user's reading history."""
    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    doc = record_reading_history(user_id, entry)
    return {"status": "recorded", "paper_id": doc["paper_id"]}


@router.get("/{user_id}/reading-history")
def get_reading_history_endpoint(
    user_id: str,
    limit: int = Query(50, ge=1, le=200),
):
    """Return the reading history for a user, most-recent first."""
    return get_reading_history(user_id, limit=limit)
