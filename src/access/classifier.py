"""Auto-classify documents by sensitivity at ingest time.

Classification levels (least → most restricted):
  public → internal → hr_confidential / finance_confidential → executive_only

Detection uses two passes:
  1. Fast regex pattern matching → gives a classification + confidence.
  2. If 0.60 ≤ confidence < 0.85, a Gemini call confirms or adjusts.

The result is persisted in the Firestore `document_classifications` collection
so the retrieval filter can look it up cheaply per request.
"""

import json
import re
from datetime import datetime, timezone

from google.cloud import firestore

from src.access.models import CLASSIFICATION_ROLE_MAP, DocumentClassification
from src.config.settings import get_settings

# ---------------------------------------------------------------------------
# Sensitive-content patterns
# ---------------------------------------------------------------------------

_PATTERNS: dict[str, re.Pattern] = {
    "salary": re.compile(
        r"\b(salary|salaries|compensation|bonus|wage|pay.?grade|total.?comp|"
        r"equity.?grant|stock.?option|annual.?pay|ctc|take.?home)\b",
        re.IGNORECASE,
    ),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "hr_personal": re.compile(
        r"\b(performance.?review|termination|disciplinary|harassment|grievance|"
        r"headcount|FTE|hiring.?plan|offer.?letter|employee.?id|dob|date.?of.?birth)\b",
        re.IGNORECASE,
    ),
    "financial": re.compile(
        r"\b(revenue|EBITDA|P&L|profit|loss|budget|forecast|cash.?flow|"
        r"balance.?sheet|financial.?statement|quarterly.?results|annual.?report|"
        r"income.?statement|gross.?margin)\b",
        re.IGNORECASE,
    ),
    "executive": re.compile(
        r"\b(board.?meeting|executive.?comp|M&A|merger|acquisition|"
        r"strategic.?plan|investor|IPO|divestiture|restructuring)\b",
        re.IGNORECASE,
    ),
}


def _detect(text: str) -> dict[str, bool]:
    return {name: bool(pat.search(text)) for name, pat in _PATTERNS.items()}


def _classify_from_patterns(found: dict[str, bool]) -> tuple[str, float]:
    if found.get("ssn") or (found.get("salary") and found.get("hr_personal")):
        return "hr_confidential", 0.95
    if found.get("salary") or found.get("hr_personal"):
        return "hr_confidential", 0.80
    if found.get("executive"):
        return "executive_only", 0.75
    if found.get("financial"):
        return "finance_confidential", 0.80
    return "internal", 0.90


def _ask_gemini(title: str, sample: str, patterns: list[str]) -> str | None:
    from src.contracts.model_provider import ModelRequest
    from src.generation.vertex_gemini import VertexGeminiProvider

    settings = get_settings()
    provider = VertexGeminiProvider(settings.generation_model_id)
    response = provider.generate(
        ModelRequest(
            system="You classify document sensitivity. Reply with exactly one label, nothing else.",
            messages=[{
                "role": "user",
                "content": (
                    f'Document title: "{title}"\n'
                    f"Detected patterns: {', '.join(patterns) or 'none'}\n\n"
                    f"Content sample:\n{sample[:2000]}\n\n"
                    "Choose exactly one classification:\n"
                    "  internal          — suitable for all employees\n"
                    "  hr_confidential   — salary, performance, or personal HR data\n"
                    "  finance_confidential — financial results, budgets, or forecasts\n"
                    "  executive_only    — board, M&A, or strategic executive data\n\n"
                    "Reply with ONLY the classification label."
                ),
            }],
            max_output_tokens=20,
        )
    )
    label = response.text.strip().lower()
    return label if label in CLASSIFICATION_ROLE_MAP else None


def classify_document(
    doc_id: str,
    title: str,
    text_sample: str,
    description: str = "",
) -> DocumentClassification:
    """Classify a document and write the result to Firestore.

    Returns the classification so the caller can include it in the doc record.
    """
    combined = f"{title} {description} {text_sample}"
    found = _detect(combined)
    patterns_found = [k for k, v in found.items() if v]
    classification, confidence = _classify_from_patterns(found)

    if 0.60 <= confidence < 0.85 and text_sample:
        try:
            gemini_label = _ask_gemini(title, text_sample, patterns_found)
            if gemini_label:
                classification = gemini_label
                confidence = min(confidence + 0.15, 0.99)
        except Exception:
            pass

    allowed_roles = CLASSIFICATION_ROLE_MAP.get(classification, CLASSIFICATION_ROLE_MAP["internal"])
    now = datetime.now(timezone.utc).isoformat()

    doc_class = DocumentClassification(
        doc_id=doc_id,
        classification=classification,
        allowed_roles=allowed_roles,
        auto_classified=True,
        classifier_confidence=round(confidence, 3),
        sensitive_patterns_found=patterns_found,
        human_reviewed=False,
        created_at=now,
        updated_at=now,
    )

    settings = get_settings()
    db = firestore.Client(project=settings.gcp_project_id, database="(default)")
    db.collection("document_classifications").document(doc_id).set(
        doc_class.model_dump()
    )
    return doc_class


def store_manual_classification(doc_id: str, classification: str) -> DocumentClassification:
    """Persist a user-supplied classification, bypassing the LLM entirely."""
    if classification not in CLASSIFICATION_ROLE_MAP:
        classification = "internal"
    allowed_roles = CLASSIFICATION_ROLE_MAP[classification]
    now = datetime.now(timezone.utc).isoformat()
    doc_class = DocumentClassification(
        doc_id=doc_id,
        classification=classification,
        allowed_roles=allowed_roles,
        auto_classified=False,
        classifier_confidence=1.0,
        sensitive_patterns_found=[],
        human_reviewed=True,
        created_at=now,
        updated_at=now,
    )
    settings = get_settings()
    db = firestore.Client(project=settings.gcp_project_id, database="(default)")
    db.collection("document_classifications").document(doc_id).set(doc_class.model_dump())
    return doc_class


def get_classification(doc_id: str) -> str:
    """Return the classification level for a document; defaults to 'internal'."""
    settings = get_settings()
    db = firestore.Client(project=settings.gcp_project_id, database="(default)")
    doc = db.collection("document_classifications").document(doc_id).get()
    return doc.to_dict().get("classification", "internal") if doc.exists else "internal"
