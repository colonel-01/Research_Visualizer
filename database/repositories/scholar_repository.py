"""Stored Google Scholar profiles (collection: scholar_profiles, _id = Scholar ID)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from database.mongodb import get_db


def get_profile(scholar_id: str) -> Optional[Dict[str, Any]]:
    return get_db().scholar_profiles.find_one({"_id": scholar_id}, {"_id": 0})


def save_profile(profile: Dict[str, Any]) -> None:
    get_db().scholar_profiles.replace_one(
        {"_id": profile["scholar_id"]}, {"_id": profile["scholar_id"], **profile}, upsert=True
    )


def list_profiles() -> List[Dict[str, Any]]:
    fields = {"_id": 0, "scholar_id": 1, "name": 1, "affiliation": 1, "metrics": 1, "fetched_at": 1}
    return list(get_db().scholar_profiles.find({}, fields).sort("name", 1))


def delete_profile(scholar_id: str) -> bool:
    return get_db().scholar_profiles.delete_one({"_id": scholar_id}).deleted_count == 1
