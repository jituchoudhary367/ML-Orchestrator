"""
SQLAlchemy models for Evidence, Claims, and Provenance Lineage.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Column, DateTime, Float, ForeignKey, Index, String, Text

from app.database.base import Base


class EvidenceModel(Base):
    """Persistent storage for registered evidence records."""

    __tablename__ = "evidence_records"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    evidence_id = Column(String(64), nullable=False, unique=True, index=True)
    evidence_type = Column(String(64), nullable=False, index=True)
    source_type = Column(String(64), nullable=False, index=True)
    source_identifier = Column(String(255), nullable=False)

    workflow_id = Column(String(64), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(String(64), nullable=False, index=True)
    execution_id = Column(String(64), nullable=False, index=True)
    trace_id = Column(String(64), nullable=True, index=True)

    dataset_or_artifact_ref = Column(String(500), nullable=True)
    sha256_hash = Column(String(64), nullable=True, index=True)
    file_size_bytes = Column(BigInteger, nullable=True)
    verification_status = Column(String(32), nullable=False, default="verified")

    metadata_json = Column(Text, nullable=True)
    payload_summary_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_evidence_workflow_agent", "workflow_id", "agent_id"),
        Index("ix_evidence_project_type", "project_id", "evidence_type"),
    )


class ClaimModel(Base):
    """Persistent storage for claims asserted by agents, tools, or system."""

    __tablename__ = "claim_records"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    claim_id = Column(String(64), nullable=False, unique=True, index=True)
    statement = Column(Text, nullable=False)
    claim_type = Column(String(64), nullable=False, index=True)
    value_json = Column(Text, nullable=True)

    workflow_id = Column(String(64), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(String(64), nullable=False, index=True)
    execution_id = Column(String(64), nullable=False, index=True)

    verification_status = Column(String(32), nullable=False, default="unverified", index=True)
    confidence = Column(Float, nullable=False, default=1.0)
    evidence_refs_json = Column(Text, nullable=True)
    verification_details_json = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_claim_workflow_agent", "workflow_id", "agent_id"),
        Index("ix_claim_project_status", "project_id", "verification_status"),
    )


class ProvenanceEdgeModel(Base):
    """Persistent directed edge in the pipeline lineage graph."""

    __tablename__ = "provenance_edges"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    edge_id = Column(String(64), nullable=False, unique=True, index=True)
    workflow_id = Column(String(64), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    source_node_type = Column(String(64), nullable=False, index=True)
    source_node_id = Column(String(255), nullable=False, index=True)
    target_node_type = Column(String(64), nullable=False, index=True)
    target_node_id = Column(String(255), nullable=False, index=True)
    relationship_type = Column(String(64), nullable=False, index=True)

    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_edge_workflow_rel", "workflow_id", "relationship_type"),
        Index("ix_edge_source", "source_node_type", "source_node_id"),
        Index("ix_edge_target", "target_node_type", "target_node_id"),
    )
