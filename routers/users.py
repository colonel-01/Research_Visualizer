"""
routers/users.py — FastAPI router for user management.
"""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, HTTPException, Query, status
from utils.logger import logger

from database.repositories.user_repository import (
    create_user,
    delete_user,
    get_reading_history,
    get_user_by_id,
    update_interests,
    update_user,
)
from models.user import UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user_endpoint(user: UserCreate):
    """Register a new user."""
    try:
        created = create_user(user)
        return UserResponse.from_user(created)
    except Exception as exc:
        detail = "Email or username already exists" if "duplicate" in str(exc).lower() else str(exc)
        raise HTTPException(status_code=409, detail=detail)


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


@router.get("/{user_id}/reading-history")
def get_reading_history_endpoint(
    user_id: str,
    limit: int = Query(50, ge=1, le=200),
):
    """Return the reading history for a user, most-recent first."""
    return get_reading_history(user_id, limit=limit)
