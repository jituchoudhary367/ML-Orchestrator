"""
Auth API routes — login, register, OAuth, profile, API key management.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.api.rbac import get_current_user, get_optional_user, require_admin, require_team_lead
from app.database.models.user import User, UserRole
from app.database.session import get_db
from app.services.auth_service import AuthService, create_access_token

router = APIRouter()


# ── Schemas ────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    name: str
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class OAuthRequest(BaseModel):
    code: str
    redirect_uri: str | None = None


class UpdateProfileRequest(BaseModel):
    name: str | None = None
    notification_prefs: dict | None = None


class UpdateRoleRequest(BaseModel):
    role: UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict


class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    role: str
    team_id: str | None = None
    avatar_url: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


def _user_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "team_id": user.team_id,
        "avatar_url": user.avatar_url,
        "created_at": user.created_at.isoformat(),
        "last_login": user.last_login.isoformat() if user.last_login else None,
    }


# ── Routes ─────────────────────────────────────────────────────────────────

@router.post("/register", response_model=TokenResponse)
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    svc = AuthService(db)
    if svc.get_user_by_email(req.email):
        raise HTTPException(status_code=400, detail="Email already registered")

    # First user becomes admin
    is_first = db.query(User).count() == 0
    user = svc.create_user(
        email=req.email,
        name=req.name,
        password=req.password,
        role=UserRole.admin if is_first else UserRole.data_scientist,
    )
    from config import settings
    token = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token, 
        expires_in=settings.JWT_EXPIRY_HOURS * 3600,
        user=_user_to_dict(user)
    )


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    svc = AuthService(db)
    user = svc.authenticate_email_password(req.email, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    from config import settings
    token = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token, 
        expires_in=settings.JWT_EXPIRY_HOURS * 3600,
        user=_user_to_dict(user)
    )


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest, db: Session = Depends(get_db)):
    # Simulates sending an email
    return {"message": "If this email is registered, you will receive a reset link."}


@router.post("/oauth/google", response_model=TokenResponse)
async def oauth_google(req: OAuthRequest, db: Session = Depends(get_db)):
    auth_service = AuthService(db)
    try:
        user = await auth_service.google_login(req.code, req.redirect_uri)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    if not user:
        raise HTTPException(status_code=400, detail="Google OAuth failed")
    from config import settings
    token = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token, 
        expires_in=settings.JWT_EXPIRY_HOURS * 3600,
        user=_user_to_dict(user)
    )


@router.post("/oauth/github", response_model=TokenResponse)
async def oauth_github(req: OAuthRequest, db: Session = Depends(get_db)):
    auth_service = AuthService(db)
    user = await auth_service.github_login(req.code, req.redirect_uri)
    if not user:
        raise HTTPException(status_code=400, detail="GitHub OAuth failed")
    from config import settings
    token = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token, 
        expires_in=settings.JWT_EXPIRY_HOURS * 3600,
        user=_user_to_dict(user)
    )


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return _user_to_dict(current_user)


@router.put("/me")
def update_me(
    req: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = AuthService(db)
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    import json
    if "notification_prefs" in updates:
        updates["notification_prefs"] = json.dumps(updates["notification_prefs"])
    user = svc.update_user(current_user.id, **updates)
    return _user_to_dict(user)


@router.post("/api-keys")
def generate_api_key(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = AuthService(db)
    plain_key = svc.rotate_api_key(current_user.id)
    return {
        "api_key": plain_key,
        "note": "Store this key securely — it will only be shown once.",
    }


# ── BYOK LLM Settings ──────────────────────────────────────────────────────

@router.get("/me/llm-settings")
def get_llm_settings(current_user: User = Depends(get_current_user)):
    from app.services.llm_catalog_service import PROVIDER_ALIASES

    has_key = bool(current_user.encrypted_llm_api_key)
    provider = current_user.llm_provider
    if provider:
        low = provider.strip().lower()
        provider = PROVIDER_ALIASES.get(low, low)
    return {
        "llm_provider": provider,
        "llm_model": current_user.llm_model,
        "has_key": has_key,
    }


class UpdateLLMSettingsRequest(BaseModel):
    llm_provider: str
    llm_model: str | None = None
    llm_api_key: str | None = None
    allow_custom_model: bool = False


class ListLLMModelsRequest(BaseModel):
    provider: str
    api_key: str | None = None
    refresh: bool = False


@router.put("/me/llm-settings")
def update_llm_settings(
    req: UpdateLLMSettingsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.llm_catalog_service import (
        PROVIDER_ALIASES,
        CatalogFetchError,
        normalize_provider,
        validate_llm_selection,
    )
    from app.services.security import decrypt_api_key, encrypt_api_key

    try:
        normalized_provider = normalize_provider(req.llm_provider)
    except CatalogFetchError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    saved_provider_norm = None
    if current_user.llm_provider:
        low_saved = current_user.llm_provider.strip().lower()
        saved_provider_norm = PROVIDER_ALIASES.get(low_saved, low_saved)

    saved_decrypted_key: str | None = None
    if current_user.encrypted_llm_api_key and saved_provider_norm == normalized_provider:
        saved_decrypted_key = decrypt_api_key(current_user.encrypted_llm_api_key)

    submitted_key = req.llm_api_key.strip() if req.llm_api_key else None
    effective_key = submitted_key or saved_decrypted_key

    try:
        validate_llm_selection(
            normalized_provider,
            req.llm_model,
            submitted_key,
            effective_api_key=effective_key,
            allow_custom_model=req.allow_custom_model,
            existing_saved_provider=saved_provider_norm,
            existing_saved_model=current_user.llm_model,
            user_id=str(current_user.id),
            team_id=str(current_user.team_id) if current_user.team_id else None,
        )
    except CatalogFetchError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    current_user.llm_provider = normalized_provider
    if req.llm_model is not None:
        current_user.llm_model = req.llm_model.strip()

    if submitted_key:
        if normalized_provider == "ollama":
            current_user.encrypted_llm_api_key = encrypt_api_key("ollama")
        else:
            current_user.encrypted_llm_api_key = encrypt_api_key(submitted_key)
    elif normalized_provider == "ollama":
        current_user.encrypted_llm_api_key = encrypt_api_key("ollama")

    db.commit()
    return {
        "status": "ok",
        "message": "LLM Settings updated successfully",
        "llm_provider": current_user.llm_provider,
        "llm_model": current_user.llm_model,
        "has_key": bool(current_user.encrypted_llm_api_key),
    }


def _resolve_and_fetch_models(
    provider: str,
    api_key: str | None,
    refresh: bool,
    current_user: User | None,
) -> dict:
    from app.services.llm_catalog_service import (
        PROVIDER_ALIASES,
        CatalogFetchError,
        get_provider_models,
        normalize_provider,
    )
    from app.services.security import decrypt_api_key

    try:
        normalized_provider = normalize_provider(provider)
    except CatalogFetchError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    saved_provider_norm = None
    if current_user and current_user.llm_provider:
        low_saved = current_user.llm_provider.strip().lower()
        saved_provider_norm = PROVIDER_ALIASES.get(low_saved, low_saved)

    key_to_use = api_key.strip() if api_key else None
    if (
        not key_to_use
        and current_user is not None
        and current_user.encrypted_llm_api_key
        and saved_provider_norm == normalized_provider
    ):
        key_to_use = decrypt_api_key(current_user.encrypted_llm_api_key)

    try:
        catalog_resp = get_provider_models(
            normalized_provider,
            key_to_use,
            user_id=str(current_user.id) if current_user else None,
            team_id=str(current_user.team_id) if current_user and current_user.team_id else None,
            force_refresh=refresh,
        )
        return catalog_resp.model_dump()
    except CatalogFetchError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("/me/llm-models")
def list_llm_models(
    provider: str,
    api_key: str | None = None,
    refresh: bool = False,
    current_user: User | None = Depends(get_optional_user),
):
    return _resolve_and_fetch_models(provider, api_key, refresh, current_user)


@router.post("/me/llm-models")
def fetch_llm_models_catalog(
    req: ListLLMModelsRequest,
    current_user: User | None = Depends(get_optional_user),
):
    return _resolve_and_fetch_models(req.provider, req.api_key, req.refresh, current_user)


# ── User management (admin only) ───────────────────────────────────────────

@router.get("/users")
def list_users(
    skip: int = 0,
    limit: int = 50,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    svc = AuthService(db)
    users = svc.list_users(skip=skip, limit=limit)
    return [_user_to_dict(u) for u in users]


@router.put("/users/{user_id}/role")
def update_user_role(
    user_id: str,
    req: UpdateRoleRequest,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    # Only admins can promote to admin
    if req.role == UserRole.admin and current_user.role != UserRole.admin:
        raise HTTPException(status_code=403, detail="Only admins can grant admin role")
    svc = AuthService(db)
    user = svc.update_user(user_id, role=req.role)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return _user_to_dict(user)


@router.put("/users/{user_id}/team")
def assign_team(
    user_id: str,
    team_id: str,
    _: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    svc = AuthService(db)
    svc.assign_team(user_id, team_id)
    return {"status": "ok"}


# ── Team management ────────────────────────────────────────────────────────

@router.get("/teams")
def list_teams(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = AuthService(db)
    teams = svc.get_teams()
    return [{"id": t.id, "name": t.name, "description": t.description} for t in teams]


@router.post("/teams")
def create_team(
    name: str,
    description: str = "",
    _: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    svc = AuthService(db)
    team = svc.create_team(name=name, description=description)
    return {"id": team.id, "name": team.name}
