"""Runtime session binding via contextvars for active harness executions."""
from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.harness.budgets import BudgetController
    from app.harness.context import ExecutionContext
    from app.harness.tool_gateway import ToolExecutionRecord, ToolGateway


@dataclass
class LLMCallRecord:
    call_id: str
    model: str | None
    provider: str | None = None
    prompt_version: str = "v1"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float | None = None
    cost_source: str = "unavailable"
    duration_ms: float = 0.0
    started_at: str | None = None
    completed_at: str | None = None
    status: str = "success"
    error: str | None = None
    prompt_preview: str | None = None
    response_preview: str | None = None


@dataclass
class HarnessRunSession:
    """Holds live governance state for the currently executing agent."""

    context: "ExecutionContext"
    budget: "BudgetController"
    gateway: "ToolGateway"
    tool_records: list["ToolExecutionRecord"] = field(default_factory=list)
    llm_records: list[LLMCallRecord] = field(default_factory=list)
    extra_metadata: dict[str, Any] = field(default_factory=dict)


_active_session: ContextVar[HarnessRunSession | None] = ContextVar("harness_active_session", default=None)


def get_active_session() -> HarnessRunSession | None:
    return _active_session.get()


def set_active_session(session: HarnessRunSession) -> Token[HarnessRunSession | None]:
    return _active_session.set(session)


def reset_active_session(token: Token[HarnessRunSession | None]) -> None:
    _active_session.reset(token)
