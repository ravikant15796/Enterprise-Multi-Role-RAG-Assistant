"""Admin console API — permission matrix, classification overrides, user list.

Access restricted to Executive Management and Engineering/IT roles.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from google.cloud import firestore
from pydantic import BaseModel

from src.access.filter import invalidate_cache
from src.access.models import CLASSIFICATION_DISPLAY, CLASSIFICATION_ROLE_MAP
from src.auth.dependency import get_current_user
from src.auth.models import TokenData
from src.config.settings import get_settings

router = APIRouter(prefix="/admin", tags=["admin"])

_ADMIN_ROLES = {"executive_management", "engineering_it"}


def _require_admin(user: TokenData = Depends(get_current_user)) -> TokenData:
    if not set(user.roles) & _ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access requires Executive Management or Engineering/IT role",
        )
    return user


def _db() -> firestore.Client:
    s = get_settings()
    return firestore.Client(project=s.gcp_project_id, database="(default)")


# ── Roles ────────────────────────────────────────────────────────────────────

@router.get("/roles")
def list_roles(user: TokenData = Depends(get_current_user)) -> list[dict]:
    return [doc.to_dict() for doc in _db().collection("roles").stream()]


@router.patch("/roles/{role_id}")
def update_role(
    role_id: str,
    body: dict,
    user: TokenData = Depends(_require_admin),
) -> dict:
    """Rename a role or change its classification access list."""
    allowed_updates = {"display_name", "description", "allowed_classifications", "is_active"}
    update = {k: v for k, v in body.items() if k in allowed_updates}
    if not update:
        raise HTTPException(status_code=400, detail="No valid fields to update")
    _db().collection("roles").document(role_id).update(update)
    invalidate_cache()
    return {"role_id": role_id, **update}


# ── Users ────────────────────────────────────────────────────────────────────

@router.get("/users")
def list_users(user: TokenData = Depends(_require_admin)) -> list[dict]:
    users = []
    for doc in _db().collection("users").stream():
        u = doc.to_dict()
        u.pop("password_hash", None)
        u.pop("salt", None)
        users.append(u)
    return sorted(users, key=lambda u: u.get("name", ""))


# ── Document classifications ─────────────────────────────────────────────────

@router.get("/classifications")
def list_classifications(user: TokenData = Depends(get_current_user)) -> list[dict]:
    return [doc.to_dict() for doc in _db().collection("document_classifications").stream()]


class ClassificationUpdate(BaseModel):
    classification: str


@router.patch("/classifications/{doc_id}")
def update_classification(
    doc_id: str,
    body: ClassificationUpdate,
    user: TokenData = Depends(_require_admin),
) -> dict:
    if body.classification not in CLASSIFICATION_ROLE_MAP:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid classification. Valid values: {list(CLASSIFICATION_ROLE_MAP)}",
        )
    now = datetime.now(timezone.utc).isoformat()
    update = {
        "classification": body.classification,
        "allowed_roles": CLASSIFICATION_ROLE_MAP[body.classification],
        "human_reviewed": True,
        "reviewed_by": user.email,
        "reviewed_at": now,
        "updated_at": now,
    }
    _db().collection("document_classifications").document(doc_id).update(update)
    invalidate_cache(doc_id)
    return {"doc_id": doc_id, "classification": body.classification}


# ── Permission matrix ────────────────────────────────────────────────────────

@router.get("/permission-matrix")
def permission_matrix(user: TokenData = Depends(get_current_user)) -> dict:
    """Role × classification access grid for the admin console UI."""
    db = _db()
    roles = [
        doc.to_dict()
        for doc in db.collection("roles").where("is_active", "==", True).stream()
    ]
    classifications = list(CLASSIFICATION_ROLE_MAP.keys())

    matrix: dict[str, dict] = {}
    for role in roles:
        rid = role["role_id"]
        matrix[rid] = {
            "display_name": role["display_name"],
            "description": role.get("description", ""),
            "access": {
                cls: (
                    cls == "public"
                    or rid in CLASSIFICATION_ROLE_MAP.get(cls, [])
                )
                for cls in classifications
            },
        }

    return {
        "roles": matrix,
        "classifications": {k: CLASSIFICATION_DISPLAY[k] for k in classifications},
    }
