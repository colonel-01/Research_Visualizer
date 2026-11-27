"""
models package — Pydantic models for ResearchGraph.
"""

from models.common import BaseDocument, PyObjectId
from models.paper import Paper, PaperCreate, PaperResponse, PaperUpdate, SyncStatus
from models.user import ReadingHistoryEntry, User, UserCreate, UserResponse, UserUpdate
from models.author import Author, AuthorCreate, AuthorResponse, AuthorUpdate
from models.topic import Topic, TopicCreate, TopicResponse
from models.bookmark import Bookmark, BookmarkCreate, BookmarkResponse
from models.user_interest import UserInterest, UserInterestCreate, UserInterestResponse

__all__ = [
    "BaseDocument",
    "PyObjectId",
    "Paper",
    "PaperCreate",
    "PaperResponse",
    "PaperUpdate",
    "SyncStatus",
    "User",
    "UserCreate",
    "UserResponse",
    "UserUpdate",
    "ReadingHistoryEntry",
    "Author",
    "AuthorCreate",
    "AuthorResponse",
    "AuthorUpdate",
    "Topic",
    "TopicCreate",
    "TopicResponse",
    "Bookmark",
    "BookmarkCreate",
    "BookmarkResponse",
    "UserInterest",
    "UserInterestCreate",
    "UserInterestResponse",
]
