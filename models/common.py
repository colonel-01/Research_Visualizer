"""
models/common.py — Shared base types and MongoDB ObjectId handling.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

try:
    from bson import ObjectId
except ImportError:
    class ObjectId(str):
        @staticmethod
        def is_valid(oid: Any) -> bool:
            return isinstance(oid, str) and len(oid) == 24 and all(c in "0123456789abcdefABCDEF" for c in oid)

try:
    from pydantic import BaseModel, Field, field_validator, model_validator
    from pydantic_core import core_schema
except ImportError:
    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        @classmethod
        def model_validate(cls, obj):
            if isinstance(obj, cls):
                return obj
            return cls(**(obj if isinstance(obj, dict) else {}))
        def model_dump(self, *args, **kwargs):
            return {k: v for k, v in self.__dict__.items() if not k.startswith('_')}
    def Field(default=None, default_factory=None, **kwargs):
        if default_factory is not None:
            return default_factory()
        return default
    core_schema = None


class PyObjectId(str):
    """
    Custom type that coerces MongoDB ObjectIds (bson.ObjectId or string) to
    plain strings, while still validating they are valid ObjectId hex strings.
    """

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source_type: Any, handler: Any
    ) -> core_schema.CoreSchema:
        return core_schema.no_info_plain_validator_function(
            cls.validate,
            serialization=core_schema.to_string_ser_schema(),
        )

    @classmethod
    def validate(cls, value: Any) -> str:
        if isinstance(value, ObjectId):
            return str(value)
        if isinstance(value, str):
            if ObjectId.is_valid(value):
                return value
            raise ValueError(f"Invalid ObjectId string: {value!r}")
        raise TypeError(f"ObjectId or str required, got {type(value)}")


def utcnow() -> datetime:
    return datetime.now(tz=timezone.utc)


class BaseDocument(BaseModel):
    """
    Base model for MongoDB documents.
    The `id` field holds the stringified MongoDB _id.
    """

    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {ObjectId: str, datetime: lambda v: v.isoformat()},
    }
