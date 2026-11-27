"""Execution Context and State Control for the Agent Harness."""
from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError

from app.harness.contracts import AgentContract, BudgetLimits
from app.harness.types import InputValidationError, StateValidationError
from app.orchestrator.state import MLState


class ArtifactRef(BaseModel):
    """Reference to a dataset, model, or generated pipeline artifact."""

    kind: str
    path: str
    exists: bool = False
    size_bytes: int | None = None


class StateValidationResult(BaseModel):
    """Outcome of validating an agent's state mutations against its contract."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    changed_fields: list[str] = Field(default_factory=list)
    output_keys_written: list[str] = Field(default_factory=list)
    diff_summary: dict[str, str] = Field(default_factory=dict)


class ExecutionContext(BaseModel):
    """Standardized execution context passed through the harness lifecycle."""

    workflow_id: str
    project_id: str
    user_id: str | None = None
    agent_id: str
    agent_version: str
    execution_id: str = Field(default_factory=lambda: f"exec_{uuid.uuid4().hex[:16]}")
    trace_id: str = Field(default_factory=lambda: f"trace_{uuid.uuid4().hex[:16]}")
    parent_execution_id: str | None = None
    dataset_refs: list[ArtifactRef] = Field(default_factory=list)
    artifact_refs: list[ArtifactRef] = Field(default_factory=list)
    state_snapshot: dict[str, Any] = Field(default_factory=dict)
    agent_context: dict[str, Any] = Field(default_factory=dict)
    budgets: BudgetLimits
    policy: dict[str, Any] = Field(default_factory=dict)
    cancelled: bool = False
    attempt: int = 0
    idempotency_key: str | None = None

    _cancel_check: Callable[[], bool] | None = None

    model_config = {"arbitrary_types_allowed": True}

    def attach_cancel_check(self, fn: Callable[[], bool] | None) -> None:
        self._cancel_check = fn

    def is_cancelled(self) -> bool:
        if self.cancelled:
            return True
        if self._cancel_check is not None:
            try:
                if self._cancel_check():
                    self.cancelled = True
                    return True
            except Exception:
                return False
        return False


def _inspect_artifact(kind: str, path: str | None) -> ArtifactRef | None:
    if not path:
        return None
    p = Path(path)
    exists = p.exists() and p.is_file()
    size = p.stat().st_size if exists else None
    return ArtifactRef(kind=kind, path=path, exists=exists, size_bytes=size)


def collect_artifact_refs(state: MLState) -> tuple[list[ArtifactRef], list[ArtifactRef]]:
    """Collect dataset and artifact references currently tracked in MLState."""
    dataset_refs: list[ArtifactRef] = []
    artifact_refs: list[ArtifactRef] = []

    for kind, path in (
        ("raw_dataset", state.dataset_path),
        ("cleaned_dataset", state.cleaned_dataset_path),
        ("feature_set", state.feature_set_path),
    ):
        ref = _inspect_artifact(kind, path)
        if ref:
            dataset_refs.append(ref)

    for kind, path in (
        ("preprocessor", state.preprocessor_path),
        ("best_model", state.best_model_path),
    ):
        ref = _inspect_artifact(kind, path)
        if ref:
            artifact_refs.append(ref)

    return dataset_refs, artifact_refs


def estimate_context_bytes(payload: dict[str, Any]) -> int:
    """Estimate UTF-8 byte size of a serialized context dictionary."""
    try:
        return len(json.dumps(payload, default=str).encode("utf-8"))
    except Exception:
        return len(str(payload).encode("utf-8"))


class StateController:
    """Enforces bounded agent state snapshots, input contracts, and state mutation policies."""

    _BASE_IDENTIFIERS = {"project_id", "user_id", "dataset_id", "dataset_path", "objective", "status", "current_stage"}

    @classmethod
    def validate_inputs(
        cls,
        state: MLState,
        contract: AgentContract,
        extra_inputs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Validate required state fields and Pydantic input schema."""
        missing_fields: list[str] = []
        for field_name in contract.required_state_fields:
            val = getattr(state, field_name, None)
            if val is None or (isinstance(val, (str, list, dict)) and len(val) == 0):
                missing_fields.append(field_name)

        if missing_fields:
            raise InputValidationError(
                f"Agent '{contract.agent_id}' missing required state fields: {missing_fields}",
                details={"agent_id": contract.agent_id, "missing_fields": missing_fields},
            )

        candidate_payload = state.model_dump()
        if extra_inputs:
            candidate_payload.update(extra_inputs)

        try:
            validated = contract.input_schema.model_validate(candidate_payload)
        except ValidationError as exc:
            raise InputValidationError(
                f"Input schema validation failed for '{contract.agent_id}': {exc.errors()}",
                details={"agent_id": contract.agent_id, "errors": exc.errors()},
            ) from exc

        return validated.model_dump()

    @classmethod
    def build_bounded_state(cls, full_state: MLState, contract: AgentContract) -> MLState:
        """
        Build an isolated, bounded MLState copy exposing only fields allowed by the contract.
        Prevents accidental mutation of the authoritative state and limits context bloat.
        """
        allowed_read = set(contract.readable_state_fields) | cls._BASE_IDENTIFIERS
        raw = full_state.model_dump()

        # Keep base defaults for fields not in readable_state_fields
        bounded_data: dict[str, Any] = {
            "project_id": full_state.project_id,
            "dataset_path": full_state.dataset_path,
            "objective": full_state.objective,
        }
        for field_name in allowed_read:
            if field_name in raw:
                bounded_data[field_name] = copy.deepcopy(raw[field_name])

        # Bound agent_outputs to avoid passing large historical blobs to unrelated agents
        if contract.agent_id in full_state.agent_outputs:
            bounded_data["agent_outputs"] = {
                contract.agent_id: copy.deepcopy(full_state.agent_outputs[contract.agent_id])
            }
        else:
            bounded_data["agent_outputs"] = {}

        # Preserve workflow_id / trace_id if present on MLState
        for trace_field in ("workflow_id", "trace_id"):
            if trace_field in raw:
                bounded_data[trace_field] = raw[trace_field]

        return MLState.model_validate(bounded_data)

    @classmethod
    def build_execution_context(
        cls,
        *,
        full_state: MLState,
        bounded_state: MLState,
        contract: AgentContract,
        validated_inputs: dict[str, Any],
        workflow_id: str,
        trace_id: str,
        execution_id: str,
        parent_execution_id: str | None = None,
        attempt: int = 0,
        idempotency_key: str | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> ExecutionContext:
        dataset_refs, artifact_refs = collect_artifact_refs(full_state)
        snapshot = bounded_state.model_dump(exclude={"agent_outputs"})
        ctx = ExecutionContext(
            workflow_id=workflow_id,
            project_id=full_state.project_id,
            user_id=full_state.user_id,
            agent_id=contract.agent_id,
            agent_version=contract.version,
            execution_id=execution_id,
            trace_id=trace_id,
            parent_execution_id=parent_execution_id,
            dataset_refs=dataset_refs,
            artifact_refs=artifact_refs,
            state_snapshot=snapshot,
            agent_context=validated_inputs,
            budgets=contract.budgets.model_copy(),
            policy={
                "allowed_tools": list(contract.allowed_tools),
                "restricted_operations": list(contract.restricted_operations),
                "writable_state_fields": list(contract.writable_state_fields),
                "escalation_behavior": contract.escalation_behavior,
            },
            attempt=attempt,
            idempotency_key=idempotency_key,
        )
        ctx.attach_cancel_check(cancel_check)
        return ctx

    @classmethod
    def validate_state_transition(
        cls,
        agent_id: str,
        before_bounded: MLState,
        after: MLState,
        contract: AgentContract,
    ) -> StateValidationResult:
        """Verify that an agent only mutated state fields authorized by its contract."""
        errors: list[str] = []
        warnings: list[str] = []
        changed_fields: list[str] = []
        diff_summary: dict[str, str] = {}

        if not isinstance(after, MLState):
            return StateValidationResult(
                valid=False,
                errors=[f"Agent '{agent_id}' returned {type(after).__name__} instead of MLState."],
            )

        before_dump = before_bounded.model_dump()
        after_dump = after.model_dump()
        writable = set(contract.writable_state_fields)

        for field_name, before_val in before_dump.items():
            if field_name == "agent_outputs":
                continue
            after_val = after_dump.get(field_name)
            if after_val != before_val:
                if field_name not in writable:
                    errors.append(
                        f"Unauthorized state mutation on '{field_name}' by agent '{agent_id}'. "
                        f"Allowed writable fields: {sorted(writable)}"
                    )
                else:
                    changed_fields.append(field_name)
                    diff_summary[field_name] = _summarize_value(after_val)

        # Enforce status transition rules
        if after.status != before_bounded.status:
            if agent_id in ("reviewer", "reviewer_pre"):
                if after.status not in ("blocked", before_bounded.status):
                    errors.append(f"Reviewer agent set invalid status '{after.status}'.")
            else:
                errors.append(
                    f"Agent '{agent_id}' is not permitted to mutate pipeline status to '{after.status}'."
                )

        # Validate agent_outputs scoping: agent may only write its own key
        allowed_output_keys = {agent_id, contract.canonical_agent_id}
        if agent_id == "reviewer":
            allowed_output_keys.update({"reviewer_pre", "reviewer_post"})

        before_outputs = before_dump.get("agent_outputs", {})
        after_outputs = after_dump.get("agent_outputs", {})
        output_keys_written: list[str] = []

        for key, val in after_outputs.items():
            if key not in before_outputs or before_outputs[key] != val:
                if key not in allowed_output_keys:
                    errors.append(
                        f"Agent '{agent_id}' wrote unauthorized agent_outputs key '{key}'."
                    )
                else:
                    output_keys_written.append(key)

        for key in before_outputs:
            if key not in after_outputs:
                errors.append(f"Agent '{agent_id}' deleted existing agent_outputs key '{key}'.")

        return StateValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            changed_fields=changed_fields,
            output_keys_written=output_keys_written,
            diff_summary=diff_summary,
        )

    @classmethod
    def commit_validated_diff(
        cls,
        authoritative_state: MLState,
        after_bounded: MLState,
        validation_result: StateValidationResult,
    ) -> MLState:
        """Apply only contract-validated mutations onto the authoritative MLState."""
        if not validation_result.valid:
            raise StateValidationError(
                "Cannot commit invalid state transition: " + "; ".join(validation_result.errors),
                details={"errors": validation_result.errors},
            )

        for field_name in validation_result.changed_fields:
            setattr(authoritative_state, field_name, copy.deepcopy(getattr(after_bounded, field_name)))

        for key in validation_result.output_keys_written:
            authoritative_state.agent_outputs[key] = copy.deepcopy(after_bounded.agent_outputs[key])

        return authoritative_state


def _summarize_value(val: Any) -> str:
    if val is None:
        return "None"
    if isinstance(val, (bool, int, float)):
        return repr(val)
    if isinstance(val, str):
        return val if len(val) <= 120 else f"{val[:117]}..."
    if isinstance(val, list):
        return f"list(len={len(val)})"
    if isinstance(val, dict):
        return f"dict(keys={list(val.keys())[:8]})"
    return type(val).__name__
