from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from src.auth.dependency import get_current_user, get_raw_token
from src.auth.models import TokenData
from src.auth.service import login, logout

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthResponse(BaseModel):
    token: str
    user_id: str
    email: str
    name: str
    roles: list[str]
    role_display_names: list[str]


@router.post("/login", response_model=AuthResponse)
def auth_login(req: LoginRequest) -> AuthResponse:
    result = login(req.email, req.password)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token, data = result
    return AuthResponse(
        token=token,
        user_id=data.user_id,
        email=data.email,
        name=data.name,
        roles=data.roles,
        role_display_names=data.role_display_names,
    )


@router.post("/logout")
def auth_logout(
    raw_token: str = Depends(get_raw_token),
    _user: TokenData = Depends(get_current_user),
) -> dict:
    logout(raw_token)
    return {"status": "logged out"}


@router.get("/me", response_model=AuthResponse)
def auth_me(user: TokenData = Depends(get_current_user)) -> AuthResponse:
    return AuthResponse(
        token="",
        user_id=user.user_id,
        email=user.email,
        name=user.name,
        roles=user.roles,
        role_display_names=user.role_display_names,
    )
