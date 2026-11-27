"""Database model for durable harness execution telemetry."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String, Text

from app.database.base import Base


class AgentExecutionRecord(Base):
    """Durable audit and telemetry record for every harness-managed agent execution."""

    __tablename__ = "agent_execution_records"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    execution_id = Column(String(64), nullable=False, unique=True, index=True)
    parent_execution_id = Column(String(64), nullable=True, index=True)
    workflow_id = Column(String(64), nullable=False, index=True)
    trace_id = Column(String(64), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    agent_id = Column(String(64), nullable=False, index=True)
    agent_version = Column(String(32), nullable=False)
    attempt = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, index=True)
    validation_status = Column(String(32), nullable=True)
    failure_category = Column(String(64), nullable=True, index=True)

    started_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Float, nullable=True)

    llm_calls_count = Column(Integer, nullable=False, default=0)
    prompt_tokens = Column(Integer, nullable=False, default=0)
    completion_tokens = Column(Integer, nullable=False, default=0)
    total_tokens = Column(Integer, nullable=False, default=0)
    estimated_cost_usd = Column(Float, nullable=False, default=0.0)
    tool_calls_count = Column(Integer, nullable=False, default=0)
    retry_count = Column(Integer, nullable=False, default=0)

    input_artifacts_json = Column(Text, nullable=True)
    output_artifacts_json = Column(Text, nullable=True)
    tool_records_json = Column(Text, nullable=True)
    llm_records_json = Column(Text, nullable=True)
    validation_result_json = Column(Text, nullable=True)
    budget_usage_json = Column(Text, nullable=True)
    state_mutation_json = Column(Text, nullable=True)
    recovery_outcome_json = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_exec_project_agent", "project_id", "agent_id"),
        Index("ix_exec_workflow_agent", "workflow_id", "agent_id"),
        Index("ix_exec_workflow_started", "workflow_id", "started_at"),
        Index("ix_exec_agent_status", "agent_id", "status"),
    )
