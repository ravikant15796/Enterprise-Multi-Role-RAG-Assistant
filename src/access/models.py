from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Classification hierarchy
# ---------------------------------------------------------------------------

# Maps classification level → role IDs that can read it.
# "public" is special: any authenticated user can read it (empty = no restriction).
CLASSIFICATION_ROLE_MAP: dict[str, list[str]] = {
    "public": [],
    "internal": ["executive_management", "human_resources", "finance", "sales", "engineering_it"],
    "hr_confidential": ["executive_management", "human_resources"],
    "finance_confidential": ["executive_management", "finance"],
    "executive_only": ["executive_management"],
}

CLASSIFICATION_DISPLAY: dict[str, str] = {
    "public": "Public",
    "internal": "Internal",
    "hr_confidential": "HR Confidential",
    "finance_confidential": "Finance Confidential",
    "executive_only": "Executive Only",
}

# Human-readable description for access-denied messages
CLASSIFICATION_OWNER: dict[str, str] = {
    "public": "",
    "internal": "your administrator",
    "hr_confidential": "Human Resources",
    "finance_confidential": "Finance",
    "executive_only": "Executive Management",
}


class DocumentClassification(BaseModel):
    doc_id: str
    classification: str
    allowed_roles: list[str]
    auto_classified: bool = True
    classifier_confidence: float = 0.0
    sensitive_patterns_found: list[str] = []
    human_reviewed: bool = False
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    created_at: str = ""
    updated_at: str = ""
