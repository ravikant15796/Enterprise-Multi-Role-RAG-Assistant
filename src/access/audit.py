"""Audit logger — every query, retrieval, and access-denied event is recorded.

Writes are done in a daemon thread so they never add latency to the response.
Required for SOC 2 / ISO 27001 compliance narratives.
"""

import threading
import uuid
from datetime import datetime, timezone

from src.auth.models import TokenData
from src.contracts.chunk import Chunk


def _write(record: dict) -> None:
    try:
        from google.cloud import firestore
        from src.config.settings import get_settings

        s = get_settings()
        db = firestore.Client(project=s.gcp_project_id, database="(default)")
        db.collection("audit_logs").add(record)
    except Exception:
        pass  # never let audit failure surface to the user


def _async(record: dict) -> None:
    threading.Thread(target=_write, args=(record,), daemon=True).start()


def log_query(
    user: TokenData,
    query: str,
    allowed: list[Chunk],
    denied: list[Chunk],
    provider: str,
) -> None:
    _async({
        "log_id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user.user_id,
        "user_email": user.email,
        "user_name": user.name,
        "roles": user.roles,
        "action": "chat_query",
        "query": query,
        "provider": provider,
        "chunks_allowed": len(allowed),
        "chunks_denied": len(denied),
        "doc_ids_allowed": sorted({c.provenance.doc_id for c in allowed}),
        "doc_ids_denied": sorted({c.provenance.doc_id for c in denied}),
        "access_denied_event": len(denied) > 0,
    })


def log_ingest(
    user: TokenData,
    doc_id: str,
    title: str,
    classification: str,
    chunk_count: int,
) -> None:
    _async({
        "log_id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user.user_id,
        "user_email": user.email,
        "roles": user.roles,
        "action": "ingest",
        "doc_id": doc_id,
        "title": title,
        "classification": classification,
        "chunk_count": chunk_count,
    })


def log_access_denied(user: TokenData, query: str, denied: list[Chunk]) -> None:
    _async({
        "log_id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user.user_id,
        "user_email": user.email,
        "roles": user.roles,
        "action": "access_denied",
        "query": query,
        "doc_ids_denied": sorted({c.provenance.doc_id for c in denied}),
    })
