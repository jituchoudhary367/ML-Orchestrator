"""
Auth schemas — stub for future multi-tenant RBAC.
MVP: single-user mode, no authentication enforced.
"""
from pydantic import BaseModel


class UserStub(BaseModel):
    """
    Placeholder for future user model.
    TODO (Level 3 roadmap): Implement JWT auth with roles:
    Admin / Team Lead / Data Scientist / Viewer
    """
    id: str = "default-user"
    username: str = "admin"
    role: str = "admin"
