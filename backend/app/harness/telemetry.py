"""
Structured Harness Telemetry, Secret Redaction, and Multi-Sink Emission.

Integrates with:
- Structured JSON logging (`ml_orchestrator.harness`)
- Prometheus metrics (`app/middleware/metrics.py`)
- Transactional Outbox DomainEvents (`app/events/outbox.py`)
- Durable DB persistence (`AgentExecutionRecord`)
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from dataclasses import asdict
from app.database.models.harness import AgentExecutionRecord
from app.events.outbox import emit_event
from app.events.schemas import DomainEvent
from app.events.types import EventType
from app.harness.session import LLMCallRecord
from app.harness.tool_gateway import ToolExecutionRecord
from app.harness.types import ExecutionOutcome, FailureCategory, ValidationStatus
from app.harness.validation import ValidationResult
from app.middleware.metrics import (
    harness_budget_exhaustions_total,
    harness_execution_duration_seconds,
    harness_executions_total,
    harness_validation_failures_total,
)

logger = logging.getLogger("ml_orchestrator.harness")

_SECRET_KEY_EXACT = {"token", "secret", "password", "authorization", "credential"}
_SECRET_KEY_FRAGMENTS = (
    "api_key",
    "secret",
    "password",
    "authorization",
    "encrypted_llm_api_key",
    "credential",
    "access_token",
    "refresh_token",
    "auth_token",
    "bearer_token",
    "id_token",
)
_TOKEN_VALUE_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{12,}|gsk_[A-Za-z0-9_\-]{12,}|Bearer\s+[A-Za-z0-9._\-]+)")
_DB_URI_SECRET_RE = re.compile(r"([a-zA-Z0-9+._-]+://[^:\s/@]+:)([^@\s/]+)(@)")


def _is_secret_key(key_lower: str) -> bool:
    if key_lower in _SECRET_KEY_EXACT:
        return True
    return any(frag in key_lower for frag in _SECRET_KEY_FRAGMENTS)


def redact_sensitive(value: Any, *, max_str_len: int = 500) -> Any:
    """Recursively redact secrets/credentials and truncate overly long strings."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if _is_secret_key(key_lower):
                cleaned[k] = "***REDACTED***"
            else:
                cleaned[k] = redact_sensitive(v, max_str_len=max_str_len)
        return cleaned
    if isinstance(value, list):
        if len(value) > 50:
            return [redact_sensitive(item, max_str_len=max_str_len) for item in value[:50]] + [
                f"...({len(value) - 50} more items)"
            ]
        return [redact_sensitive(item, max_str_len=max_str_len) for item in value]
    if isinstance(value, str):
        masked = _TOKEN_VALUE_RE.sub("***REDACTED_TOKEN***", value)
        masked = _DB_URI_SECRET_RE.sub(r"\1***REDACTED***\3", masked)
        if len(masked) > max_str_len:
            return masked[: max_str_len - 3] + "..."
        return masked
    return value


class ExecutionTelemetry(BaseModel):
    """Structured telemetry record produced for every harness-managed execution."""

    workflow_id: str
    trace_id: str
    execution_id: str
    parent_execution_id: str | None = None
    project_id: str
    agent_id: str
    agent_version: str
    attempt: int = 0
    status: ExecutionOutcome
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
    input_artifacts: list[dict[str, Any]] = Field(default_factory=list)
    output_artifacts: list[dict[str, Any]] = Field(default_factory=list)
    tool_records: list[ToolExecutionRecord] = Field(default_factory=list)
    llm_records: list[dict[str, Any]] = Field(default_factory=list)
    llm_calls_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    retry_count: int = 0
    failure_category: FailureCategory | None = None
    error_message: str | None = None
    validation_result: ValidationResult | None = None
    budget_usage: dict[str, Any] = Field(default_factory=dict)
    state_mutation_summary: dict[str, Any] = Field(default_factory=dict)
    recovery_outcome: dict[str, Any] | None = None


class TelemetryEmitter:
    """Emits harness telemetry to logs, Prometheus, Outbox events, and DB."""

    @staticmethod
    def emit(
        telemetry: ExecutionTelemetry,
        *,
        db: Session | None = None,
        correlation_id: str | None = None,
        user_id: str | None = None,
        emit_outbox: bool = True,
    ) -> None:
        safe_error = redact_sensitive(telemetry.error_message) if telemetry.error_message else None
        safe_tools = [redact_sensitive(t.model_dump()) for t in telemetry.tool_records]
        safe_llms = [redact_sensitive(item) for item in telemetry.llm_records]
        safe_budget = redact_sensitive(telemetry.budget_usage)
        safe_mutations = redact_sensitive(telemetry.state_mutation_summary)
        safe_recovery = redact_sensitive(telemetry.recovery_outcome) if telemetry.recovery_outcome else None
        val_dict = telemetry.validation_result.model_dump() if telemetry.validation_result else None

        # 1. Prometheus metrics
        harness_executions_total.labels(agent_id=telemetry.agent_id, outcome=telemetry.status.value).inc()
        harness_execution_duration_seconds.labels(agent_id=telemetry.agent_id).observe(telemetry.duration_seconds)

        if telemetry.validation_result and telemetry.validation_result.status in (
            ValidationStatus.INVALID,
            ValidationStatus.UNVERIFIED,
        ):
            harness_validation_failures_total.labels(
                agent_id=telemetry.agent_id,
                validation_stage="output",
            ).inc()

        if telemetry.status == ExecutionOutcome.BUDGET_EXHAUSTED:
            budget_name = (safe_recovery or {}).get("budget_name", "unknown")
            harness_budget_exhaustions_total.labels(
                agent_id=telemetry.agent_id,
                budget_name=str(budget_name),
            ).inc()

        # 2. Structured log
        logger.info(
            f"[HarnessTelemetry] agent={telemetry.agent_id} v{telemetry.agent_version} "
            f"status={telemetry.status.value} duration={telemetry.duration_seconds:.3f}s "
            f"tools={len(telemetry.tool_records)} llm_calls={telemetry.llm_calls_count} "
            f"tokens={telemetry.total_tokens} trace_id={telemetry.trace_id} "
            f"execution_id={telemetry.execution_id}"
        )

        # 3. DB persistence + Outbox event
        if db is None:
            return

        try:
            record = AgentExecutionRecord(
                execution_id=telemetry.execution_id,
                parent_execution_id=telemetry.parent_execution_id,
                workflow_id=telemetry.workflow_id,
                trace_id=telemetry.trace_id,
                project_id=telemetry.project_id,
                agent_id=telemetry.agent_id,
                agent_version=telemetry.agent_version,
                attempt=telemetry.attempt,
                status=telemetry.status.value,
                validation_status=telemetry.validation_result.status.value if telemetry.validation_result else None,
                failure_category=telemetry.failure_category.value if telemetry.failure_category else None,
                started_at=telemetry.started_at,
                completed_at=telemetry.completed_at,
                duration_seconds=telemetry.duration_seconds,
                llm_calls_count=telemetry.llm_calls_count,
                prompt_tokens=telemetry.prompt_tokens,
                completion_tokens=telemetry.completion_tokens,
                total_tokens=telemetry.total_tokens,
                estimated_cost_usd=telemetry.estimated_cost_usd,
                tool_calls_count=len(telemetry.tool_records),
                retry_count=telemetry.retry_count,
                input_artifacts_json=json.dumps(telemetry.input_artifacts, default=str),
                output_artifacts_json=json.dumps(telemetry.output_artifacts, default=str),
                tool_records_json=json.dumps(safe_tools, default=str),
                llm_records_json=json.dumps(safe_llms, default=str) if safe_llms else None,
                validation_result_json=json.dumps(val_dict, default=str) if val_dict else None,
                budget_usage_json=json.dumps(safe_budget, default=str),
                state_mutation_json=json.dumps(safe_mutations, default=str),
                recovery_outcome_json=json.dumps(safe_recovery, default=str) if safe_recovery else None,
                error_message=safe_error,
            )
            db.add(record)

            if emit_outbox:
                event_type = EventType.HARNESS_EXECUTION_COMPLETED
                if telemetry.status == ExecutionOutcome.BUDGET_EXHAUSTED:
                    event_type = EventType.HARNESS_BUDGET_EXHAUSTED
                elif telemetry.failure_category == FailureCategory.POLICY_VIOLATION:
                    event_type = EventType.HARNESS_POLICY_VIOLATION
                elif telemetry.failure_category == FailureCategory.STATE_VALIDATION_FAILURE:
                    event_type = EventType.HARNESS_STATE_REJECTED
                elif telemetry.validation_result and not telemetry.validation_result.is_acceptable:
                    event_type = EventType.HARNESS_VALIDATION_FAILED

                emit_event(
                    db,
                    DomainEvent.create(
                        event_type=event_type,
                        entity_id=telemetry.execution_id,
                        project_id=telemetry.project_id,
                        workflow_id=telemetry.workflow_id,
                        user_id=user_id,
                        correlation_id=correlation_id or telemetry.trace_id,
                        payload={
                            "execution_id": telemetry.execution_id,
                            "workflow_id": telemetry.workflow_id,
                            "trace_id": telemetry.trace_id,
                            "agent_id": telemetry.agent_id,
                            "agent_version": telemetry.agent_version,
                            "attempt": telemetry.attempt,
                            "status": telemetry.status.value,
                            "duration_seconds": telemetry.duration_seconds,
                            "validation_status": telemetry.validation_result.status.value if telemetry.validation_result else None,
                            "failure_category": telemetry.failure_category.value if telemetry.failure_category else None,
                            "tool_calls_count": len(telemetry.tool_records),
                            "llm_calls_count": telemetry.llm_calls_count,
                            "total_tokens": telemetry.total_tokens,
                            "state_mutation_summary": safe_mutations,
                            "error": safe_error,
                        },
                    ),
                )

            db.commit()
        except Exception as exc:
            logger.warning(f"[HarnessTelemetry] Failed to persist telemetry record: {exc}")
            try:
                db.rollback()
            except Exception:
                pass

    @staticmethod
    def record_recovery_decision(
        db: Session | None,
        execution_id: str,
        recovery_payload: dict[str, Any],
    ) -> None:
        """Persist SelfHealer recovery decision onto the failed AgentExecutionRecord."""
        if db is None or not execution_id:
            return
        try:
            rec = (
                db.query(AgentExecutionRecord)
                .filter(AgentExecutionRecord.execution_id == execution_id)
                .first()
            )
            if rec:
                rec.recovery_outcome_json = json.dumps(redact_sensitive(recovery_payload), default=str)
                db.commit()
        except Exception as exc:
            logger.debug(f"Could not attach recovery outcome to {execution_id}: {exc}")
            try:
                db.rollback()
            except Exception:
                pass
