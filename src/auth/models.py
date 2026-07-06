from pydantic import BaseModel


class Role(BaseModel):
    role_id: str
    display_name: str
    description: str
    # Union of classification levels this role may see
    allowed_classifications: list[str]
    is_active: bool = True
    created_at: str = ""


class User(BaseModel):
    user_id: str
    email: str
    password_hash: str
    salt: str
    name: str
    # Multi-role: a VP of Finance can be ["executive_management", "finance"]
    roles: list[str]
    is_active: bool = True
    is_demo: bool = False
    created_at: str = ""


class Session(BaseModel):
    session_id: str
    user_id: str
    created_at: str
    expires_at: str
    is_active: bool = True


class TokenData(BaseModel):
    """Decoded session data carried through every authenticated request."""
    user_id: str
    email: str
    name: str
    roles: list[str]
    role_display_names: list[str]
