"""Retrieval-time access control.

filter_chunks() is the enforcement point. It runs after Vector Search returns
candidate chunks and before any chunk text reaches the model. The model
never sees content the user isn't cleared for — not even in a summary.
"""

from google.cloud import firestore

from src.access.models import CLASSIFICATION_ROLE_MAP
from src.auth.models import TokenData
from src.contracts.chunk import Chunk

# Module-level cache: doc_id → classification.
# Invalidated when an admin updates a classification via the API.
_CACHE: dict[str, str] = {}


def _get_classification(doc_id: str, db: firestore.Client) -> str:
    if doc_id not in _CACHE:
        doc = db.collection("document_classifications").document(doc_id).get()
        _CACHE[doc_id] = doc.to_dict().get("classification", "internal") if doc.exists else "internal"
    return _CACHE[doc_id]


def filter_chunks(
    chunks: list[Chunk],
    user: TokenData,
    db: firestore.Client,
) -> tuple[list[Chunk], list[Chunk]]:
    """Return (allowed, denied).

    The caller passes `allowed` to the model and `denied` to the audit logger.
    Classification is looked up per doc_id with a local cache to avoid repeated
    Firestore reads for documents with many chunks in the same response.
    """
    user_roles = set(user.roles)
    allowed: list[Chunk] = []
    denied: list[Chunk] = []

    for chunk in chunks:
        classification = _get_classification(chunk.provenance.doc_id, db)

        # "public" → any authenticated user may read
        if classification == "public":
            allowed.append(chunk)
            continue

        required = set(CLASSIFICATION_ROLE_MAP.get(classification, ["executive_management"]))
        if user_roles & required:
            allowed.append(chunk)
        else:
            denied.append(chunk)

    return allowed, denied


def invalidate_cache(doc_id: str | None = None) -> None:
    """Called after an admin reclassifies a document."""
    if doc_id:
        _CACHE.pop(doc_id, None)
    else:
        _CACHE.clear()
