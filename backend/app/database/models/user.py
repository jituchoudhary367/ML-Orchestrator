"""User, Team, and AuditLog ORM models."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import relationship

from app.database.base import Base


class UserRole(str, enum.Enum):
    admin = "admin"
    team_lead = "team_lead"
    data_scientist = "data_scientist"
    viewer = "viewer"


class Team(Base):
    __tablename__ = "teams"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    members = relationship("User", back_populates="team")
    projects = relationship("Project", back_populates="team")


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), nullable=False, unique=True, index=True)
    name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=True)  # null for OAuth-only users
    avatar_url = Column(String(500), nullable=True)

    role = Column(
        SAEnum(UserRole, native_enum=False),
        nullable=False,
        default=UserRole.data_scientist,
    )

    team_id = Column(String(36), ForeignKey("teams.id"), nullable=True)

    # OAuth
    oauth_provider = Column(String(50), nullable=True)   # google | github
    oauth_id = Column(String(255), nullable=True)

    # API key (hashed; plain key shown once at creation)
    api_key_hash = Column(String(255), nullable=True)

    # Bring Your Own Key (BYOK) settings
    llm_provider = Column(String(50), nullable=True, default="groq")
    llm_model = Column(String(100), nullable=True)
    encrypted_llm_api_key = Column(Text, nullable=True)

    # Notification preferences (JSON stored as text)
    notification_prefs = Column(Text, nullable=True, default='{"in_app": true, "email": false, "slack": false}')

    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)

    # Relationships
    team = relationship("Team", back_populates="members")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete")
    audit_logs = relationship("AuditLog", back_populates="user", cascade="all, delete")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    action = Column(String(100), nullable=False)   # e.g. "project.create", "deployment.rollback"
    resource_type = Column(String(50), nullable=True)  # project | model | deployment | user
    resource_id = Column(String(36), nullable=True)
    details = Column(Text, nullable=True)           # JSON blob
    ip_address = Column(String(45), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="audit_logs")
