"""
Seed Firestore with demo roles and users for the RBAC demo.

Run with:
    python -m src.auth.seeder

IMPORTANT: These are demo-only credentials. Never ship these to production.
           The `is_demo` flag marks them for easy identification and removal.
"""

import hashlib
import secrets
from datetime import datetime, timezone

from google.cloud import firestore

from src.config.settings import get_settings

# ---------------------------------------------------------------------------
# Role definitions — data-driven, admin can add/rename without code changes
# ---------------------------------------------------------------------------

ROLES = [
    {
        "role_id": "executive_management",
        "display_name": "Executive Management",
        "description": "C-suite, VPs, and Board members",
        "allowed_classifications": [
            "public", "internal", "hr_confidential",
            "finance_confidential", "executive_only",
        ],
        "is_active": True,
    },
    {
        "role_id": "human_resources",
        "display_name": "Human Resources",
        "description": "HR business partners and team members",
        "allowed_classifications": ["public", "internal", "hr_confidential"],
        "is_active": True,
    },
    {
        "role_id": "finance",
        "display_name": "Finance",
        "description": "Finance, accounting, and FP&A",
        "allowed_classifications": ["public", "internal", "finance_confidential"],
        "is_active": True,
    },
    {
        "role_id": "sales",
        "display_name": "Sales",
        "description": "Sales and business development",
        "allowed_classifications": ["public", "internal"],
        "is_active": True,
    },
    {
        "role_id": "engineering_it",
        "display_name": "Engineering / IT",
        "description": "Engineering, DevOps, and IT",
        "allowed_classifications": ["public", "internal"],
        "is_active": True,
    },
]

# ---------------------------------------------------------------------------
# Demo users — one per role, plus a VP with two roles to show multi-role
# ---------------------------------------------------------------------------

DEMO_USERS = [
    {
        "user_id": "demo_exec",
        "email": "exec@demo.com",
        "password": "exec123",
        "name": "Alex Chen (CEO)",
        "roles": ["executive_management"],
    },
    {
        "user_id": "demo_hr",
        "email": "hr@demo.com",
        "password": "hr123",
        "name": "Sam Rivera (HR Director)",
        "roles": ["human_resources"],
    },
    {
        "user_id": "demo_finance",
        "email": "finance@demo.com",
        "password": "finance123",
        "name": "Jordan Kim (CFO)",
        "roles": ["finance"],
    },
    {
        "user_id": "demo_sales",
        "email": "sales@demo.com",
        "password": "sales123",
        "name": "Morgan Davis (Sales Manager)",
        "roles": ["sales"],
    },
    {
        "user_id": "demo_eng",
        "email": "engineer@demo.com",
        "password": "eng123",
        "name": "Taylor Park (Tech Lead)",
        "roles": ["engineering_it"],
    },
    {
        "user_id": "demo_vp_finance",
        "email": "vp@demo.com",
        "password": "vp123",
        "name": "Casey Wong (VP Finance)",
        "roles": ["executive_management", "finance"],  # multi-role
    },
]


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def seed() -> None:
    s = get_settings()
    db = firestore.Client(project=s.gcp_project_id, database="(default)")
    now = datetime.now(timezone.utc).isoformat()

    print("Seeding roles…")
    for role in ROLES:
        db.collection("roles").document(role["role_id"]).set({**role, "created_at": now})
        print(f"  ✓ {role['display_name']}")

    print("\nSeeding demo users…")
    for u in DEMO_USERS:
        salt = secrets.token_hex(16)
        db.collection("users").document(u["user_id"]).set({
            "user_id": u["user_id"],
            "email": u["email"],
            "password_hash": _hash(u["password"], salt),
            "salt": salt,
            "name": u["name"],
            "roles": u["roles"],
            "is_active": True,
            "is_demo": True,
            "created_at": now,
        })
        print(f"  ✓ {u['email']:<28} {u['password']:<15} roles: {u['roles']}")

    print("\nDone.")
    print("\n── DEMO CREDENTIALS (never use in production) ──")
    for u in DEMO_USERS:
        print(f"  {u['email']:<28} {u['password']:<12}  {u['roles']}")


if __name__ == "__main__":
    seed()
