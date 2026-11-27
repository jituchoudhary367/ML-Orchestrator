"""Central Observability & Operational Intelligence Query Service.

All aggregations and drill-downs are strictly derived from real backend
telemetry: AgentExecutionRecord, Project, AgentTask, EvidenceModel,
ClaimModel, ProvenanceEdgeModel, EvaluationRunModel, QualityGateResultModel,
ObservabilityIncident, Experiment, and MLModel.
"""
from __future__ import annotations

import json
import logging
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database.models.evaluation import (
    CaseResultModel,
    EvaluationBaselineModel,
    EvaluationRunModel,
    EvaluatorResultModel,
    QualityGateResultModel,
)
from app.database.models.evidence import ClaimModel, EvidenceModel, ProvenanceEdgeModel
from app.database.models.experiment import Experiment
from app.database.models.harness import AgentExecutionRecord
from app.database.models.model import MLModel
from app.database.models.observability import ObservabilityIncident
from app.database.models.project import Project
from app.database.models.user import User, UserRole
from app.database.models.workflow import AgentTask
from app.harness.contracts import default_contract_registry
from app.harness.telemetry import redact_sensitive
from app.harness.types import ALL_AGENT_IDS
from app.observability.pricing import calculate_llm_cost, list_pricing_catalog

logger = logging.getLogger(__name__)

_FAILURE_STATUSES = {"failed", "rejected", "budget_exhausted", "requires_escalation"}
_SUCCESS_STATUSES = {"succeeded", "succeeded_with_warnings", "blocked"}


def _parse_json(raw: str | None, default: Any = None) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _time_cutoff(time_range: str | None) -> datetime | None:
    if not time_range or time_range == "all":
        return None
    mapping = {
        "1h": timedelta(hours=1),
        "6h": timedelta(hours=6),
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
    }
    delta = mapping.get(time_range)
    if not delta:
        return None
    # Stored datetimes in SQLite/Postgres are naive UTC in some legacy models
    return (datetime.now(timezone.utc) - delta).replace(tzinfo=None)


def _percentile(sorted_vals: list[float], pct: float) -> float | None:
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 4)
    return round(sorted_vals[int(f)] * (c - k) + sorted_vals[int(c)] * (k - f), 4)


def _to_naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class ObservabilityService:
    """Server-side query, aggregation, and RBAC-scoped trace inspection engine."""

    def __init__(self, db: Session):
        self.db = db

    def _scope_projects(self, user: User, requested_project_id: str | None = None) -> tuple[list[str] | None, dict[str, Project]]:
        """
        Return (allowed_project_ids | None for unrestricted admin, project_map).
        Raises 403 if a specific requested_project_id is unauthorized.
        """
        if user.role == UserRole.admin:
            projects = self.db.query(Project).all()
            pmap = {p.id: p for p in projects}
            if requested_project_id and requested_project_id not in pmap:
                # Could be non-existent project_id
                return [requested_project_id], pmap
            return ([requested_project_id] if requested_project_id else None), pmap

        q = self.db.query(Project).filter(
            or_(
                Project.owner_id == user.id,
                (Project.team_id == user.team_id) & (Project.team_id.isnot(None)),
            )
        )
        projects = q.all()
        pmap = {p.id: p for p in projects}
        if requested_project_id:
            if requested_project_id not in pmap:
                exists = self.db.query(Project.id).filter(Project.id == requested_project_id).first()
                if exists:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You do not have access to this project's observability data.",
                    )
                return [requested_project_id], pmap
            return [requested_project_id], pmap

        return list(pmap.keys()), pmap

    def _query_executions(
        self,
        *,
        allowed_project_ids: list[str] | None,
        since: datetime | None,
        agent_id: str | None = None,
        status_filter: str | None = None,
        failure_category: str | None = None,
    ) -> list[AgentExecutionRecord]:
        if allowed_project_ids is not None and len(allowed_project_ids) == 0:
            return []
        q = self.db.query(AgentExecutionRecord)
        if allowed_project_ids is not None:
            q = q.filter(AgentExecutionRecord.project_id.in_(allowed_project_ids))
        if since is not None:
            q = q.filter(AgentExecutionRecord.started_at >= since)
        if agent_id and agent_id != "all":
            q = q.filter(AgentExecutionRecord.agent_id == agent_id)
        if status_filter and status_filter != "all":
            q = q.filter(AgentExecutionRecord.status == status_filter)
        if failure_category and failure_category != "all":
            q = q.filter(AgentExecutionRecord.failure_category == failure_category)
        return q.order_by(AgentExecutionRecord.started_at.desc()).all()

    # ── 1. Overview KPIs ──────────────────────────────────────────────────────

    def get_overview(
        self,
        user: User,
        *,
        time_range: str = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        allowed_ids, pmap = self._scope_projects(user, project_id)
        since = _time_cutoff(time_range)
        records = self._query_executions(allowed_project_ids=allowed_ids, since=since)

        # Group into workflow runs using workflow_id
        by_wf: dict[str, list[AgentExecutionRecord]] = defaultdict(list)
        for r in records:
            by_wf[r.workflow_id].append(r)

        wf_total = len(by_wf)
        wf_success = 0
        wf_failed = 0
        wf_cancelled = 0
        wf_durations: list[float] = []

        # Check running workflows directly from Project table (scoped)
        proj_q = self.db.query(Project)
        if allowed_ids is not None:
            proj_q = proj_q.filter(Project.id.in_(allowed_ids)) if allowed_ids else proj_q.filter(Project.id == "__none__")
        if since is not None:
            proj_q = proj_q.filter(Project.created_at >= since)
        scoped_projects = proj_q.all()
        running_workflows = sum(1 for p in scoped_projects if p.status in ("running", "retraining"))

        for wf_id, grp in by_wf.items():
            statuses = {x.status for x in grp}
            starts = [_to_naive_utc(x.started_at) for x in grp if x.started_at]
            ends = [_to_naive_utc(x.completed_at) for x in grp if x.completed_at]
            if starts and ends:
                wf_durations.append(max(0.0, (max(ends) - min(starts)).total_seconds()))

            proj = pmap.get(grp[0].project_id)
            if "cancelled" in statuses or (proj and proj.status == "cancelled"):
                wf_cancelled += 1
            elif statuses & _FAILURE_STATUSES or (proj and proj.status == "failed"):
                wf_failed += 1
            else:
                wf_success += 1

        wf_durations_sorted = sorted(wf_durations)
        wf_completed_denom = wf_success + wf_failed

        # Agent KPIs & Reliability
        agent_total = len(records)
        agent_success = sum(1 for r in records if r.status in _SUCCESS_STATUSES)
        agent_failed = sum(1 for r in records if r.status in _FAILURE_STATUSES)
        agent_retried = sum(1 for r in records if (r.attempt or 0) > 0 or (r.retry_count or 0) > 0)
        agent_timeouts = sum(1 for r in records if r.failure_category == "timeout")
        agent_escalations = sum(1 for r in records if r.status == "requires_escalation")
        policy_violations = sum(1 for r in records if r.failure_category == "policy_violation")

        agent_durs = sorted([float(r.duration_seconds) for r in records if r.duration_seconds is not None])

        # Tool & Recovery counts from records
        tool_total = 0
        tool_failed = 0
        recovery_attempts = 0
        recovery_verified = 0
        # Track recovery outcome across attempts within same (workflow_id, agent_id)
        by_wf_agent: dict[tuple[str, str], list[AgentExecutionRecord]] = defaultdict(list)
        for r in records:
            by_wf_agent[(r.workflow_id, r.agent_id)].append(r)
            tools = _parse_json(r.tool_records_json, []) or []
            tool_total += len(tools)
            tool_failed += sum(1 for t in tools if isinstance(t, dict) and t.get("status") != "success")

        for grp in by_wf_agent.values():
            grp_sorted = sorted(grp, key=lambda x: (x.attempt or 0))
            had_recovery = any(
                x.recovery_outcome_json and _parse_json(x.recovery_outcome_json, {}).get("repair_attempted")
                for x in grp_sorted
            )
            if had_recovery:
                recovery_attempts += 1
                if grp_sorted[-1].status in _SUCCESS_STATUSES:
                    recovery_verified += 1

        # Agents with recurring failures (>=2 failures)
        fail_by_agent: dict[str, int] = defaultdict(int)
        for r in records:
            if r.status in _FAILURE_STATUSES:
                fail_by_agent[r.agent_id] += 1
        recurring_failure_agents = [
            {"agent_id": aid, "failure_count": cnt}
            for aid, cnt in sorted(fail_by_agent.items(), key=lambda x: -x[1])
            if cnt >= 2
        ]

        # Grounding & Quality KPIs
        claims_q = self.db.query(ClaimModel)
        if allowed_ids is not None:
            claims_q = claims_q.filter(ClaimModel.project_id.in_(allowed_ids)) if allowed_ids else claims_q.filter(ClaimModel.project_id == "__none__")
        if since is not None:
            claims_q = claims_q.filter(ClaimModel.created_at >= since)
        claims = claims_q.all()
        verified_claims = sum(1 for c in claims if c.verification_status == "verified")
        unverified_claims = sum(1 for c in claims if c.verification_status == "unverified")
        contradicted_claims = sum(1 for c in claims if c.verification_status == "contradicted")
        partial_claims = sum(1 for c in claims if c.verification_status == "partially_verified")

        ev_q = self.db.query(EvidenceModel)
        if allowed_ids is not None:
            ev_q = ev_q.filter(EvidenceModel.project_id.in_(allowed_ids)) if allowed_ids else ev_q.filter(EvidenceModel.project_id == "__none__")
        if since is not None:
            ev_q = ev_q.filter(EvidenceModel.created_at >= since)
        ev_records = ev_q.all()
        ev_failures = sum(1 for e in ev_records if e.verification_status != "verified")

        # Evaluation & Quality gates
        eval_q = self.db.query(EvaluationRunModel)
        if since is not None:
            eval_q = eval_q.filter(EvaluationRunModel.created_at >= since)
        eval_runs = eval_q.all()
        total_eval_cases = sum(r.total_cases or 0 for r in eval_runs)
        passed_eval_cases = sum(r.passed_cases or 0 for r in eval_runs)

        gate_q = self.db.query(QualityGateResultModel)
        if since is not None:
            gate_q = gate_q.filter(QualityGateResultModel.created_at >= since)
        gate_results = gate_q.all()
        gate_failures = sum(1 for g in gate_results if not g.overall_passed)

        # Open incidents (regression/alerts)
        inc_q = self.db.query(ObservabilityIncident).filter(ObservabilityIncident.status != "resolved")
        if allowed_ids is not None:
            inc_q = inc_q.filter(or_(ObservabilityIncident.project_id.in_(allowed_ids), ObservabilityIncident.project_id.is_(None))) if allowed_ids else inc_q.filter(ObservabilityIncident.project_id.is_(None))
        open_incidents = inc_q.all()
        regression_alerts = sum(1 for i in open_incidents if i.rule_type in ("evaluation_regression", "quality_gate_failure"))

        # LLM & Resource KPIs
        llm_requests = sum(int(r.llm_calls_count or 0) for r in records)
        total_tokens = sum(int(r.total_tokens or 0) for r in records)
        provider_counts: dict[str, int] = defaultdict(int)
        calculated_cost = 0.0
        has_any_known_cost = False
        unpriced_calls = 0

        for r in records:
            llms = _parse_json(r.llm_records_json, []) or []
            if llms:
                for call in llms:
                    prov = call.get("provider") or "unknown"
                    provider_counts[prov] += 1
                    c_usd = call.get("cost_usd")
                    if c_usd is not None:
                        calculated_cost += float(c_usd)
                        has_any_known_cost = True
                    else:
                        unpriced_calls += 1
            elif (r.llm_calls_count or 0) > 0:
                # Legacy record without per-call llm_records_json
                provider_counts["legacy_untracked"] += int(r.llm_calls_count)
                if r.estimated_cost_usd and r.estimated_cost_usd > 0:
                    calculated_cost += float(r.estimated_cost_usd)
                    has_any_known_cost = True
                else:
                    unpriced_calls += int(r.llm_calls_count)

        cost_value: float | None
        if llm_requests == 0:
            cost_value = 0.0
            cost_status = "no_llm_calls"
        elif has_any_known_cost and unpriced_calls == 0:
            cost_value = round(calculated_cost, 6)
            cost_status = "estimated_complete"
        elif has_any_known_cost:
            cost_value = round(calculated_cost, 6)
            cost_status = "estimated_partial"
        else:
            cost_value = None
            cost_status = "unavailable"

        return {
            "time_range": time_range,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "workflows": {
                "total": wf_total,
                "running": running_workflows,
                "successful": wf_success,
                "failed": wf_failed,
                "cancelled": wf_cancelled,
                "success_rate": round(wf_success / wf_completed_denom, 4) if wf_completed_denom > 0 else None,
                "avg_duration_seconds": round(sum(wf_durations_sorted) / len(wf_durations_sorted), 4) if wf_durations_sorted else None,
                "p95_duration_seconds": _percentile(wf_durations_sorted, 95) if len(wf_durations_sorted) >= 5 else None,
                "p95_supported": len(wf_durations_sorted) >= 5,
            },
            "agents": {
                "total_executions": agent_total,
                "successful_executions": agent_success,
                "failed_executions": agent_failed,
                "retry_rate": round(agent_retried / agent_total, 4) if agent_total > 0 else None,
                "avg_latency_seconds": round(sum(agent_durs) / len(agent_durs), 4) if agent_durs else None,
                "p95_latency_seconds": _percentile(agent_durs, 95) if len(agent_durs) >= 5 else None,
                "recurring_failure_agents": recurring_failure_agents,
            },
            "reliability": {
                "workflow_failure_rate": round(wf_failed / wf_total, 4) if wf_total > 0 else None,
                "agent_failure_rate": round(agent_failed / agent_total, 4) if agent_total > 0 else None,
                "timeout_rate": round(agent_timeouts / agent_total, 4) if agent_total > 0 else None,
                "tool_failure_rate": round(tool_failed / tool_total, 4) if tool_total > 0 else None,
                "recovery_success_rate": round(recovery_verified / recovery_attempts, 4) if recovery_attempts > 0 else None,
                "escalation_rate": round(agent_escalations / agent_total, 4) if agent_total > 0 else None,
                "critical_policy_violations": policy_violations,
            },
            "grounding_and_quality": {
                "total_claims": len(claims),
                "verified_claims": verified_claims,
                "partially_verified_claims": partial_claims,
                "unverified_claims": unverified_claims,
                "contradicted_claims": contradicted_claims,
                "evidence_validation_failures": ev_failures,
                "evaluation_pass_rate": round(passed_eval_cases / total_eval_cases, 4) if total_eval_cases > 0 else None,
                "evaluation_runs_count": len(eval_runs),
                "regression_alerts": regression_alerts,
                "quality_gate_failures": gate_failures,
            },
            "llm_and_resources": {
                "llm_requests": llm_requests,
                "total_tokens": total_tokens if llm_requests > 0 else 0,
                "estimated_cost_usd": cost_value,
                "cost_status": cost_status,
                "unpriced_llm_calls": unpriced_calls,
                "provider_distribution": dict(provider_counts),
                "tool_execution_volume": tool_total,
                "open_incidents": len(open_incidents),
            },
        }

    # ── 2. Workflow Traces Explorer ───────────────────────────────────────────

    def list_traces(
        self,
        user: User,
        *,
        time_range: str = "all",
        project_id: str | None = None,
        status_filter: str | None = None,
        agent_id: str | None = None,
        model: str | None = None,
        provider: str | None = None,
        failure_category: str | None = None,
        eval_outcome: str | None = None,
        search: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> dict[str, Any]:
        allowed_ids, pmap = self._scope_projects(user, project_id)
        since = _time_cutoff(time_range)
        records = self._query_executions(allowed_project_ids=allowed_ids, since=since)

        by_wf: dict[str, list[AgentExecutionRecord]] = defaultdict(list)
        for r in records:
            by_wf[r.workflow_id].append(r)

        # Fetch claim stats & models per workflow/project for filtering & badges
        claims_q = self.db.query(ClaimModel)
        if allowed_ids is not None and allowed_ids:
            claims_q = claims_q.filter(ClaimModel.project_id.in_(allowed_ids))
        claims_by_wf: dict[str, dict[str, int]] = defaultdict(lambda: {"verified": 0, "unverified": 0, "contradicted": 0})
        for c in claims_q.all():
            claims_by_wf[c.workflow_id][c.verification_status] = claims_by_wf[c.workflow_id].get(c.verification_status, 0) + 1

        models_by_proj: dict[str, list[str]] = defaultdict(list)
        for m in self.db.query(MLModel).all():
            models_by_proj[m.project_id].append(m.model_name)

        traces: list[dict[str, Any]] = []
        for wf_id, grp in by_wf.items():
            grp_sorted = sorted(grp, key=lambda x: x.started_at or datetime.min)
            first = grp_sorted[0]
            last = grp_sorted[-1]
            proj = pmap.get(first.project_id)

            starts = [_to_naive_utc(x.started_at) for x in grp_sorted if x.started_at]
            ends = [_to_naive_utc(x.completed_at) for x in grp_sorted if x.completed_at]
            duration_s = round(max(0.0, (max(ends) - min(starts)).total_seconds()), 4) if starts and ends else None

            statuses = {x.status for x in grp_sorted}
            if proj and proj.status in ("running", "retraining"):
                wf_status = "running"
            elif "cancelled" in statuses or (proj and proj.status == "cancelled"):
                wf_status = "cancelled"
            elif statuses & _FAILURE_STATUSES or (proj and proj.status == "failed"):
                wf_status = "failed"
            elif "blocked" in statuses or (proj and proj.status == "blocked"):
                wf_status = "blocked"
            else:
                wf_status = "completed"

            agents_used = list(dict.fromkeys(x.agent_id for x in grp_sorted))
            llm_providers: set[str] = set()
            llm_models: set[str] = set()
            tool_calls = 0
            llm_calls = sum(int(x.llm_calls_count or 0) for x in grp_sorted)
            total_tokens = sum(int(x.total_tokens or 0) for x in grp_sorted)
            retries = sum(1 for x in grp_sorted if (x.attempt or 0) > 0)
            failures = [x.failure_category for x in grp_sorted if x.failure_category]
            healed = any(
                x.recovery_outcome_json and _parse_json(x.recovery_outcome_json, {}).get("repair_attempted")
                for x in grp_sorted
            )

            for x in grp_sorted:
                tools = _parse_json(x.tool_records_json, []) or []
                tool_calls += len(tools)
                llms = _parse_json(x.llm_records_json, []) or []
                for lc in llms:
                    if lc.get("provider"):
                        llm_providers.add(lc["provider"])
                    if lc.get("model"):
                        llm_models.add(lc["model"])

            # Check eval outcome from project models or evaluation agent
            eval_ok: str = "unknown"
            eval_rec = next((x for x in reversed(grp_sorted) if x.agent_id == "evaluator"), None)
            if eval_rec:
                eval_ok = "passed" if eval_rec.status in _SUCCESS_STATUSES else "failed"

            # Apply filters
            if status_filter and status_filter != "all" and wf_status != status_filter:
                continue
            if agent_id and agent_id != "all" and agent_id not in agents_used:
                continue
            if provider and provider != "all" and provider not in llm_providers:
                continue
            if model and model != "all":
                ml_models = models_by_proj.get(first.project_id, [])
                if model not in llm_models and model not in ml_models:
                    continue
            if failure_category and failure_category != "all" and failure_category not in failures:
                continue
            if eval_outcome and eval_outcome != "all" and eval_ok != eval_outcome:
                continue
            if search:
                q_str = search.lower()
                haystack = " ".join([
                    wf_id.lower(),
                    (first.trace_id or "").lower(),
                    (first.project_id or "").lower(),
                    (proj.name.lower() if proj else ""),
                    " ".join(agents_used).lower(),
                ])
                if q_str not in haystack:
                    continue

            c_stats = claims_by_wf.get(wf_id, {"verified": 0, "unverified": 0, "contradicted": 0})
            traces.append({
                "workflow_id": wf_id,
                "trace_id": first.trace_id,
                "project_id": first.project_id,
                "project_name": proj.name if proj else first.project_id,
                "status": wf_status,
                "started_at": min(starts).isoformat() if starts else None,
                "completed_at": max(ends).isoformat() if ends else None,
                "duration_seconds": duration_s,
                "execution_count": len(grp_sorted),
                "agents": agents_used,
                "retry_count": retries,
                "llm_calls_count": llm_calls,
                "tool_calls_count": tool_calls,
                "total_tokens": total_tokens,
                "providers": sorted(llm_providers),
                "models": sorted(llm_models),
                "failure_categories": list(dict.fromkeys(failures)),
                "self_healed": healed,
                "evaluation_outcome": eval_ok,
                "claims_summary": dict(c_stats),
                "has_errors": bool(failures) or wf_status == "failed",
            })

        traces.sort(key=lambda t: t["started_at"] or "", reverse=True)
        total = len(traces)
        paged = traces[offset : offset + limit]
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": paged,
        }

    # ── 3. Detailed Trace & Waterfall ─────────────────────────────────────────

    def get_trace_detail(
        self,
        user: User,
        trace_or_workflow_id: str,
        *,
        include_prompts: bool = False,
    ) -> dict[str, Any]:
        # Only admin / team_lead can view redacted prompt/response previews
        allow_prompts = include_prompts and user.role in (UserRole.admin, UserRole.team_lead)

        records = (
            self.db.query(AgentExecutionRecord)
            .filter(
                or_(
                    AgentExecutionRecord.workflow_id == trace_or_workflow_id,
                    AgentExecutionRecord.trace_id == trace_or_workflow_id,
                )
            )
            .order_by(AgentExecutionRecord.started_at.asc(), AgentExecutionRecord.attempt.asc())
            .all()
        )
        if not records:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Trace '{trace_or_workflow_id}' not found")

        project_id = records[0].project_id
        allowed_ids, pmap = self._scope_projects(user, project_id)
        if allowed_ids is not None and project_id not in allowed_ids:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized trace access")

        workflow_id = records[0].workflow_id
        trace_id = records[0].trace_id
        proj = pmap.get(project_id)

        starts = [_to_naive_utc(r.started_at) for r in records if r.started_at]
        ends = [_to_naive_utc(r.completed_at) for r in records if r.completed_at]
        wf_start = min(starts) if starts else None
        wf_end = max(ends) if ends else None
        wf_duration_ms = round(max(0.0, (wf_end - wf_start).total_seconds() * 1000.0), 2) if wf_start and wf_end else 0.0

        # Related claims, evidence, provenance edges
        evidence_rows = self.db.query(EvidenceModel).filter(EvidenceModel.workflow_id == workflow_id).all()
        claim_rows = self.db.query(ClaimModel).filter(ClaimModel.workflow_id == workflow_id).all()
        edge_rows = self.db.query(ProvenanceEdgeModel).filter(ProvenanceEdgeModel.workflow_id == workflow_id).all()

        claims_by_exec: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in claim_rows:
            claims_by_exec[c.execution_id].append({
                "claim_id": c.claim_id,
                "statement": c.statement,
                "claim_type": c.claim_type,
                "verification_status": c.verification_status,
                "confidence": c.confidence,
                "evidence_refs": _parse_json(c.evidence_refs_json, []),
                "verification_details": _parse_json(c.verification_details_json, {}),
            })

        evidence_by_exec: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for e in evidence_rows:
            evidence_by_exec[e.execution_id].append({
                "evidence_id": e.evidence_id,
                "evidence_type": e.evidence_type,
                "source_type": e.source_type,
                "source_identifier": e.source_identifier,
                "artifact_ref": e.dataset_or_artifact_ref,
                "sha256_hash": e.sha256_hash,
                "verification_status": e.verification_status,
            })

        spans: list[dict[str, Any]] = []
        # Root workflow span
        spans.append({
            "span_id": workflow_id,
            "parent_span_id": None,
            "span_type": "workflow",
            "name": proj.name if proj else workflow_id,
            "agent_id": None,
            "status": proj.status if proj else "completed",
            "start_offset_ms": 0.0,
            "duration_ms": wf_duration_ms,
            "started_at": wf_start.isoformat() if wf_start else None,
            "completed_at": wf_end.isoformat() if wf_end else None,
            "parallel_group": None,
        })

        # Compute genuine timestamp overlaps for sibling agent spans (excluding retry parent-child)
        exec_intervals: list[tuple[str, datetime, datetime]] = []
        for r in records:
            rs = _to_naive_utc(r.started_at)
            re_dt = _to_naive_utc(r.completed_at)
            if rs and re_dt and not r.parent_execution_id:
                exec_intervals.append((r.execution_id, rs, re_dt))

        parallel_ids: set[str] = set()
        for i in range(len(exec_intervals)):
            id_a, s_a, e_a = exec_intervals[i]
            for j in range(i + 1, len(exec_intervals)):
                id_b, s_b, e_b = exec_intervals[j]
                if s_a < e_b and s_b < e_a:
                    parallel_ids.add(id_a)
                    parallel_ids.add(id_b)

        executions_detail: list[dict[str, Any]] = []
        for r in records:
            rs = _to_naive_utc(r.started_at)
            re_dt = _to_naive_utc(r.completed_at)
            start_off_ms = round(max(0.0, (rs - wf_start).total_seconds() * 1000.0), 2) if (rs and wf_start) else 0.0
            dur_ms = round((r.duration_seconds or 0.0) * 1000.0, 2)

            tool_recs = redact_sensitive(_parse_json(r.tool_records_json, []) or [])
            llm_recs = _parse_json(r.llm_records_json, []) or []
            if not allow_prompts:
                for lc in llm_recs:
                    lc.pop("prompt_preview", None)
                    lc.pop("response_preview", None)
            else:
                llm_recs = redact_sensitive(llm_recs)

            val_res = redact_sensitive(_parse_json(r.validation_result_json, None))
            state_mut = redact_sensitive(_parse_json(r.state_mutation_json, {}))
            budget_use = redact_sensitive(_parse_json(r.budget_usage_json, {}))
            rec_outcome = redact_sensitive(_parse_json(r.recovery_outcome_json, None))
            in_arts = redact_sensitive(_parse_json(r.input_artifacts_json, []) or [])
            out_arts = redact_sensitive(_parse_json(r.output_artifacts_json, []) or [])

            spans.append({
                "span_id": r.execution_id,
                "parent_span_id": r.parent_execution_id or workflow_id,
                "span_type": "retry" if (r.attempt or 0) > 0 else "agent",
                "name": f"{r.agent_id}" + (f" (retry #{r.attempt})" if (r.attempt or 0) > 0 else ""),
                "agent_id": r.agent_id,
                "attempt": r.attempt,
                "status": r.status,
                "validation_status": r.validation_status,
                "failure_category": r.failure_category,
                "error_message": redact_sensitive(r.error_message) if r.error_message else None,
                "start_offset_ms": start_off_ms,
                "duration_ms": dur_ms,
                "started_at": rs.isoformat() if rs else None,
                "completed_at": re_dt.isoformat() if re_dt else None,
                "is_parallel": r.execution_id in parallel_ids,
            })

            # Nested LLM call spans (use true recorded timestamps if available, else offset inside agent span)
            cur_off = start_off_ms
            for lc in llm_recs:
                l_dur = float(lc.get("duration_ms") or 0.0)
                l_start = _to_naive_utc(datetime.fromisoformat(lc["started_at"])) if lc.get("started_at") else None
                l_off = round(max(start_off_ms, (l_start - wf_start).total_seconds() * 1000.0), 2) if (l_start and wf_start) else cur_off
                spans.append({
                    "span_id": lc.get("call_id", f"{r.execution_id}_llm"),
                    "parent_span_id": r.execution_id,
                    "span_type": "llm",
                    "name": f"LLM {lc.get('provider') or 'unknown'}/{lc.get('model') or 'unknown'}",
                    "agent_id": r.agent_id,
                    "provider": lc.get("provider"),
                    "model": lc.get("model"),
                    "tokens": lc.get("total_tokens", 0),
                    "status": lc.get("status", "success"),
                    "start_offset_ms": l_off,
                    "duration_ms": l_dur,
                })
                cur_off = min(start_off_ms + dur_ms, l_off + l_dur)

            # Nested Tool execution spans
            for tc in tool_recs:
                t_dur = float(tc.get("duration_ms") or 0.0)
                spans.append({
                    "span_id": tc.get("tool_call_id", f"{r.execution_id}_tool"),
                    "parent_span_id": r.execution_id,
                    "span_type": "tool",
                    "name": f"Tool: {tc.get('tool_name', 'unknown')}",
                    "agent_id": r.agent_id,
                    "tool_name": tc.get("tool_name"),
                    "status": tc.get("status", "success"),
                    "start_offset_ms": cur_off,
                    "duration_ms": t_dur,
                })
                cur_off = min(start_off_ms + dur_ms, cur_off + t_dur)

            # Nested Validation span
            if val_res:
                spans.append({
                    "span_id": f"{r.execution_id}_val",
                    "parent_span_id": r.execution_id,
                    "span_type": "validation",
                    "name": f"Output & Evidence Validation ({val_res.get('status', r.validation_status)})",
                    "agent_id": r.agent_id,
                    "status": val_res.get("status", r.validation_status),
                    "start_offset_ms": max(start_off_ms, start_off_ms + dur_ms - 1.0),
                    "duration_ms": 1.0,
                })

            # Nested Recovery span
            if rec_outcome and rec_outcome.get("repair_attempted"):
                spans.append({
                    "span_id": f"{r.execution_id}_heal",
                    "parent_span_id": r.execution_id,
                    "span_type": "recovery",
                    "name": f"SelfHealer: {rec_outcome.get('fix_id') or rec_outcome.get('action')}",
                    "agent_id": r.agent_id,
                    "status": "healing",
                    "start_offset_ms": start_off_ms + dur_ms,
                    "duration_ms": 1.0,
                })

            executions_detail.append({
                "execution_id": r.execution_id,
                "parent_execution_id": r.parent_execution_id,
                "workflow_id": r.workflow_id,
                "trace_id": r.trace_id,
                "project_id": r.project_id,
                "agent_id": r.agent_id,
                "agent_version": r.agent_version,
                "attempt": r.attempt,
                "status": r.status,
                "validation_status": r.validation_status,
                "failure_category": r.failure_category,
                "started_at": rs.isoformat() if rs else None,
                "completed_at": re_dt.isoformat() if re_dt else None,
                "duration_seconds": r.duration_seconds,
                "retry_count": r.retry_count,
                "error_message": redact_sensitive(r.error_message) if r.error_message else None,
                "budget_usage": budget_use,
                "llm_calls": llm_recs,
                "tool_calls": tool_recs,
                "validation_result": val_res,
                "state_mutations": state_mut,
                "recovery_outcome": rec_outcome,
                "input_artifacts": in_arts,
                "output_artifacts": out_arts,
                "claims": claims_by_exec.get(r.execution_id, []),
                "evidence": evidence_by_exec.get(r.execution_id, []),
            })

        return {
            "workflow_id": workflow_id,
            "trace_id": trace_id,
            "project_id": project_id,
            "project_name": proj.name if proj else project_id,
            "status": proj.status if proj else records[-1].status,
            "started_at": wf_start.isoformat() if wf_start else None,
            "completed_at": wf_end.isoformat() if wf_end else None,
            "duration_ms": wf_duration_ms,
            "prompts_included": allow_prompts,
            "spans": spans,
            "executions": executions_detail,
            "provenance_edges_count": len(edge_rows),
        }

    def get_execution_detail(self, user: User, execution_id: str, *, include_prompts: bool = False) -> dict[str, Any]:
        rec = (
            self.db.query(AgentExecutionRecord)
            .filter(AgentExecutionRecord.execution_id == execution_id)
            .first()
        )
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Execution '{execution_id}' not found")
        trace = self.get_trace_detail(user, rec.workflow_id, include_prompts=include_prompts)
        match = next((e for e in trace["executions"] if e["execution_id"] == execution_id), None)
        if not match:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Execution '{execution_id}' not found")
        return {
            **match,
            "prompts_included": trace["prompts_included"],
            "project_name": trace["project_name"],
        }

    # ── 4. Agent Performance Analytics ────────────────────────────────────────

    def get_agent_performance(
        self,
        user: User,
        *,
        time_range: str = "7d",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        allowed_ids, _ = self._scope_projects(user, project_id)
        since = _time_cutoff(time_range)
        records = self._query_executions(allowed_project_ids=allowed_ids, since=since)

        claims_q = self.db.query(ClaimModel)
        if allowed_ids is not None:
            claims_q = claims_q.filter(ClaimModel.project_id.in_(allowed_ids)) if allowed_ids else claims_q.filter(ClaimModel.project_id == "__none__")
        if since is not None:
            claims_q = claims_q.filter(ClaimModel.created_at >= since)
        claims_by_agent: dict[str, list[ClaimModel]] = defaultdict(list)
        for c in claims_q.all():
            claims_by_agent[c.agent_id].append(c)

        by_agent: dict[str, list[AgentExecutionRecord]] = defaultdict(list)
        for r in records:
            by_agent[r.agent_id].append(r)

        # Include all registered agents + any aliases present in telemetry
        ordered_agents = list(ALL_AGENT_IDS) + [
            aid for aid in by_agent.keys() if aid not in ALL_AGENT_IDS
        ]

        agents_out: list[dict[str, Any]] = []
        for aid in ordered_agents:
            grp = by_agent.get(aid, [])
            vol = len(grp)
            succ = sum(1 for x in grp if x.status in _SUCCESS_STATUSES)
            fail = sum(1 for x in grp if x.status in _FAILURE_STATUSES)
            retried = sum(1 for x in grp if (x.attempt or 0) > 0 or (x.retry_count or 0) > 0)
            escalated = sum(1 for x in grp if x.status == "requires_escalation")
            contract_viol = sum(1 for x in grp if x.failure_category in ("output_validation_failure", "input_validation_failure", "state_validation_failure"))

            durs = sorted([float(x.duration_seconds) for x in grp if x.duration_seconds is not None])
            tool_calls = sum(int(x.tool_calls_count or 0) for x in grp)
            llm_calls = sum(int(x.llm_calls_count or 0) for x in grp)
            tokens = sum(int(x.total_tokens or 0) for x in grp)

            cost_total = 0.0
            cost_known = False
            for x in grp:
                llms = _parse_json(x.llm_records_json, []) or []
                for lc in llms:
                    if lc.get("cost_usd") is not None:
                        cost_total += float(lc["cost_usd"])
                        cost_known = True
                if not llms and x.estimated_cost_usd and x.estimated_cost_usd > 0:
                    cost_total += float(x.estimated_cost_usd)
                    cost_known = True

            fail_cats: dict[str, int] = defaultdict(int)
            for x in grp:
                if x.failure_category:
                    fail_cats[x.failure_category] += 1

            agent_claims = claims_by_agent.get(aid, [])
            c_verified = sum(1 for c in agent_claims if c.verification_status == "verified")

            contract_version = (
                default_contract_registry.get(aid).version
                if default_contract_registry.has(aid)
                else None
            )

            agents_out.append({
                "agent_id": aid,
                "contract_version": contract_version,
                "execution_volume": vol,
                "successful_executions": succ,
                "failed_executions": fail,
                "success_rate": round(succ / vol, 4) if vol > 0 else None,
                "failure_rate": round(fail / vol, 4) if vol > 0 else None,
                "avg_duration_seconds": round(sum(durs) / len(durs), 4) if durs else None,
                "p50_duration_seconds": _percentile(durs, 50) if len(durs) >= 3 else None,
                "p95_duration_seconds": _percentile(durs, 95) if len(durs) >= 5 else None,
                "retry_frequency": round(retried / vol, 4) if vol > 0 else None,
                "escalation_frequency": round(escalated / vol, 4) if vol > 0 else None,
                "tool_usage_count": tool_calls,
                "llm_calls_count": llm_calls,
                "total_tokens": tokens,
                "estimated_cost_usd": round(cost_total, 6) if cost_known else (0.0 if llm_calls == 0 else None),
                "contract_violations": contract_viol,
                "claims_total": len(agent_claims),
                "claims_verified": c_verified,
                "grounding_rate": round(c_verified / len(agent_claims), 4) if agent_claims else None,
                "failure_categories": dict(fail_cats),
                "recent_executions": [
                    {
                        "execution_id": x.execution_id,
                        "workflow_id": x.workflow_id,
                        "status": x.status,
                        "duration_seconds": x.duration_seconds,
                        "started_at": x.started_at.isoformat() if x.started_at else None,
                    }
                    for x in grp[:5]
                ],
            })

        return {
            "time_range": time_range,
            "agents": agents_out,
        }

    # ── 5. Evaluation & Regression Observability ──────────────────────────────

    def get_evaluation_analytics(self, user: User, *, time_range: str = "30d", limit: int = 25, offset: int = 0) -> dict[str, Any]:
        since = _time_cutoff(time_range)
        run_q = self.db.query(EvaluationRunModel)
        if since is not None:
            run_q = run_q.filter(EvaluationRunModel.created_at >= since)
        total_runs = run_q.count()
        runs = run_q.order_by(EvaluationRunModel.created_at.desc()).offset(offset).limit(limit).all()

        baselines = self.db.query(EvaluationBaselineModel).order_by(EvaluationBaselineModel.created_at.desc()).all()
        gates = self.db.query(QualityGateResultModel).order_by(QualityGateResultModel.created_at.desc()).limit(50).all()

        run_items: list[dict[str, Any]] = []
        trend: list[dict[str, Any]] = []

        for r in runs:
            cases = self.db.query(CaseResultModel).filter(CaseResultModel.run_id == r.id).all()
            case_ids = [c.id for c in cases]
            eval_res = (
                self.db.query(EvaluatorResultModel).filter(EvaluatorResultModel.case_result_id.in_(case_ids)).all()
                if case_ids
                else []
            )
            ev_by_cr: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for er in eval_res:
                ev_by_cr[er.case_result_id].append({
                    "evaluator_name": er.evaluator_name,
                    "evaluator_type": er.evaluator_type,
                    "passed": er.passed,
                    "score": er.score,
                    "metrics": er.metrics or {},
                    "failure_message": er.failure_message,
                })

            run_gates = [g for g in gates if g.run_id == r.id]
            run_items.append({
                "id": r.id,
                "run_name": r.run_name,
                "run_type": r.run_type,
                "status": r.status,
                "target_type": r.target_type,
                "dataset_id": r.dataset_id,
                "total_cases": r.total_cases,
                "passed_cases": r.passed_cases,
                "failed_cases": r.failed_cases,
                "error_cases": r.error_cases,
                "overall_score": r.overall_score,
                "aggregated_metrics": r.aggregated_metrics or {},
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "quality_gates": [
                    {
                        "gate_id": g.gate_id,
                        "decision": g.decision,
                        "overall_passed": g.overall_passed,
                        "violations": g.violations or [],
                        "warnings": g.warnings or [],
                    }
                    for g in run_gates
                ],
                "cases": [
                    {
                        "id": c.id,
                        "case_id": c.case_id,
                        "status": c.status,
                        "overall_score": c.overall_score,
                        "duration_ms": c.duration_ms,
                        "workflow_id": c.workflow_id,
                        "failure_reason": c.failure_reason,
                        "evaluators": ev_by_cr.get(c.id, []),
                    }
                    for c in cases
                ],
            })
            trend.append({
                "run_id": r.id,
                "run_name": r.run_name,
                "overall_score": r.overall_score,
                "pass_rate": round(r.passed_cases / r.total_cases, 4) if r.total_cases else 0.0,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })

        return {
            "total": total_runs,
            "runs": run_items,
            "trend": list(reversed(trend)),
            "baselines": [
                {
                    "id": b.id,
                    "name": b.name,
                    "version": b.version,
                    "run_id": b.run_id,
                    "baseline_metrics": b.baseline_metrics or {},
                    "created_at": b.created_at.isoformat() if b.created_at else None,
                }
                for b in baselines
            ],
            "quality_gate_results": [
                {
                    "id": g.id,
                    "gate_id": g.gate_id,
                    "run_id": g.run_id,
                    "baseline_id": g.baseline_id,
                    "decision": g.decision,
                    "overall_passed": g.overall_passed,
                    "violations": g.violations or [],
                    "warnings": g.warnings or [],
                    "created_at": g.created_at.isoformat() if g.created_at else None,
                }
                for g in gates[:20]
            ],
        }

    # ── 6. Grounding & Faithfulness Observability ─────────────────────────────

    def get_grounding_analytics(
        self,
        user: User,
        *,
        time_range: str = "7d",
        project_id: str | None = None,
        agent_id: str | None = None,
        verification_status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        allowed_ids, pmap = self._scope_projects(user, project_id)
        since = _time_cutoff(time_range)

        cq = self.db.query(ClaimModel)
        eq = self.db.query(EvidenceModel)
        pq = self.db.query(ProvenanceEdgeModel)

        if allowed_ids is not None:
            if not allowed_ids:
                cq = cq.filter(ClaimModel.project_id == "__none__")
                eq = eq.filter(EvidenceModel.project_id == "__none__")
                pq = pq.filter(ProvenanceEdgeModel.project_id == "__none__")
            else:
                cq = cq.filter(ClaimModel.project_id.in_(allowed_ids))
                eq = eq.filter(EvidenceModel.project_id.in_(allowed_ids))
                pq = pq.filter(ProvenanceEdgeModel.project_id.in_(allowed_ids))

        if since is not None:
            cq = cq.filter(ClaimModel.created_at >= since)
            eq = eq.filter(EvidenceModel.created_at >= since)
            pq = pq.filter(ProvenanceEdgeModel.created_at >= since)

        all_claims = cq.order_by(ClaimModel.created_at.desc()).all()
        all_ev = eq.all()
        ev_map = {e.evidence_id: e for e in all_ev}
        edges_count = pq.count()

        verified = sum(1 for c in all_claims if c.verification_status == "verified")
        partial = sum(1 for c in all_claims if c.verification_status == "partially_verified")
        unverified = sum(1 for c in all_claims if c.verification_status == "unverified")
        contradicted = sum(1 for c in all_claims if c.verification_status == "contradicted")
        invalid_ev = sum(1 for e in all_ev if e.verification_status != "verified")

        claims_with_refs = 0
        by_agent_map: dict[str, dict[str, int]] = defaultdict(lambda: {
            "total": 0, "verified": 0, "partially_verified": 0, "unverified": 0, "contradicted": 0, "with_evidence_refs": 0
        })
        for c in all_claims:
            refs = _parse_json(c.evidence_refs_json, []) or []
            if refs:
                claims_with_refs += 1
                by_agent_map[c.agent_id]["with_evidence_refs"] += 1
            by_agent_map[c.agent_id]["total"] += 1
            st = c.verification_status
            if st in by_agent_map[c.agent_id]:
                by_agent_map[c.agent_id][st] += 1

        # Filter claims table
        filtered_claims = all_claims
        if agent_id and agent_id != "all":
            filtered_claims = [c for c in filtered_claims if c.agent_id == agent_id]
        if verification_status and verification_status != "all":
            filtered_claims = [c for c in filtered_claims if c.verification_status == verification_status]

        total_filtered = len(filtered_claims)
        paged_claims = filtered_claims[offset : offset + limit]

        claims_list = []
        for c in paged_claims:
            refs = _parse_json(c.evidence_refs_json, []) or []
            details = redact_sensitive(_parse_json(c.verification_details_json, {}))
            resolved_evs = []
            for eid in refs:
                ev = ev_map.get(eid)
                if ev:
                    resolved_evs.append({
                        "evidence_id": ev.evidence_id,
                        "evidence_type": ev.evidence_type,
                        "source_identifier": ev.source_identifier,
                        "artifact_ref": ev.dataset_or_artifact_ref,
                        "sha256_hash": ev.sha256_hash,
                        "verification_status": ev.verification_status,
                    })
            claims_list.append({
                "claim_id": c.claim_id,
                "statement": c.statement,
                "claim_type": c.claim_type,
                "verification_status": c.verification_status,
                "confidence": c.confidence,
                "agent_id": c.agent_id,
                "workflow_id": c.workflow_id,
                "execution_id": c.execution_id,
                "project_id": c.project_id,
                "project_name": pmap[c.project_id].name if c.project_id in pmap else c.project_id,
                "evidence_refs": refs,
                "resolved_evidence": resolved_evs,
                "verification_details": details,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            })

        total_c = len(all_claims)
        return {
            "summary": {
                "total_claims": total_c,
                "verified_claims": verified,
                "partially_verified_claims": partial,
                "unverified_claims": unverified,
                "contradicted_claims": contradicted,
                "total_evidence_records": len(all_ev),
                "invalid_evidence_count": invalid_ev,
                "provenance_edges_count": edges_count,
                # Explicitly separate coverage (has citation refs) vs faithfulness (verified without contradiction)
                "evidence_coverage_rate": round(claims_with_refs / total_c, 4) if total_c > 0 else None,
                "claim_verification_rate": round(verified / total_c, 4) if total_c > 0 else None,
            },
            "agent_breakdown": [
                {
                    "agent_id": aid,
                    **stats,
                    "coverage_rate": round(stats["with_evidence_refs"] / stats["total"], 4) if stats["total"] > 0 else None,
                    "verification_rate": round(stats["verified"] / stats["total"], 4) if stats["total"] > 0 else None,
                }
                for aid, stats in sorted(by_agent_map.items())
            ],
            "claims": {
                "total": total_filtered,
                "items": claims_list,
            },
        }

    # ── 7. Self-Healing & Recovery Observability ──────────────────────────────

    def get_self_healing_analytics(
        self,
        user: User,
        *,
        time_range: str = "7d",
        project_id: str | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> dict[str, Any]:
        allowed_ids, pmap = self._scope_projects(user, project_id)
        since = _time_cutoff(time_range)
        records = self._query_executions(allowed_project_ids=allowed_ids, since=since)

        # Group attempts by (workflow_id, agent_id)
        by_wf_agent: dict[tuple[str, str], list[AgentExecutionRecord]] = defaultdict(list)
        for r in records:
            by_wf_agent[(r.workflow_id, r.agent_id)].append(r)

        events: list[dict[str, Any]] = []
        failure_events = 0
        recovery_attempts = 0
        repair_accepted_count = 0
        repair_rejected_count = 0
        recovery_verified_count = 0
        recovery_failed_count = 0
        escalations_count = 0
        recovery_latencies: list[float] = []
        failure_classification_counts: dict[str, int] = defaultdict(int)

        for (wf_id, aid), grp in by_wf_agent.items():
            grp_sorted = sorted(grp, key=lambda x: ((x.attempt or 0), x.started_at or datetime.min))
            has_failure = any(x.status in _FAILURE_STATUSES or x.recovery_outcome_json for x in grp_sorted)
            if not has_failure:
                continue

            for idx, r in enumerate(grp_sorted):
                if r.status not in _FAILURE_STATUSES and not r.recovery_outcome_json:
                    continue
                failure_events += 1
                f_cat = r.failure_category or "unknown"
                failure_classification_counts[f_cat] += 1

                rec_meta = _parse_json(r.recovery_outcome_json, {}) or {}
                repair_attempted = bool(rec_meta.get("repair_attempted"))
                repair_accepted = bool(rec_meta.get("repair_accepted"))
                repair_rejected = bool(rec_meta.get("repair_rejected"))
                escalated = r.status == "requires_escalation" or bool(rec_meta.get("escalated"))

                if repair_attempted:
                    recovery_attempts += 1
                if repair_accepted:
                    repair_accepted_count += 1
                if repair_rejected:
                    repair_rejected_count += 1
                if escalated:
                    escalations_count += 1

                # Verify against subsequent attempt outcome and validation
                next_attempt = grp_sorted[idx + 1] if idx + 1 < len(grp_sorted) else None
                recovery_verified = False
                if next_attempt and next_attempt.status in _SUCCESS_STATUSES:
                    # Verified only if validation also succeeded or valid_with_warnings
                    if next_attempt.validation_status in ("valid", "valid_with_warnings", None):
                        recovery_verified = True

                if repair_attempted:
                    if recovery_verified:
                        recovery_verified_count += 1
                        if r.started_at and next_attempt and next_attempt.completed_at:
                            lat = (_to_naive_utc(next_attempt.completed_at) - _to_naive_utc(r.started_at)).total_seconds()
                            recovery_latencies.append(max(0.0, lat))
                    else:
                        recovery_failed_count += 1

                if escalated:
                    lifecycle_stage = "escalated"
                elif recovery_verified:
                    lifecycle_stage = "recovery_verified"
                elif repair_rejected:
                    lifecycle_stage = "repair_rejected"
                elif repair_attempted and not next_attempt:
                    lifecycle_stage = "repair_attempted"
                elif repair_attempted:
                    lifecycle_stage = "recovery_unsuccessful"
                else:
                    lifecycle_stage = "failure_detected"

                proj = pmap.get(r.project_id)
                events.append({
                    "execution_id": r.execution_id,
                    "workflow_id": wf_id,
                    "trace_id": r.trace_id,
                    "project_id": r.project_id,
                    "project_name": proj.name if proj else r.project_id,
                    "agent_id": aid,
                    "attempt": r.attempt,
                    "failure_category": f_cat,
                    "original_failure": redact_sensitive(r.error_message) if r.error_message else None,
                    "applied_repair": rec_meta.get("fix_id"),
                    "repair_source": rec_meta.get("source"),
                    "lifecycle_stage": lifecycle_stage,
                    "repair_attempted": repair_attempted,
                    "repair_accepted": repair_accepted,
                    "repair_rejected": repair_rejected,
                    "recovery_verified": recovery_verified,
                    "escalated": escalated,
                    "validation_after_repair": next_attempt.validation_status if next_attempt else None,
                    "workflow_outcome": proj.status if proj else grp_sorted[-1].status,
                    "timestamp": r.started_at.isoformat() if r.started_at else None,
                })

        events.sort(key=lambda x: x["timestamp"] or "", reverse=True)
        total = len(events)
        return {
            "summary": {
                "failure_events": failure_events,
                "recovery_attempts": recovery_attempts,
                "repair_accepted": repair_accepted_count,
                "repair_rejected": repair_rejected_count,
                "recovery_verified": recovery_verified_count,
                "recovery_failed": recovery_failed_count,
                "escalations": escalations_count,
                "avg_recovery_latency_seconds": round(sum(recovery_latencies) / len(recovery_latencies), 4) if recovery_latencies else None,
                "failure_classifications": dict(failure_classification_counts),
            },
            "events": {
                "total": total,
                "items": events[offset : offset + limit],
            },
        }

    # ── 8. Cost & Resource Analytics ──────────────────────────────────────────

    def get_cost_analytics(
        self,
        user: User,
        *,
        time_range: str = "7d",
        project_id: str | None = None,
        agent_id: str | None = None,
        provider: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        allowed_ids, pmap = self._scope_projects(user, project_id)
        since = _time_cutoff(time_range)
        records = self._query_executions(allowed_project_ids=allowed_ids, since=since, agent_id=agent_id)

        total_requests = 0
        total_prompt_tokens = 0
        total_completion_tokens = 0
        total_tokens = 0
        known_cost_usd = 0.0
        priced_calls = 0
        unpriced_calls = 0
        total_tool_calls = 0
        total_retries = 0
        total_duration_s = 0.0

        by_provider: dict[str, dict[str, Any]] = {}
        by_model: dict[str, dict[str, Any]] = {}
        by_agent: dict[str, dict[str, Any]] = {}
        by_workflow: dict[str, dict[str, Any]] = {}
        daily_trend: dict[str, dict[str, Any]] = {}

        def _acc(bucket: dict[str, dict[str, Any]], key: str, reqs: int, pt: int, ct: int, tt: int, cost: float | None):
            if key not in bucket:
                bucket[key] = {"key": key, "requests": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "cost_usd": 0.0, "has_known_cost": False, "unpriced_calls": 0}
            b = bucket[key]
            b["requests"] += reqs
            b["prompt_tokens"] += pt
            b["completion_tokens"] += ct
            b["total_tokens"] += tt
            if cost is not None:
                b["cost_usd"] = round(b["cost_usd"] + cost, 6)
                b["has_known_cost"] = True
            else:
                b["unpriced_calls"] += reqs

        for r in records:
            total_tool_calls += int(r.tool_calls_count or 0)
            total_retries += int(r.retry_count or 0)
            total_duration_s += float(r.duration_seconds or 0.0)
            day = r.started_at.strftime("%Y-%m-%d") if r.started_at else "unknown"

            llms = _parse_json(r.llm_records_json, []) or []
            if llms:
                for lc in llms:
                    prov = lc.get("provider") or "unknown"
                    mod = lc.get("model") or "unknown"
                    if provider and provider != "all" and prov != provider:
                        continue
                    if model and model != "all" and mod != model:
                        continue
                    pt = int(lc.get("prompt_tokens") or 0)
                    ct = int(lc.get("completion_tokens") or 0)
                    tt = int(lc.get("total_tokens") or (pt + ct))
                    c_usd = lc.get("cost_usd")
                    if c_usd is None and prov != "unknown":
                        c_usd, _ = calculate_llm_cost(prov, mod, pt, ct)

                    total_requests += 1
                    total_prompt_tokens += pt
                    total_completion_tokens += ct
                    total_tokens += tt
                    if c_usd is not None:
                        known_cost_usd += float(c_usd)
                        priced_calls += 1
                    else:
                        unpriced_calls += 1

                    _acc(by_provider, prov, 1, pt, ct, tt, c_usd)
                    _acc(by_model, mod, 1, pt, ct, tt, c_usd)
                    _acc(by_agent, r.agent_id, 1, pt, ct, tt, c_usd)
                    _acc(by_workflow, r.workflow_id, 1, pt, ct, tt, c_usd)
                    _acc(daily_trend, day, 1, pt, ct, tt, c_usd)
            elif (r.llm_calls_count or 0) > 0:
                if (not provider or provider == "all") and (not model or model == "all"):
                    reqs = int(r.llm_calls_count or 0)
                    pt = int(r.prompt_tokens or 0)
                    ct = int(r.completion_tokens or 0)
                    tt = int(r.total_tokens or (pt + ct))
                    c_usd = float(r.estimated_cost_usd) if (r.estimated_cost_usd and r.estimated_cost_usd > 0) else None
                    total_requests += reqs
                    total_prompt_tokens += pt
                    total_completion_tokens += ct
                    total_tokens += tt
                    if c_usd is not None:
                        known_cost_usd += c_usd
                        priced_calls += reqs
                    else:
                        unpriced_calls += reqs
                    _acc(by_provider, "untracked", reqs, pt, ct, tt, c_usd)
                    _acc(by_agent, r.agent_id, reqs, pt, ct, tt, c_usd)
                    _acc(by_workflow, r.workflow_id, reqs, pt, ct, tt, c_usd)
                    _acc(daily_trend, day, reqs, pt, ct, tt, c_usd)

        def _finalize(bucket: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
            out = []
            for item in bucket.values():
                out.append({
                    **item,
                    "cost_usd": item["cost_usd"] if item["has_known_cost"] else None,
                    "cost_basis": "estimated" if item["has_known_cost"] else "unavailable",
                })
            return sorted(out, key=lambda x: x["total_tokens"], reverse=True)

        return {
            "time_range": time_range,
            "pricing_catalog": list_pricing_catalog(),
            "llm_usage": {
                "requests": total_requests,
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
                "total_tokens": total_tokens,
                "estimated_cost_usd": round(known_cost_usd, 6) if priced_calls > 0 else (0.0 if total_requests == 0 else None),
                "priced_calls": priced_calls,
                "unpriced_calls": unpriced_calls,
                "cost_basis": "estimated_from_pricing_catalog" if priced_calls > 0 else ("none" if total_requests == 0 else "unavailable"),
            },
            "operational_usage": {
                "executions": len(records),
                "tool_executions": total_tool_calls,
                "total_duration_seconds": round(total_duration_s, 3),
                "retries": total_retries,
            },
            "by_provider": _finalize(by_provider),
            "by_model": _finalize(by_model),
            "by_agent": _finalize(by_agent),
            "by_workflow": _finalize(by_workflow)[:25],
            "daily_trend": sorted(_finalize(daily_trend), key=lambda x: x["key"]),
        }
