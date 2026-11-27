"""
Deterministic Claim and Evidence Extractor for all 11 Agents.

Inspects agent execution outputs, artifacts, and tool records to:
1. Register authoritative evidence records in EvidenceRegistry.
2. Formulate typed claims (observed facts, computed facts, execution claims, ml metrics, recommendations).
3. Connect claims to supporting evidence references.
4. Record lineage edges in ProvenanceTracker.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, TYPE_CHECKING

from app.evidence.provenance import ProvenanceTracker
from app.evidence.registry import EvidenceRegistry
from app.evidence.schemas import (
    ClaimRecord,
    EvidenceRecord,
    IntegrityMetadata,
    ProvenanceEdge,
    ProvenancePointer,
)
from app.evidence.types import (
    ClaimCategory,
    EvidenceType,
    SourceType,
    VerificationOutcome,
)

if TYPE_CHECKING:
    from app.harness.tool_gateway import ToolExecutionRecord
from app.orchestrator.state import MLState

logger = logging.getLogger("ml_orchestrator.evidence.extractor")


class ClaimExtractor:
    """
    Extracts and registers evidence, claims, and provenance across all 11 agents.
    """

    @classmethod
    def process_agent_execution(
        cls,
        *,
        agent_id: str,
        state_before: MLState,
        state_after: MLState,
        payload: dict[str, Any],
        tool_records: list[ToolExecutionRecord],
        registry: EvidenceRegistry,
        tracker: ProvenanceTracker,
        pointer: ProvenancePointer,
    ) -> tuple[list[EvidenceRecord], list[ClaimRecord], list[ProvenanceEdge]]:
        evidence_list: list[EvidenceRecord] = []
        claims_list: list[ClaimRecord] = []
        edges_list: list[ProvenanceEdge] = []

        canonical = agent_id.replace("_pre", "").replace("_post", "")

        # 1. Register raw input dataset evidence if not already registered
        raw_ev = None
        if state_after.dataset_path and Path(state_after.dataset_path).exists():
            raw_ev = registry.register_artifact_evidence(
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                agent_id="system",
                execution_id=pointer.execution_id,
                evidence_type=EvidenceType.DATASET_PROFILE,
                source_type=SourceType.DATASET_FILE,
                source_identifier=state_after.dataset_path,
                file_path=state_after.dataset_path,
                trace_id=pointer.trace_id,
                metadata={"dataset_id": state_after.dataset_id},
            )
            evidence_list.append(raw_ev)

        # 2. Register tool execution evidence records
        tool_ev_map: dict[str, EvidenceRecord] = {}
        for tr in tool_records:
            tev = EvidenceRecord(
                evidence_type=EvidenceType.TOOL_EXECUTION,
                source_type=SourceType.TOOL_EXECUTION,
                source_identifier=tr.tool_name,
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                agent_id=pointer.agent_id,
                execution_id=pointer.execution_id,
                trace_id=pointer.trace_id,
                provenance_reference=pointer,
                verification_status=VerificationOutcome.VERIFIED if tr.status == "success" else VerificationOutcome.CONTRADICTED,
                metadata={"tool_call_id": tr.tool_call_id, "duration_ms": tr.duration_ms},
                payload_summary={"status": tr.status, "tool_name": tr.tool_name, "error": tr.error},
            )
            registry.register_evidence(tev)
            evidence_list.append(tev)
            tool_ev_map[tr.tool_name] = tev

        # 3. Dispatch agent-specific extraction
        extractor_fn = getattr(cls, f"_extract_{canonical}", None)
        if extractor_fn:
            agent_ev, agent_claims, agent_edges = extractor_fn(
                state_before=state_before,
                state_after=state_after,
                payload=payload,
                tool_records=tool_records,
                tool_ev_map=tool_ev_map,
                raw_ev=raw_ev,
                registry=registry,
                tracker=tracker,
                pointer=pointer,
            )
            evidence_list.extend(agent_ev)
            claims_list.extend(agent_claims)
            edges_list.extend(agent_edges)

        # 4. If agent provided explicit claims in output payload, ingest them
        explicit_claims = payload.get("claims")
        if isinstance(explicit_claims, list):
            for item in explicit_claims:
                if isinstance(item, dict) and "statement" in item:
                    try:
                        c_type = ClaimCategory(item.get("claim_type", "unverified_claim"))
                    except ValueError:
                        c_type = ClaimCategory.UNVERIFIED_CLAIM

                    c_rec = ClaimRecord(
                        statement=item["statement"],
                        claim_type=c_type,
                        value=item.get("value"),
                        evidence_refs=item.get("evidence_refs", []),
                        provenance=pointer,
                        confidence=float(item.get("confidence", 1.0)),
                        metadata=item.get("metadata", {}),
                    )
                    registry.register_claim(c_rec)
                    claims_list.append(c_rec)

        return evidence_list, claims_list, edges_list

    # ── 1. PlannerAgent ───────────────────────────────────────────────────────
    @classmethod
    def _extract_planner(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        # RAG evidence if research suggestions present
        rag_refs = []
        for sug in state_after.research_suggestions:
            rev = EvidenceRecord(
                evidence_type=EvidenceType.RAG_REFERENCE,
                source_type=SourceType.QDRANT,
                source_identifier="qdrant_ml_orchestrator_runs",
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                agent_id=pointer.agent_id,
                execution_id=pointer.execution_id,
                trace_id=pointer.trace_id,
                provenance_reference=pointer,
                verification_status=VerificationOutcome.VERIFIED,
                metadata={"similarity_score": sug.get("similarity_score")},
                payload_summary=sug,
            )
            registry.register_evidence(rev)
            evs.append(rev)
            rag_refs.append(rev.evidence_id)

        # Claim 1: Problem type recommendation
        c1 = ClaimRecord(
            statement=f"Detected problem type is {state_after.problem_type}",
            claim_type=ClaimCategory.RECOMMENDATION,
            value=state_after.problem_type,
            evidence_refs=rag_refs if rag_refs else ([raw_ev.evidence_id] if raw_ev else []),
            provenance=pointer,
            metadata={"problem_type": state_after.problem_type},
        )
        registry.register_claim(c1)
        claims.append(c1)

        # Claim 2: Execution plan recommendation
        c2 = ClaimRecord(
            statement=f"Planned execution stages: {', '.join(state_after.execution_plan)}",
            claim_type=ClaimCategory.RECOMMENDATION,
            value=state_after.execution_plan,
            evidence_refs=rag_refs if rag_refs else ([raw_ev.evidence_id] if raw_ev else []),
            provenance=pointer,
        )
        registry.register_claim(c2)
        claims.append(c2)

        return evs, claims, edges

    # ── 2. AnalystAgent ───────────────────────────────────────────────────────
    @classmethod
    def _extract_analyst(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        # Determine actual dataset ground truth from disk if available
        actual_rows = payload.get("rows")
        actual_cols = payload.get("columns")
        if state_after.dataset_path and Path(state_after.dataset_path).exists():
            try:
                p_path = Path(state_after.dataset_path)
                if p_path.suffix.lower() == ".csv":
                    with open(p_path, "r", encoding="utf-8", errors="ignore") as f:
                        lines = [line for line in f if line.strip()]
                    if lines:
                        actual_rows = max(0, len(lines) - 1)
                        actual_cols = len(lines[0].split(","))
            except Exception:
                pass

        # Profiling evidence record
        prof_ev = EvidenceRecord(
            evidence_type=EvidenceType.DATASET_PROFILE,
            source_type=SourceType.TOOL_EXECUTION,
            source_identifier="profiler",
            workflow_id=pointer.workflow_id,
            project_id=pointer.project_id,
            agent_id=pointer.agent_id,
            execution_id=pointer.execution_id,
            trace_id=pointer.trace_id,
            dataset_or_artifact_ref=state_after.dataset_path,
            provenance_reference=pointer,
            metadata={"engine": payload.get("engine_used", "pandas")},
            payload_summary={
                "rows": actual_rows,
                "columns": actual_cols,
                "overall_missing_percentage": payload.get("overall_missing_percentage"),
                "target_column": state_after.target_column,
                "numerical_columns": payload.get("numerical_columns", []),
                "categorical_columns": payload.get("categorical_columns", []),
            },
        )
        registry.register_evidence(prof_ev)
        evs.append(prof_ev)

        # Lineage: raw_dataset -> prof_ev
        if raw_ev:
            e = tracker.record_edge(
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                source_node_type="dataset",
                source_node_id=raw_ev.evidence_id,
                target_node_type="dataset_profile",
                target_node_id=prof_ev.evidence_id,
                relationship_type="profiled_by",
            )
            edges.append(e)

        # Claim 1: Observed shape (rows, columns)
        c1 = ClaimRecord(
            statement=f"Dataset contains {payload.get('rows')} rows and {payload.get('columns')} columns",
            claim_type=ClaimCategory.OBSERVED_FACT,
            value={"rows": payload.get("rows"), "columns": payload.get("columns")},
            evidence_refs=[prof_ev.evidence_id],
            provenance=pointer,
            metadata={"fact_key": "rows"},
        )
        registry.register_claim(c1)
        claims.append(c1)

        # Claim 2: Target column inference
        if state_after.target_column:
            c2 = ClaimRecord(
                statement=f"Target column identified as {state_after.target_column}",
                claim_type=ClaimCategory.INFERENCE,
                value=state_after.target_column,
                evidence_refs=[prof_ev.evidence_id],
                provenance=pointer,
            )
            registry.register_claim(c2)
            claims.append(c2)

        return evs, claims, edges

    # ── 3. CleaningAgent ──────────────────────────────────────────────────────
    @classmethod
    def _extract_cleaner(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        cleaned_path = state_after.cleaned_dataset_path or payload.get("cleaned_dataset_path")
        clean_ev = None
        if cleaned_path and Path(cleaned_path).exists():
            clean_ev = registry.register_artifact_evidence(
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                agent_id=pointer.agent_id,
                execution_id=pointer.execution_id,
                evidence_type=EvidenceType.TRANSFORMATION_RECORD,
                source_type=SourceType.DATASET_FILE,
                source_identifier=cleaned_path,
                file_path=cleaned_path,
                trace_id=pointer.trace_id,
                metadata={"steps_applied": payload.get("steps_applied")},
                payload_summary={"final_shape": payload.get("final_shape")},
            )
            evs.append(clean_ev)

            # Lineage: raw_dataset -> cleaned_dataset
            if raw_ev:
                e = tracker.record_edge(
                    workflow_id=pointer.workflow_id,
                    project_id=pointer.project_id,
                    source_node_type="dataset",
                    source_node_id=raw_ev.evidence_id,
                    target_node_type="cleaned_dataset",
                    target_node_id=clean_ev.evidence_id,
                    relationship_type="transformed_into",
                )
                edges.append(e)

        # Claim: Cleaned final shape
        if clean_ev:
            c1 = ClaimRecord(
                statement=f"Cleaned dataset shape is {payload.get('final_shape')}",
                claim_type=ClaimCategory.COMPUTED_FACT,
                value=payload.get("final_shape"),
                evidence_refs=[clean_ev.evidence_id],
                provenance=pointer,
                metadata={"computed_key": "final_shape"},
            )
            registry.register_claim(c1)
            claims.append(c1)

        return evs, claims, edges

    # ── 4. FeatureAgent ───────────────────────────────────────────────────────
    @classmethod
    def _extract_feature_engineer(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        feat_path = state_after.feature_set_path or payload.get("feature_set_path")
        feat_ev = None
        if feat_path and Path(feat_path).exists():
            feat_ev = registry.register_artifact_evidence(
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                agent_id=pointer.agent_id,
                execution_id=pointer.execution_id,
                evidence_type=EvidenceType.FEATURE_SET,
                source_type=SourceType.DATASET_FILE,
                source_identifier=feat_path,
                file_path=feat_path,
                trace_id=pointer.trace_id,
                metadata={"total_features": payload.get("total_features")},
                payload_summary={"selected_features": state_after.selected_features, "total_features": payload.get("total_features")},
            )
            evs.append(feat_ev)

            # Lineage: cleaned_dataset -> feature_set
            prev_clean = registry.list_evidence_by_type(pointer.workflow_id, EvidenceType.TRANSFORMATION_RECORD)
            clean_node_id = prev_clean[0].evidence_id if prev_clean else (raw_ev.evidence_id if raw_ev else "cleaned_dataset")
            e = tracker.record_edge(
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                source_node_type="cleaned_dataset",
                source_node_id=clean_node_id,
                target_node_type="feature_set",
                target_node_id=feat_ev.evidence_id,
                relationship_type="features_engineered_from",
            )
            edges.append(e)

        if feat_ev:
            c1 = ClaimRecord(
                statement=f"Engineered {payload.get('total_features')} features, selected {len(state_after.selected_features)}",
                claim_type=ClaimCategory.COMPUTED_FACT,
                value=payload.get("total_features"),
                evidence_refs=[feat_ev.evidence_id],
                provenance=pointer,
                metadata={"computed_key": "total_features"},
            )
            registry.register_claim(c1)
            claims.append(c1)

        return evs, claims, edges

    # ── 5. ModelSelectorAgent ─────────────────────────────────────────────────
    @classmethod
    def _extract_model_selector(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []
        c1 = ClaimRecord(
            statement=f"Selected {len(state_after.candidate_models)} candidate model architectures for {state_after.problem_type}",
            claim_type=ClaimCategory.RECOMMENDATION,
            value=state_after.candidate_models,
            evidence_refs=[raw_ev.evidence_id] if raw_ev else [],
            provenance=pointer,
        )
        registry.register_claim(c1)
        claims.append(c1)
        return evs, claims, edges

    # ── 6. TrainingAgent ──────────────────────────────────────────────────────
    @classmethod
    def _extract_trainer(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        model_path = state_after.best_model_path or payload.get("model_path")
        model_ev = None
        if model_path and Path(model_path).exists():
            model_ev = registry.register_artifact_evidence(
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                agent_id=pointer.agent_id,
                execution_id=pointer.execution_id,
                evidence_type=EvidenceType.MODEL_ARTIFACT,
                source_type=SourceType.FILE_SYSTEM,
                source_identifier=model_path,
                file_path=model_path,
                trace_id=pointer.trace_id,
                metadata={"best_model_name": state_after.best_model_name, "mlflow_experiment_id": state_after.mlflow_experiment_id},
                payload_summary={"winner": payload.get("winner"), "winner_score": payload.get("winner_score"), "metrics": {payload.get("metric", "score"): payload.get("winner_score")}},
            )
            evs.append(model_ev)

            # Lineage: feature_set -> trained_model
            prev_feat = registry.list_evidence_by_type(pointer.workflow_id, EvidenceType.FEATURE_SET)
            feat_node_id = prev_feat[0].evidence_id if prev_feat else "feature_set"
            e = tracker.record_edge(
                workflow_id=pointer.workflow_id,
                project_id=pointer.project_id,
                source_node_type="feature_set",
                source_node_id=feat_node_id,
                target_node_type="trained_model",
                target_node_id=model_ev.evidence_id,
                relationship_type="trained_on",
            )
            edges.append(e)

        if model_ev:
            c1 = ClaimRecord(
                statement=f"Winner model is {payload.get('winner')} with score {payload.get('winner_score')}",
                claim_type=ClaimCategory.ML_METRIC_CLAIM,
                value=payload.get("winner_score"),
                evidence_refs=[model_ev.evidence_id],
                provenance=pointer,
                metadata={"metric_name": payload.get("metric", "score")},
            )
            registry.register_claim(c1)
            claims.append(c1)

        return evs, claims, edges

    # ── 7. EvaluationAgent ────────────────────────────────────────────────────
    @classmethod
    def _extract_evaluator(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        eval_ev = EvidenceRecord(
            evidence_type=EvidenceType.EVALUATION_METRIC,
            source_type=SourceType.METRIC_COMPUTATION,
            source_identifier="evaluation_metrics",
            workflow_id=pointer.workflow_id,
            project_id=pointer.project_id,
            agent_id=pointer.agent_id,
            execution_id=pointer.execution_id,
            trace_id=pointer.trace_id,
            dataset_or_artifact_ref=state_after.best_model_path,
            provenance_reference=pointer,
            metadata={"primary_metric_name": payload.get("primary_metric_name")},
            payload_summary={"primary_metric_value": payload.get("primary_metric_value"), "metrics": payload.get("metrics", {})},
        )
        registry.register_evidence(eval_ev)
        evs.append(eval_ev)

        # Lineage: trained_model -> evaluation_metric
        prev_models = registry.list_evidence_by_type(pointer.workflow_id, EvidenceType.MODEL_ARTIFACT)
        model_node_id = prev_models[0].evidence_id if prev_models else "trained_model"
        e = tracker.record_edge(
            workflow_id=pointer.workflow_id,
            project_id=pointer.project_id,
            source_node_type="model_artifact",
            source_node_id=model_node_id,
            target_node_type="evaluation_report",
            target_node_id=eval_ev.evidence_id,
            relationship_type="evaluated_on",
        )
        edges.append(e)

        # Claim: Primary metric score
        c1 = ClaimRecord(
            statement=f"Evaluation primary metric {payload.get('primary_metric_name')} = {payload.get('primary_metric_value')}",
            claim_type=ClaimCategory.ML_METRIC_CLAIM,
            value=payload.get("primary_metric_value"),
            evidence_refs=[eval_ev.evidence_id],
            provenance=pointer,
            metadata={"metric_name": payload.get("primary_metric_name")},
        )
        registry.register_claim(c1)
        claims.append(c1)

        return evs, claims, edges

    # ── 8. ReviewerAgent ──────────────────────────────────────────────────────
    @classmethod
    def _extract_reviewer(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        prev_evals = registry.list_evidence_by_type(pointer.workflow_id, EvidenceType.EVALUATION_METRIC)
        eval_ref = [prev_evals[0].evidence_id] if prev_evals else []

        decision = payload.get("decision")
        gates = payload.get("gates_checked") or []

        c1 = ClaimRecord(
            statement=f"Pre-deploy review decision: {decision}. Checked gates: {gates}",
            claim_type=ClaimCategory.RECOMMENDATION,
            value=decision,
            evidence_refs=eval_ref,
            provenance=pointer,
        )
        registry.register_claim(c1)
        claims.append(c1)

        return evs, claims, edges

    # ── 9. DeploymentAgent ────────────────────────────────────────────────────
    @classmethod
    def _extract_deployer(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        docker_ev = tool_ev_map.get("docker_run")
        dep_ev = EvidenceRecord(
            evidence_type=EvidenceType.DEPLOYMENT_RECORD,
            source_type=SourceType.DOCKER if docker_ev else SourceType.FILE_SYSTEM,
            source_identifier="deployment_service",
            workflow_id=pointer.workflow_id,
            project_id=pointer.project_id,
            agent_id=pointer.agent_id,
            execution_id=pointer.execution_id,
            trace_id=pointer.trace_id,
            provenance_reference=pointer,
            payload_summary={"deployment_status": payload.get("deployment_status")},
        )
        registry.register_evidence(dep_ev)
        evs.append(dep_ev)

        refs = [dep_ev.evidence_id]
        if docker_ev:
            refs.append(docker_ev.evidence_id)

        c1 = ClaimRecord(
            statement=f"Deployment status is {payload.get('deployment_status')}",
            claim_type=ClaimCategory.EXECUTION_CLAIM,
            value=payload.get("deployment_status"),
            evidence_refs=refs,
            provenance=pointer,
        )
        registry.register_claim(c1)
        claims.append(c1)

        return evs, claims, edges

    # ── 10. MonitoringAgent ───────────────────────────────────────────────────
    @classmethod
    def _extract_monitor(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        mon_ev = EvidenceRecord(
            evidence_type=EvidenceType.MONITORING_RECORD,
            source_type=SourceType.METRIC_COMPUTATION,
            source_identifier="drift_detector",
            workflow_id=pointer.workflow_id,
            project_id=pointer.project_id,
            agent_id=pointer.agent_id,
            execution_id=pointer.execution_id,
            trace_id=pointer.trace_id,
            provenance_reference=pointer,
            payload_summary={"drift_score": payload.get("drift_score"), "drift_detected": payload.get("drift_detected")},
        )
        registry.register_evidence(mon_ev)
        evs.append(mon_ev)

        c1 = ClaimRecord(
            statement=f"Data drift score: {payload.get('drift_score')} (detected={payload.get('drift_detected')})",
            claim_type=ClaimCategory.ML_METRIC_CLAIM,
            value=payload.get("drift_score"),
            evidence_refs=[mon_ev.evidence_id],
            provenance=pointer,
        )
        registry.register_claim(c1)
        claims.append(c1)

        return evs, claims, edges

    # ── 11. SelfHealer ────────────────────────────────────────────────────────
    @classmethod
    def _extract_self_healer(cls, state_before, state_after, payload, tool_records, tool_ev_map, raw_ev, registry, tracker, pointer):
        evs, claims, edges = [], [], []

        heal_ev = EvidenceRecord(
            evidence_type=EvidenceType.REPAIR_RECORD,
            source_type=SourceType.AGENT_EXECUTION,
            source_identifier="self_healer",
            workflow_id=pointer.workflow_id,
            project_id=pointer.project_id,
            agent_id=pointer.agent_id,
            execution_id=pointer.execution_id,
            trace_id=pointer.trace_id,
            provenance_reference=pointer,
            payload_summary={"fix_id": payload.get("fix_id"), "auto_fixable": payload.get("auto_fixable"), "post_repair_validation": True},
        )
        registry.register_evidence(heal_ev)
        evs.append(heal_ev)

        c1 = ClaimRecord(
            statement=f"Applied repair strategy {payload.get('fix_id')} (auto_fixable={payload.get('auto_fixable')})",
            claim_type=ClaimCategory.EXECUTION_CLAIM,
            value=payload.get("fix_id"),
            evidence_refs=[heal_ev.evidence_id],
            provenance=pointer,
        )
        registry.register_claim(c1)
        claims.append(c1)

        return evs, claims, edges
