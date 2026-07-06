"""Usage analytics — query volume, access walls, top topics.

All authenticated users can view analytics. In a production system you would
scope this to admin roles, but for demo purposes broad access makes it more
compelling to show to a CEO.
"""

from collections import Counter

from fastapi import APIRouter, Depends
from google.cloud import firestore

from src.auth.dependency import get_current_user
from src.auth.models import TokenData
from src.config.settings import get_settings

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _db() -> firestore.Client:
    s = get_settings()
    return firestore.Client(project=s.gcp_project_id, database="(default)")


@router.get("/overview")
def overview(user: TokenData = Depends(get_current_user)) -> dict:
    logs = [doc.to_dict() for doc in _db().collection("audit_logs").stream()]

    chat_logs = [l for l in logs if l.get("action") == "chat_query"]
    denied_logs = [l for l in chat_logs if l.get("access_denied_event")]
    ingest_logs = [l for l in logs if l.get("action") == "ingest"]

    role_counter: Counter = Counter()
    for l in chat_logs:
        for r in l.get("roles", []):
            role_counter[r] += 1

    denied_docs: Counter = Counter()
    for l in denied_logs:
        for doc_id in l.get("doc_ids_denied", []):
            denied_docs[doc_id] += 1

    top_queries = Counter(l.get("query", "") for l in chat_logs).most_common(10)

    return {
        "total_queries": len(chat_logs),
        "total_access_denied_events": len(denied_logs),
        "total_ingestions": len(ingest_logs),
        "access_denied_rate": (
            round(len(denied_logs) / len(chat_logs), 3) if chat_logs else 0
        ),
        "queries_by_role": dict(role_counter),
        "top_queries": [{"query": q, "count": c} for q, c in top_queries],
        "top_denied_documents": [
            {"doc_id": d, "deny_count": c}
            for d, c in denied_docs.most_common(5)
        ],
    }


@router.get("/recent-activity")
def recent_activity(
    user: TokenData = Depends(get_current_user),
    limit: int = 25,
) -> list[dict]:
    logs = [doc.to_dict() for doc in _db().collection("audit_logs").stream()]
    logs.sort(key=lambda l: l.get("timestamp", ""), reverse=True)
    return logs[:limit]
