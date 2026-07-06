import hashlib

from src.contracts.chunk import Chunk, Provenance

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 150


def _chunk_id(doc_id: str, provenance: Provenance, section: str, index: int) -> str:
    key = f"{doc_id}:{provenance.page}:{provenance.slide}:{provenance.sheet}:{provenance.cell_range}:{section}:{index}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def chunk_text(
    text: str,
    provenance: Provenance,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
    section: str = "body",
) -> list[Chunk]:
    """Split text into overlapping chunks that all inherit the same provenance.

    Used for page/slide/sheet-level text that is too long to embed as one chunk.
    Each output chunk keeps the source's provenance unchanged — splitting never
    loses or blurs the citation.

    `section` distinguishes multiple independent text streams that share the
    same provenance (e.g. a slide's body vs. its speaker notes) so their
    chunk_ids never collide.
    """
    text = text.strip()
    if not text:
        return []

    chunks: list[Chunk] = []
    start = 0
    index = 0
    step = max(chunk_size - overlap, 1)

    while start < len(text):
        end = min(start + chunk_size, len(text))
        segment = text[start:end].strip()
        if segment:
            chunks.append(
                Chunk(
                    chunk_id=_chunk_id(provenance.doc_id, provenance, section, index),
                    text=segment,
                    provenance=provenance,
                )
            )
            index += 1
        if end == len(text):
            break
        start += step

    return chunks
