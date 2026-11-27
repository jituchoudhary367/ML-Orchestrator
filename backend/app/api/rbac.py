"""
RBAC middleware — FastAPI dependencies for authentication and role enforcement.
"""
import logging

from fastapi import Depends, HTTPException, Security, status, Query
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database.models.user import User, UserRole
from app.database.session import get_db
from app.services.auth_service import AuthService, decode_access_token

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


# ── Core user extraction ───────────────────────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    api_key: str | None = Security(api_key_header),
    token: str | None = Query(None, description="Fallback JWT token from query param (used for SSE)"),
    db: Session = Depends(get_db),
) -> User:
    """
    Extract current user from JWT bearer token, X-API-Key header, or token query param.
    Raises 401 if none is present or valid.
    """
    auth_service = AuthService(db)

    # Try Bearer JWT from header
    jwt_token = None
    if credentials and credentials.credentials:
        jwt_token = credentials.credentials
    elif token:
        jwt_token = token

    if jwt_token:
        payload = decode_access_token(jwt_token)
        if payload:
            user = auth_service.get_user_by_id(payload["sub"])
            if user and user.is_active:
                return user

    # Try API key
    if api_key:
        user = auth_service.get_user_by_api_key(api_key)
        if user and user.is_active:
            return user

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    api_key: str | None = Security(api_key_header),
    token: str | None = Query(None, description="Fallback JWT token from query param (used for SSE)"),
    db: Session = Depends(get_db),
) -> User | None:
    """Like get_current_user but returns None instead of raising 401."""
    try:
        return await get_current_user(credentials, api_key, token, db)
    except HTTPException:
        return None


# ── Role-checker factories ─────────────────────────────────────────────────

def _role_dependency(*allowed_roles: UserRole):
    async def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not authorized for this action.",
            )
        return current_user
    return checker


# Hierarchy: admin > team_lead > data_scientist > viewer
require_admin = _role_dependency(UserRole.admin)
require_team_lead = _role_dependency(UserRole.admin, UserRole.team_lead)
require_data_scientist = _role_dependency(
    UserRole.admin, UserRole.team_lead, UserRole.data_scientist
)
require_viewer = _role_dependency(
    UserRole.admin, UserRole.team_lead, UserRole.data_scientist, UserRole.viewer
)
# Alias — any authenticated user
require_authenticated = require_viewer


# ── Project-scoped access check ───────────────────────────────────────────

def check_project_access(project, user: User, require_write: bool = False) -> None:
    """
    Verify that `user` can access `project`.
    - Admins see everything.
    - Team members (same team_id) can read; team_lead+ can write.
    - A user who owns a project can always read/write it.
    """
    if user.role == UserRole.admin:
        return

    is_owner = (project.owner_id == user.id)
    same_team = project.team_id and (project.team_id == user.team_id)

    if not is_owner and not same_team:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project.",
        )

    if require_write and user.role == UserRole.viewer:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewers cannot perform write operations.",
        )


def list_accessible_project_ids(db: Session, user: User) -> list[str] | None:
    """
    Return None for admin (unrestricted access), or list of accessible project IDs
    for non-admin users based on project ownership or team membership.
    """
    if user.role == UserRole.admin:
        return None
    from sqlalchemy import or_
    from app.database.models.project import Project

    rows = (
        db.query(Project.id)
        .filter(
            or_(
                Project.owner_id == user.id,
                (Project.team_id == user.team_id) & (Project.team_id.isnot(None)),
            )
        )
        .all()
    )
    return [r[0] for r in rows]


def verify_project_id_access(
    db: Session,
    project_id: str,
    user: User,
    *,
    require_write: bool = False,
):
    """Fetch project by ID and enforce project-level RBAC access."""
    from app.database.models.project import Project

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    check_project_access(project, user, require_write=require_write)
    return project
