"""
Idempotency key management for ML Orchestrator AI.

Prevents duplicate resource creation when the same command is retried.

Usage:
    key = IdempotencyService(db).check_or_create(
        key="create-workflow-abc123",
        user_id=user.id,
        operation="start_workflow",
    )
    if key.already_exists:
        return key.cached_response
    # ... do work ...
    IdempotencyService(db).complete(key.id, response_data)
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any

from sqlalchemy import Column, DateTime, Index, String, Text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.base import Base


class IdempotencyKey(Base):
    """Stores idempotency keys to prevent duplicate command execution."""
    __tablename__ = "idempotency_keys"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    key = Column(String(255), nullable=False, unique=True, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    operation = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending | completed | failed
    request_hash = Column(String(64), nullable=True)  # SHA-256 of request body
    response_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    completed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True, index=True)

    __table_args__ = (
        Index("ix_idempotency_user_op", "user_id", "operation"),
    )


class IdempotencyResult:
    def __init__(self, record: IdempotencyKey, already_exists: bool):
        self.record = record
        self.already_exists = already_exists
        self.cached_response: dict[str, Any] | None = None
        if already_exists and record.response_json:
            try:
                self.cached_response = json.loads(record.response_json)
            except Exception:
                self.cached_response = None


class IdempotencyService:
    """Manage idempotency keys for safe command retries."""

    EXPIRY_HOURS = 24  # Keys expire after 24 hours

    def __init__(self, db: Session):
        self.db = db

    def check_or_create(
        self,
        key: str,
        operation: str,
        user_id: str | None = None,
        request_hash: str | None = None,
    ) -> IdempotencyResult:
        """
        Check if an idempotency key already exists.
        If not, create it and return result with already_exists=False.
        If yes, return the existing record with already_exists=True.
        """
        now = datetime.now(timezone.utc)

        existing = (
            self.db.query(IdempotencyKey)
            .filter(
                IdempotencyKey.key == key,
                IdempotencyKey.expires_at > now,
            )
            .first()
        )

        if existing:
            if request_hash and existing.request_hash and existing.request_hash != request_hash:
                raise ValueError(f"Idempotency key '{key}' reused with conflicting request payload.")
            return IdempotencyResult(existing, already_exists=True)

        # Create new key safely under concurrent races using unique key constraint
        record = IdempotencyKey(
            key=key,
            user_id=user_id,
            operation=operation,
            request_hash=request_hash,
            status="pending",
            expires_at=now + timedelta(hours=self.EXPIRY_HOURS),
        )
        try:
            self.db.add(record)
            self.db.commit()
            self.db.refresh(record)
            return IdempotencyResult(record, already_exists=False)
        except IntegrityError:
            self.db.rollback()
            raced = (
                self.db.query(IdempotencyKey)
                .filter(IdempotencyKey.key == key)
                .first()
            )
            if raced is None:
                raise
            if request_hash and raced.request_hash and raced.request_hash != request_hash:
                raise ValueError(f"Idempotency key '{key}' reused with conflicting request payload.")
            return IdempotencyResult(raced, already_exists=True)

    def complete(
        self,
        record_id: str,
        response: dict[str, Any],
    ) -> bool:
        """Mark an idempotency key as completed with the response."""
        record = self.db.query(IdempotencyKey).filter(IdempotencyKey.id == record_id).first()
        if not record:
            return False
        record.status = "completed"
        record.response_json = json.dumps(response, default=str)
        record.completed_at = datetime.now(timezone.utc)
        self.db.commit()
        return True

    def fail(self, record_id: str, error: str) -> bool:
        """Mark an idempotency key as failed."""
        record = self.db.query(IdempotencyKey).filter(IdempotencyKey.id == record_id).first()
        if not record:
            return False
        record.status = "failed"
        record.response_json = json.dumps({"error": error})
        record.completed_at = datetime.now(timezone.utc)
        self.db.commit()
        return True

    def cleanup_expired(self) -> int:
        """Remove expired keys. Call periodically."""
        now = datetime.now(timezone.utc)
        count = (
            self.db.query(IdempotencyKey)
            .filter(IdempotencyKey.expires_at < now)
            .delete()
        )
        self.db.commit()
        return count
