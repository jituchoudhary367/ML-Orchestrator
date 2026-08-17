"""Dataset ORM model — extended with versioning and file type support."""
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database.base import Base


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(BigInteger, nullable=True)
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)

    # Phase 2: versioning
    version = Column(Integer, nullable=False, default=1)
    content_hash = Column(String(64), nullable=True, index=True)   # SHA-256 hex
    parent_id = Column(String(36), ForeignKey("datasets.id"), nullable=True)   # previous version
    file_type = Column(String(10), nullable=False, default="csv")  # csv|xlsx|parquet|json

    # Cached profiling result JSON (expensive to recompute)
    profile_json = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="datasets")
    children = relationship("Dataset", backref="parent", remote_side=[id], foreign_keys=[parent_id])
