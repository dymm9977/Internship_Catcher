"""Public Python API for Internship Catcher."""

from .client import InternshipClient
from .config import Settings
from .errors import LoginRequired, VerificationRequired
from .models import (
    CollectionRequest, CollectionResult, Evidence, NoteText, Opportunity, SearchRequest, SearchResult,
)

__all__ = [
    "CollectionRequest", "CollectionResult", "NoteText",
    "Evidence", "InternshipClient", "LoginRequired", "Opportunity",
    "SearchRequest", "SearchResult", "Settings", "VerificationRequired",
]
__version__ = "0.4.1"
