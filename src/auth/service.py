import hashlib
import secrets
from datetime import datetime, timezone, timedelta

from google.cloud import firestore

from src.auth.models import TokenData, User
from src.config.settings import get_settings

_USERS = "users"
_SESSIONS = "sessions"
_ROLES = "roles"
SESSION_TTL_HOURS = 8


def _get_db() -> firestore.Client:
    s = get_settings()
    return firestore.Client(project=s.gcp_project_id, database="(default)")


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def _role_display_names(role_ids: list[str], db: firestore.Client) -> list[str]:
    names = []
    for rid in role_ids:
        doc = db.collection(_ROLES).document(rid).get()
        if doc.exists:
            names.append(doc.to_dict().get("display_name", rid))
    return names


def login(email: str, password: str) -> tuple[str, TokenData] | None:
    db = _get_db()
    hits = list(
        db.collection(_USERS)
        .where("email", "==", email)
        .where("is_active", "==", True)
        .limit(1)
        .stream()
    )
    if not hits:
        return None

    data = hits[0].to_dict()
    if _hash(password, data["salt"]) != data["password_hash"]:
        return None

    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.collection(_SESSIONS).document(token).set({
        "session_id": token,
        "user_id": data["user_id"],
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(hours=SESSION_TTL_HOURS)).isoformat(),
        "is_active": True,
    })

    roles = data.get("roles", [])
    return token, TokenData(
        user_id=data["user_id"],
        email=data["email"],
        name=data["name"],
        roles=roles,
        role_display_names=_role_display_names(roles, db),
    )


def get_session(token: str) -> TokenData | None:
    db = _get_db()
    sdoc = db.collection(_SESSIONS).document(token).get()
    if not sdoc.exists:
        return None

    s = sdoc.to_dict()
    if not s.get("is_active"):
        return None
    if datetime.now(timezone.utc) > datetime.fromisoformat(s["expires_at"]):
        db.collection(_SESSIONS).document(token).update({"is_active": False})
        return None

    udoc = db.collection(_USERS).document(s["user_id"]).get()
    if not udoc.exists or not udoc.to_dict().get("is_active"):
        return None

    u = udoc.to_dict()
    roles = u.get("roles", [])
    return TokenData(
        user_id=u["user_id"],
        email=u["email"],
        name=u["name"],
        roles=roles,
        role_display_names=_role_display_names(roles, db),
    )


def logout(token: str) -> None:
    _get_db().collection(_SESSIONS).document(token).update({"is_active": False})
