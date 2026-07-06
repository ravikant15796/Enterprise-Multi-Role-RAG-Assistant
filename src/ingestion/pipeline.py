"""Ingestion pipeline: parse a document, embed its chunks, and index them.

CLI usage (power users / scripts):
    python -m src.ingestion.pipeline path/to/file.pdf --doc-id doc-1

    Omit --title / --author / --description to be prompted interactively.
    Leave description blank to have Gemini auto-generate it.

Programmatic usage (API endpoint):
    from src.ingestion.pipeline import run_ingestion
    result = run_ingestion(path, doc_id=..., title=..., author=..., description=...)

Each chunk's vector is upserted into Vertex AI Vector Search and its full
payload is written to Firestore. A document-level record is stored in the
Firestore `documents` collection (title, author, description, auto-summary,
key topics, chunk count).
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from google.cloud import aiplatform, firestore

from src.config.settings import get_settings
from src.contracts.chunk import SourceType
from src.contracts.model_provider import ModelRequest
from src.ingestion.embedder import VertexEmbedder
from src.ingestion.parsers.pdf import parse_pdf
from src.ingestion.parsers.pptx import parse_pptx
from src.ingestion.parsers.xlsx import parse_xlsx
from src.retrieval.vector_search import upsert_chunk_payload

_PARSERS = {
    SourceType.PDF: parse_pdf,
    SourceType.PPTX: parse_pptx,
    SourceType.XLSX: parse_xlsx,
}

_EXTENSIONS = {
    ".pdf": SourceType.PDF,
    ".pptx": SourceType.PPTX,
    ".xlsx": SourceType.XLSX,
}

_EMBED_BATCH_SIZE = 16
_SUMMARIZE_CHAR_LIMIT = 4000


def _auto_summarize(text_sample: str, title: str) -> dict:
    """Call Gemini to extract description, summary, key topics, and document type."""
    from src.generation.vertex_gemini import VertexGeminiProvider

    settings = get_settings()
    provider = VertexGeminiProvider(settings.generation_model_id)
    prompt = (
        f'Document title: "{title}"\n\n'
        f"Content sample:\n{text_sample}\n\n"
        "Return a JSON object with exactly these keys:\n"
        '  "doc_type": the document category — must be exactly one of: '
        '"purchase_order", "invoice", "contract", "financial_report", '
        '"hr_document", "spreadsheet", "presentation", "policy", "other"\n'
        '  "description": one-sentence description of what this document is about\n'
        '  "summary": 3-5 sentence summary of the key content\n'
        '  "key_topics": list of up to 6 key topics or themes (strings)\n\n'
        "Reply with only the JSON object — no markdown, no extra text."
    )
    response = provider.generate(
        ModelRequest(
            system="You extract structured metadata from documents. Reply only with valid JSON.",
            messages=[{"role": "user", "content": prompt}],
            max_output_tokens=512,
        )
    )
    try:
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except Exception:
        return {}


def _store_doc_meta(
    db: "firestore.Client",
    doc_id: str,
    title: str,
    source_type: str,
    chunk_count: int,
    author: str | None,
    description: str | None,
    auto_meta: dict,
) -> None:
    record = {
        "doc_id": doc_id,
        "title": title,
        "source_type": source_type,
        "doc_type": auto_meta.get("doc_type", "other"),
        "chunk_count": chunk_count,
        "author": author or "",
        "description": description or auto_meta.get("description", ""),
        "summary": auto_meta.get("summary", ""),
        "key_topics": auto_meta.get("key_topics", []),
        "ingested_at": datetime.now(timezone.utc).isoformat(),
    }
    db.collection("documents").document(doc_id).set(record)


def run_ingestion(
    path: Path,
    doc_id: str,
    title: str | None = None,
    author: str | None = None,
    description: str | None = None,
    classification: str | None = None,
) -> dict:
    """Core pipeline: parse → auto-summarize → embed → index → store doc meta.

    If `classification` is provided it is used directly and the LLM classifier
    is skipped. If omitted the auto-classifier runs on the parsed text.

    Returns a dict with doc_id, title, author, description, summary,
    key_topics, chunk_count, source_type, classification.
    """
    settings = get_settings()
    if not (settings.vector_search_index_id and settings.vector_search_endpoint_id):
        raise RuntimeError(
            "Vector Search is not configured: set VECTOR_SEARCH_INDEX_ID and "
            "VECTOR_SEARCH_ENDPOINT_ID once the index is provisioned (see infra/)."
        )

    source_type = _EXTENSIONS.get(path.suffix.lower())
    if source_type is None:
        raise ValueError(f"Unsupported file type '{path.suffix}'. Supported: {sorted(_EXTENSIONS)}")

    resolved_title = title or path.stem

    chunks = _PARSERS[source_type](path, doc_id=doc_id, title=resolved_title, author=author, description=None)
    if not chunks:
        return {
            "doc_id": doc_id,
            "title": resolved_title,
            "author": author or "",
            "description": "",
            "summary": "",
            "key_topics": [],
            "chunk_count": 0,
            "source_type": source_type.value,
        }

    text_sample = " ".join(c.text for c in chunks)[:_SUMMARIZE_CHAR_LIMIT]
    auto_meta = _auto_summarize(text_sample, resolved_title)

    resolved_description = description or auto_meta.get("description") or None
    for chunk in chunks:
        chunk.provenance.description = resolved_description

    aiplatform.init(project=settings.gcp_project_id, location=settings.gcp_region)
    index = aiplatform.MatchingEngineIndex(settings.vector_search_index_id)
    db = firestore.Client(project=settings.gcp_project_id, database="(default)")
    embedder = VertexEmbedder()

    for batch_start in range(0, len(chunks), _EMBED_BATCH_SIZE):
        batch = chunks[batch_start : batch_start + _EMBED_BATCH_SIZE]
        vectors = embedder.embed([chunk.text for chunk in batch])
        index.upsert_datapoints(
            datapoints=[
                {"datapoint_id": chunk.chunk_id, "feature_vector": vector}
                for chunk, vector in zip(batch, vectors)
            ]
        )
        for chunk in batch:
            upsert_chunk_payload(db, chunk)

    # Classify document for access control — use the caller-supplied level when
    # provided, otherwise run the auto-classifier on the parsed text.
    from src.access.classifier import classify_document, store_manual_classification
    if classification:
        doc_class = store_manual_classification(doc_id=doc_id, classification=classification)
    else:
        doc_class = classify_document(
            doc_id=doc_id,
            title=resolved_title,
            text_sample=text_sample,
            description=resolved_description or "",
        )

    _store_doc_meta(
        db,
        doc_id=doc_id,
        title=resolved_title,
        source_type=source_type.value,
        chunk_count=len(chunks),
        author=author,
        description=resolved_description,
        auto_meta=auto_meta,
    )

    return {
        "doc_id": doc_id,
        "title": resolved_title,
        "author": author or "",
        "description": resolved_description or "",
        "summary": auto_meta.get("summary", ""),
        "key_topics": auto_meta.get("key_topics", []),
        "doc_type": auto_meta.get("doc_type", "other"),
        "chunk_count": len(chunks),
        "source_type": source_type.value,
        "classification": doc_class.classification,
        "classifier_confidence": doc_class.classifier_confidence,
        "sensitive_patterns_found": doc_class.sensitive_patterns_found,
    }


def _prompt(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"  {label}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        value = ""
    return value or default


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a PDF/PPTX/XLSX file into Vector Search.")
    parser.add_argument("path", help="Path to the file (.pdf, .pptx, .xlsx)")
    parser.add_argument("--doc-id", required=True, help="Stable identifier for the source document")
    parser.add_argument("--title", default=None, help="Display title (defaults to the filename)")
    parser.add_argument("--author", default=None, help="Author or owner of the document")
    parser.add_argument("--description", default=None, help="One-line description (auto-generated if omitted)")
    parser.add_argument("--no-interactive", action="store_true", help="Skip interactive prompts")
    args = parser.parse_args()

    path = Path(args.path)
    title = args.title
    author = args.author
    description = args.description

    if not args.no_interactive:
        print(f"\nIngesting: {path.name}")
        print("Press Enter to accept the default shown in [brackets].\n")
        if not title:
            title = _prompt("Title", default=path.stem)
        if not author:
            author = _prompt("Author (optional)") or None
        if not description:
            description = _prompt("Description (leave blank to auto-generate)") or None

    print("\nParsing and summarising…")
    result = run_ingestion(path=path, doc_id=args.doc_id, title=title, author=author, description=description)

    print(f"  Description : {result['description'] or '—'}")
    print(f"  Key topics  : {', '.join(result['key_topics']) or '—'}")
    print(f"\nDone. Indexed {result['chunk_count']} chunk(s) from '{path.name}'.")
    print(f"Document record written to Firestore documents/{args.doc_id}")


if __name__ == "__main__":
    main()
