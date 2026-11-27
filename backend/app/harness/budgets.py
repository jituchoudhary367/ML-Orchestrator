"""Execution Budget Controller for agent-level and workflow-level limits."""
from __future__ import annotations

import threading
import time
from typing import Any

from pydantic import BaseModel

from app.harness.contracts import BudgetLimits
from app.harness.types import BudgetExceededError


class BudgetUsage(BaseModel):
    """Mutable usage counters tracked during an execution or workflow."""

    duration_seconds: float = 0.0
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    tool_calls: int = 0
    retries: int = 0
    context_bytes: int = 0
    peak_memory_mb: float = 0.0


class BudgetController:
    """
    Enforces configurable execution budgets at agent and optional workflow levels.
    Thread-safe so concurrent or background operations meter atomically.
    """

    def __init__(
        self,
        limits: BudgetLimits,
        scope: str = "agent",
        parent_workflow_budget: "BudgetController | None" = None,
    ):
        self.limits = limits
        self.scope = scope
        self.parent = parent_workflow_budget
        self.usage = BudgetUsage()
        self._start_time = time.monotonic()
        self._lock = threading.Lock()

    def elapsed_seconds(self) -> float:
        return time.monotonic() - self._start_time

    def remaining_seconds(self) -> float:
        remaining = self.limits.max_duration_seconds - self.elapsed_seconds()
        if self.parent is not None:
            remaining = min(remaining, self.parent.remaining_seconds())
        return max(0.0, remaining)

    def check_context_size(self, context_bytes: int) -> None:
        with self._lock:
            self.usage.context_bytes = context_bytes
            if context_bytes > self.limits.max_context_bytes:
                raise BudgetExceededError(
                    "max_context_bytes",
                    self.limits.max_context_bytes,
                    context_bytes,
                    scope=self.scope,
                )
        if self.parent is not None:
            self.parent.check_context_size(context_bytes)

    def check_time_budget(self) -> float:
        elapsed = self.elapsed_seconds()
        with self._lock:
            self.usage.duration_seconds = round(elapsed, 4)
        if elapsed > self.limits.max_duration_seconds:
            raise BudgetExceededError(
                "max_duration_seconds",
                self.limits.max_duration_seconds,
                round(elapsed, 3),
                scope=self.scope,
            )
        if self.parent is not None:
            self.parent.check_time_budget()
        return self.remaining_seconds()

    def check_memory_budget(self) -> None:
        if self.limits.max_memory_mb is None and (self.parent is None or self.parent.limits.max_memory_mb is None):
            return
        try:
            import psutil
            rss_mb = psutil.Process().memory_info().rss / (1024 * 1024)
        except Exception:
            return
        with self._lock:
            self.usage.peak_memory_mb = max(self.usage.peak_memory_mb, round(rss_mb, 2))
        if self.limits.max_memory_mb is not None and rss_mb > self.limits.max_memory_mb:
            raise BudgetExceededError(
                "max_memory_mb",
                self.limits.max_memory_mb,
                round(rss_mb, 2),
                scope=self.scope,
            )
        if self.parent is not None:
            self.parent.check_memory_budget()

    def reserve_llm_call(self) -> None:
        """Verify LLM call budget before making an external LLM request."""
        self.check_time_budget()
        with self._lock:
            next_calls = self.usage.llm_calls + 1
            if next_calls > self.limits.max_llm_calls:
                raise BudgetExceededError(
                    "max_llm_calls",
                    self.limits.max_llm_calls,
                    next_calls,
                    scope=self.scope,
                )
            if self.limits.max_tokens > 0 and self.usage.total_tokens >= self.limits.max_tokens:
                raise BudgetExceededError(
                    "max_tokens",
                    self.limits.max_tokens,
                    self.usage.total_tokens,
                    scope=self.scope,
                )
        if self.parent is not None:
            self.parent.reserve_llm_call()

    def record_llm_usage(
        self,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        cost_usd: float = 0.0,
    ) -> None:
        tokens = total_tokens or (prompt_tokens + completion_tokens)
        with self._lock:
            self.usage.llm_calls += 1
            self.usage.prompt_tokens += max(0, prompt_tokens)
            self.usage.completion_tokens += max(0, completion_tokens)
            self.usage.total_tokens += max(0, tokens)
            self.usage.cost_usd += max(0.0, cost_usd)

            if self.usage.llm_calls > self.limits.max_llm_calls:
                raise BudgetExceededError(
                    "max_llm_calls",
                    self.limits.max_llm_calls,
                    self.usage.llm_calls,
                    scope=self.scope,
                )
            if self.limits.max_tokens > 0 and self.usage.total_tokens > self.limits.max_tokens:
                raise BudgetExceededError(
                    "max_tokens",
                    self.limits.max_tokens,
                    self.usage.total_tokens,
                    scope=self.scope,
                )
        if self.parent is not None:
            self.parent.record_llm_usage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
            )

    def consume_tool_call(self) -> None:
        self.check_time_budget()
        with self._lock:
            next_calls = self.usage.tool_calls + 1
            if next_calls > self.limits.max_tool_calls:
                raise BudgetExceededError(
                    "max_tool_calls",
                    self.limits.max_tool_calls,
                    next_calls,
                    scope=self.scope,
                )
            self.usage.tool_calls = next_calls
        if self.parent is not None:
            self.parent.consume_tool_call()

    def consume_retry(self) -> None:
        with self._lock:
            next_retries = self.usage.retries + 1
            if next_retries > self.limits.max_retries:
                raise BudgetExceededError(
                    "max_retries",
                    self.limits.max_retries,
                    next_retries,
                    scope=self.scope,
                )
            self.usage.retries = next_retries
        if self.parent is not None:
            self.parent.consume_retry()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self.usage.duration_seconds = round(self.elapsed_seconds(), 4)
            return {
                "scope": self.scope,
                "limits": self.limits.model_dump(),
                "usage": self.usage.model_dump(),
            }


def default_workflow_budget() -> BudgetController:
    """Default workflow-wide budget controller across all pipeline stages."""
    return BudgetController(
        limits=BudgetLimits(
            max_duration_seconds=3600.0,
            max_llm_calls=25,
            max_tokens=100_000,
            max_tool_calls=250,
            max_retries=6,
            max_context_bytes=2_097_152,
        ),
        scope="workflow",
    )
