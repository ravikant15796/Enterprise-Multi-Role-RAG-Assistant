import json
from functools import lru_cache

from google.cloud import aiplatform, firestore

from src.config.settings import get_settings
from src.contracts.chunk import Chunk
from src.ingestion.embedder import VertexEmbedder

_CHUNK_COLLECTION = "chunks"


class VertexSearchRetriever:
    """`Retriever` backed by Vertex AI Vector Search.

    Vector Search returns nearest-neighbor IDs only — it does not store the
    chunk payload. We resolve those IDs back to full `Chunk`s (text +
    provenance) from Firestore, where the ingestion pipeline writes them
    alongside the upsert. This keeps the index lean and the citation data
    authoritative in one place.
    """

    def __init__(self) -> None:
        settings = get_settings()
        if not (settings.vector_search_index_id and settings.vector_search_endpoint_id and settings.deployed_index_id):
            raise RuntimeError(
                "Vector Search is not configured: set VECTOR_SEARCH_INDEX_ID, "
                "VECTOR_SEARCH_ENDPOINT_ID and DEPLOYED_INDEX_ID once the index is provisioned."
            )

        aiplatform.init(project=settings.gcp_project_id, location=settings.gcp_region)

        self._endpoint = aiplatform.MatchingEngineIndexEndpoint(settings.vector_search_endpoint_id)
        self._deployed_index_id = settings.deployed_index_id
        self._embedder = VertexEmbedder()
        self._db = firestore.Client(project=settings.gcp_project_id, database="(default)")

    def search(self, query: str, k: int, filters: dict | None = None) -> list[Chunk]:
        [query_vector] = self._embedder.embed([query])

        response = self._endpoint.find_neighbors(
            deployed_index_id=self._deployed_index_id,
            queries=[query_vector],
            num_neighbors=k,
        )
        neighbor_ids = [neighbor.id for neighbors in response for neighbor in neighbors]
        return self._resolve_chunks(neighbor_ids, filters)

    def _resolve_chunks(self, chunk_ids: list[str], filters: dict | None) -> list[Chunk]:
        chunks: list[Chunk] = []
        for chunk_id in chunk_ids:
            doc = self._db.collection(_CHUNK_COLLECTION).document(chunk_id).get()
            if not doc.exists:
                continue
            chunk = Chunk.model_validate(doc.to_dict())
            if filters and not _matches(chunk, filters):
                continue
            chunks.append(chunk)
        return chunks


@lru_cache
def get_retriever() -> "VertexSearchRetriever":
    """Cached singleton — avoids reopening the Vector Search/Firestore clients per request."""
    return VertexSearchRetriever()


def _matches(chunk: Chunk, filters: dict) -> bool:
    provenance = chunk.provenance.model_dump()
    return all(provenance.get(key) == value for key, value in filters.items())


def upsert_chunk_payload(db: "firestore.Client", chunk: Chunk) -> None:
    """Write the chunk payload Firestore-side so the retriever can resolve IDs to citations."""
    db.collection(_CHUNK_COLLECTION).document(chunk.chunk_id).set(json.loads(chunk.model_dump_json()))
