"""Remove all indexed documents while keeping the Vector Search index intact.

This deletes:
  - All datapoints from the Vertex AI Vector Search index
  - All documents in Firestore: chunks, documents, document_classifications

It does NOT delete:
  - The Vector Search index or endpoint
  - Users, roles, sessions, or audit logs

Usage:
    python -m src.admin.clear_documents
    python -m src.admin.clear_documents --yes   # skip confirmation prompt
"""

import argparse
import sys
from itertools import islice

from google.cloud import aiplatform, firestore

from src.config.settings import get_settings

_BATCH_SIZE = 500  # Vector Search remove_datapoints limit per call
_FS_BATCH   = 400  # Firestore batch write limit


def _chunks(iterable, n):
    it = iter(iterable)
    while batch := list(islice(it, n)):
        yield batch


def _delete_collection(db: firestore.Client, name: str) -> int:
    total = 0
    while True:
        docs = list(db.collection(name).limit(_FS_BATCH).stream())
        if not docs:
            break
        batch = db.batch()
        for doc in docs:
            batch.delete(doc.reference)
        batch.commit()
        total += len(docs)
        print(f"  deleted {total} {name} records…")
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Remove all indexed documents.")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    args = parser.parse_args()

    settings = get_settings()
    if not (settings.vector_search_index_id and settings.vector_search_endpoint_id):
        print("Vector Search is not configured — nothing to clear.")
        sys.exit(0)

    if not args.yes:
        print("This will remove ALL indexed documents from Vector Search and Firestore.")
        print("The index/endpoint infrastructure will be kept.")
        answer = input("Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            print("Aborted.")
            sys.exit(0)

    db = firestore.Client(project=settings.gcp_project_id, database="(default)")

    # ── 1. Collect all chunk IDs from Firestore ──────────────────────────────
    print("\nCollecting chunk IDs from Firestore…")
    chunk_ids = [doc.id for doc in db.collection("chunks").stream()]
    print(f"  found {len(chunk_ids)} chunks")

    # ── 2. Remove datapoints from Vector Search ───────────────────────────────
    if chunk_ids:
        print("Removing datapoints from Vector Search…")
        aiplatform.init(project=settings.gcp_project_id, location=settings.gcp_region)
        index = aiplatform.MatchingEngineIndex(settings.vector_search_index_id)
        removed = 0
        for batch in _chunks(chunk_ids, _BATCH_SIZE):
            index.remove_datapoints(datapoint_ids=batch)
            removed += len(batch)
            print(f"  removed {removed}/{len(chunk_ids)} datapoints…")
        print(f"  done — {removed} datapoints removed from Vector Search")
    else:
        print("No datapoints to remove from Vector Search.")

    # ── 3. Wipe Firestore collections ─────────────────────────────────────────
    print("\nCleaning Firestore collections…")
    for collection in ("chunks", "documents", "document_classifications"):
        count = _delete_collection(db, collection)
        print(f"  {collection}: {count} records deleted")

    print("\nDone. Vector Search index and all users/roles/audit logs are untouched.")


if __name__ == "__main__":
    main()
