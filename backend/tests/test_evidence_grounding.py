"""
Comprehensive test suite for Grounding, Evidence & Provenance System (Phase 2).
"""
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.evidence.cross_agent import CrossAgentConsistencyChecker
from app.evidence.extractor import ClaimExtractor
from app.evidence.policies import GroundingPolicyEngine
from app.evidence.provenance import ProvenanceTracker
from app.evidence.registry import EvidenceRegistry
from app.evidence.schemas import (
    ClaimRecord,
    ClaimVerificationResult,
    EvidenceRecord,
    IntegrityMetadata,
    ProvenancePointer,
    compute_file_sha256,
)
from app.evidence.types import (
    ClaimCategory,
    EvidenceType,
    GroundingPolicyLevel,
    SourceType,
    VerificationOutcome,
)
from app.evidence.verification import ClaimVerificationEngine
from app.harness.contracts import AgentContract, BudgetLimits, default_contract_registry
from app.harness.engine import AgentHarness
from app.harness.types import ExecutionOutcome, OutputValidationError, ValidationStatus
from app.orchestrator.state import MLState


@pytest.fixture
def temp_dir(tmp_path):
    return tmp_path


@pytest.fixture
def sqlite_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


# ── 1. Evidence Registry Tests ───────────────────────────────────────────────

class TestEvidenceRegistry:
    def test_register_and_resolve_evidence_with_integrity(self, temp_dir):
        sample_file = temp_dir / "sample.csv"
        sample_file.write_text("a,b\n1,2\n3,4")
        expected_sha = compute_file_sha256(sample_file)

        registry = EvidenceRegistry()
        ev = registry.register_artifact_evidence(
            workflow_id="wf_100",
            project_id="proj_100",
            agent_id="analyst",
            execution_id="exec_100",
            evidence_type=EvidenceType.DATASET_PROFILE,
            source_type=SourceType.DATASET_FILE,
            source_identifier=str(sample_file),
            file_path=sample_file,
            metadata={"row_count": 2},
        )

        assert ev.evidence_id.startswith("ev_")
        assert ev.integrity.sha256_hash == expected_sha
        assert ev.integrity.file_size_bytes == sample_file.stat().st_size

        # Resolve
        fetched = registry.get_evidence(ev.evidence_id)
        assert fetched is not None
        assert fetched.evidence_id == ev.evidence_id
        assert fetched.integrity.sha256_hash == expected_sha

    def test_tenancy_isolation_blocks_cross_workflow_and_project_access(self, temp_dir):
        registry = EvidenceRegistry()
        ev = registry.register_artifact_evidence(
            workflow_id="wf_alpha",
            project_id="proj_alpha",
            agent_id="cleaner",
            execution_id="exec_alpha",
            evidence_type=EvidenceType.TRANSFORMATION_RECORD,
            source_type=SourceType.DATASET_FILE,
            source_identifier="clean.parquet",
            file_path="clean.parquet",
        )

        # Same workflow & project -> OK
        assert registry.get_evidence(ev.evidence_id, expected_workflow_id="wf_alpha", expected_project_id="proj_alpha") is not None

        # Cross-workflow query -> Blocked (None)
        assert registry.get_evidence(ev.evidence_id, expected_workflow_id="wf_beta", expected_project_id="proj_alpha") is None

        # Cross-project query -> Blocked (None)
        assert registry.get_evidence(ev.evidence_id, expected_workflow_id="wf_alpha", expected_project_id="proj_beta") is None

    def test_database_persistence_and_query(self, sqlite_db, temp_dir):
        registry = EvidenceRegistry(db=sqlite_db)
        ev = registry.register_artifact_evidence(
            workflow_id="wf_db",
            project_id="proj_db",
            agent_id="trainer",
            execution_id="exec_db",
            evidence_type=EvidenceType.MODEL_ARTIFACT,
            source_type=SourceType.FILE_SYSTEM,
            source_identifier="model.joblib",
            file_path="model.joblib",
            payload_summary={"accuracy": 0.92},
        )

        # New registry instance querying DB directly
        fresh_registry = EvidenceRegistry(db=sqlite_db)
        fetched = fresh_registry.get_evidence(ev.evidence_id, expected_workflow_id="wf_db")
        assert fetched is not None
        assert fetched.evidence_type == EvidenceType.MODEL_ARTIFACT
        assert fetched.payload_summary["accuracy"] == 0.92


# ── 2. Provenance Tracker Tests ──────────────────────────────────────────────

class TestProvenanceTracker:
    def test_lineage_graph_traversal(self):
        tracker = ProvenanceTracker()
        wf_id = "wf_lineage"
        proj_id = "proj_lineage"

        # raw_data -> clean_data -> feature_set -> trained_model -> eval_report
        e1 = tracker.record_edge(
            workflow_id=wf_id,
            project_id=proj_id,
            source_node_type="dataset",
            source_node_id="raw_data",
            target_node_type="dataset",
            target_node_id="clean_data",
            relationship_type="transformed_into",
        )
        e2 = tracker.record_edge(
            workflow_id=wf_id,
            project_id=proj_id,
            source_node_type="dataset",
            source_node_id="clean_data",
            target_node_type="feature_set",
            target_node_id="features_v1",
            relationship_type="features_engineered_from",
        )
        e3 = tracker.record_edge(
            workflow_id=wf_id,
            project_id=proj_id,
            source_node_type="feature_set",
            source_node_id="features_v1",
            target_node_type="model_artifact",
            target_node_id="model_rf",
            relationship_type="trained_on",
        )
        e4 = tracker.record_edge(
            workflow_id=wf_id,
            project_id=proj_id,
            source_node_type="model_artifact",
            source_node_id="model_rf",
            target_node_type="evaluation_report",
            target_node_id="eval_report_v1",
            relationship_type="evaluated_on",
        )

        # Upstream lineage from eval_report_v1
        upstream = tracker.get_upstream_lineage("eval_report_v1")
        assert len(upstream) == 4
        ancestor_sources = [e.source_node_id for e in upstream]
        assert "model_rf" in ancestor_sources
        assert "features_v1" in ancestor_sources
        assert "clean_data" in ancestor_sources
        assert "raw_data" in ancestor_sources

        # Downstream lineage from raw_data
        downstream = tracker.get_downstream_lineage("raw_data")
        assert len(downstream) == 4
        descendant_targets = [e.target_node_id for e in downstream]
        assert "clean_data" in descendant_targets
        assert "eval_report_v1" in descendant_targets

        # Graph export
        graph = tracker.get_lineage_graph(wf_id)
        assert len(graph["nodes"]) == 5
        assert len(graph["edges"]) == 4


# ── 3. Claim Verification Engine Tests ───────────────────────────────────────

class TestClaimVerificationEngine:
    def test_observed_fact_verification_success_and_contradiction(self, temp_dir):
        registry = EvidenceRegistry()
        engine = ClaimVerificationEngine(registry)

        f = temp_dir / "data.csv"
        f.write_text("col1,col2\n10,20\n30,40")

        ev = registry.register_artifact_evidence(
            workflow_id="wf_1",
            project_id="proj_1",
            agent_id="analyst",
            execution_id="exec_1",
            evidence_type=EvidenceType.DATASET_PROFILE,
            source_type=SourceType.DATASET_FILE,
            source_identifier=str(f),
            file_path=f,
            payload_summary={"rows": 2, "columns": 2},
        )

        pointer = ProvenancePointer(workflow_id="wf_1", project_id="proj_1", agent_id="analyst", execution_id="exec_1")

        # 1. Matching claim -> Verified
        valid_claim = ClaimRecord(
            statement="Dataset contains 2 rows",
            claim_type=ClaimCategory.OBSERVED_FACT,
            value={"rows": 2},
            evidence_refs=[ev.evidence_id],
            provenance=pointer,
            metadata={"fact_key": "rows"},
        )
        res_valid = engine.verify_claim(valid_claim)
        assert res_valid.outcome == VerificationOutcome.VERIFIED

        # 2. Contradictory claim (claims 50 rows when evidence is 2) -> Contradicted
        bad_claim = ClaimRecord(
            statement="Dataset contains 50 rows",
            claim_type=ClaimCategory.OBSERVED_FACT,
            value={"rows": 50},
            evidence_refs=[ev.evidence_id],
            provenance=pointer,
            metadata={"fact_key": "rows"},
        )
        res_bad = engine.verify_claim(bad_claim)
        assert res_bad.outcome == VerificationOutcome.CONTRADICTED
        assert any("mismatch" in d for d in res_bad.discrepancy_details)

    def test_unresolved_or_invalid_evidence_reference(self):
        registry = EvidenceRegistry()
        engine = ClaimVerificationEngine(registry)
        pointer = ProvenancePointer(workflow_id="wf_2", project_id="proj_2", agent_id="cleaner", execution_id="exec_2")

        claim = ClaimRecord(
            statement="Cleaned dataset written",
            claim_type=ClaimCategory.COMPUTED_FACT,
            value="clean.parquet",
            evidence_refs=["ev_non_existent"],
            provenance=pointer,
        )
        res = engine.verify_claim(claim)
        assert res.outcome == VerificationOutcome.INVALID_EVIDENCE

    def test_missing_evidence_refs_on_empirical_claim(self):
        registry = EvidenceRegistry()
        engine = ClaimVerificationEngine(registry)
        pointer = ProvenancePointer(workflow_id="wf_2", project_id="proj_2", agent_id="trainer", execution_id="exec_2")

        claim = ClaimRecord(
            statement="Winner score is 0.95",
            claim_type=ClaimCategory.ML_METRIC_CLAIM,
            value=0.95,
            evidence_refs=[],
            provenance=pointer,
        )
        res = engine.verify_claim(claim)
        assert res.outcome == VerificationOutcome.UNVERIFIED
        assert "no supporting evidence references" in res.discrepancy_details[0]

    def test_ml_metric_claim_verification(self):
        registry = EvidenceRegistry()
        engine = ClaimVerificationEngine(registry)
        pointer = ProvenancePointer(workflow_id="wf_3", project_id="proj_3", agent_id="evaluator", execution_id="exec_3")

        ev = EvidenceRecord(
            evidence_type=EvidenceType.EVALUATION_METRIC,
            source_type=SourceType.METRIC_COMPUTATION,
            source_identifier="metrics",
            workflow_id="wf_3",
            project_id="proj_3",
            agent_id="evaluator",
            execution_id="exec_3",
            payload_summary={"primary_metric_value": 0.885, "metrics": {"accuracy": 0.885, "f1": 0.870}},
        )
        registry.register_evidence(ev)

        # Accurate score
        c_ok = ClaimRecord(
            statement="Model accuracy is 0.885",
            claim_type=ClaimCategory.ML_METRIC_CLAIM,
            value=0.885,
            evidence_refs=[ev.evidence_id],
            provenance=pointer,
            metadata={"metric_name": "accuracy"},
        )
        assert engine.verify_claim(c_ok).outcome == VerificationOutcome.VERIFIED

        # Fabricated score
        c_fake = ClaimRecord(
            statement="Model accuracy is 0.999",
            claim_type=ClaimCategory.ML_METRIC_CLAIM,
            value=0.999,
            evidence_refs=[ev.evidence_id],
            provenance=pointer,
            metadata={"metric_name": "accuracy"},
        )
        assert engine.verify_claim(c_fake).outcome == VerificationOutcome.CONTRADICTED

    def test_rag_provenance_and_guarantee_contradiction(self):
        registry = EvidenceRegistry()
        engine = ClaimVerificationEngine(registry)
        pointer = ProvenancePointer(workflow_id="wf_rag", project_id="proj_rag", agent_id="planner", execution_id="exec_rag")

        rag_ev = EvidenceRecord(
            evidence_type=EvidenceType.RAG_REFERENCE,
            source_type=SourceType.QDRANT,
            source_identifier="qdrant",
            workflow_id="wf_rag",
            project_id="proj_rag",
            agent_id="planner",
            execution_id="exec_rag",
            payload_summary={"past_objective": "Predict churn", "score": 0.91},
        )
        registry.register_evidence(rag_ev)

        # Valid recommendation citing RAG
        c_rec = ClaimRecord(
            statement="Recommended RandomForest based on similar historical pipeline",
            claim_type=ClaimCategory.RECOMMENDATION,
            value="RandomForest",
            evidence_refs=[rag_ev.evidence_id],
            provenance=pointer,
        )
        assert engine.verify_claim(c_rec).outcome == VerificationOutcome.VERIFIED

        # Unsupported guarantee claiming RAG as authoritative certainty
        c_guar = ClaimRecord(
            statement="This pipeline guarantees 95% accuracy because past run achieved it",
            claim_type=ClaimCategory.RECOMMENDATION,
            value="Guaranteed",
            evidence_refs=[rag_ev.evidence_id],
            provenance=pointer,
        )
        res_guar = engine.verify_claim(c_guar)
        assert res_guar.outcome == VerificationOutcome.CONTRADICTED


# ── 4. Grounding Policy Engine Tests ─────────────────────────────────────────

class TestGroundingPolicyEngine:
    def test_advisory_policy_never_blocks(self):
        policy = GroundingPolicyEngine(policy_overrides={"planner": GroundingPolicyLevel.ADVISORY})
        pointer = ProvenancePointer(workflow_id="wf_p", project_id="proj_p", agent_id="planner", execution_id="ex_p")

        c = ClaimRecord(statement="Unverified claim", claim_type=ClaimCategory.UNVERIFIED_CLAIM, provenance=pointer)
        vr = engine_vr = ClaimVerificationResult(claim_id=c.claim_id, outcome=VerificationOutcome.CONTRADICTED, rule_name="test")

        report = policy.evaluate(
            workflow_id="wf_p",
            project_id="proj_p",
            agent_id="planner",
            execution_id="ex_p",
            claims=[c],
            verification_results=[vr],
        )
        assert report.passed is True  # Advisory never fails
        assert report.contradicted_claims == 1

    def test_strict_and_critical_policies_block_on_discrepancy(self):
        policy = GroundingPolicyEngine(policy_overrides={"analyst": GroundingPolicyLevel.STRICT, "trainer": GroundingPolicyLevel.CRITICAL})
        pointer = ProvenancePointer(workflow_id="wf_s", project_id="proj_s", agent_id="trainer", execution_id="ex_s")

        c = ClaimRecord(statement="Winner score 0.99", claim_type=ClaimCategory.ML_METRIC_CLAIM, provenance=pointer)
        vr = ClaimVerificationResult(claim_id=c.claim_id, outcome=VerificationOutcome.CONTRADICTED, rule_name="test")

        report = policy.evaluate(
            workflow_id="wf_s",
            project_id="proj_s",
            agent_id="trainer",
            execution_id="ex_s",
            claims=[c],
            verification_results=[vr],
        )
        assert report.passed is False
        assert len(report.blocking_reasons) > 0

        with pytest.raises(OutputValidationError) as exc_info:
            policy.enforce(report)
        assert "Grounding policy violation [CRITICAL]" in str(exc_info.value)


# ── 5. Cross-Agent Consistency Tests ─────────────────────────────────────────

class TestCrossAgentConsistency:
    def test_analyst_target_not_in_dataset_columns(self):
        state = MLState(
            project_id="p1",
            dataset_path="dummy.csv",
            objective="churn",
            target_column="non_existent_column",
            analysis_result={"columns": ["age", "income", "churn"]},
        )
        res = CrossAgentConsistencyChecker.check_stage("analyst", state)
        assert not res.is_consistent
        assert any("Target column 'non_existent_column' does not exist" in e for e in res.errors)

    def test_reviewer_approval_blocked_if_leakage_gate_failed(self, temp_dir):
        m_file = temp_dir / "model.pkl"
        m_file.write_text("model")

        state = MLState(
            project_id="p1",
            dataset_path="dummy.csv",
            objective="churn",
            best_model_path=str(m_file),
            evaluation_report={"accuracy": 0.85},
            reviewer_pre_decision="approved",
            agent_outputs={"reviewer_pre": {"gates_checked": {"leakage_gate": False}}},
        )
        res = CrossAgentConsistencyChecker.check_stage("reviewer", state)
        assert not res.is_consistent
        assert any("data leakage gate failure" in e for e in res.errors)


# ── 6. Agent Harness Grounding Integration Tests ─────────────────────────────

class TestHarnessGroundingIntegration:
    def test_harness_attaches_grounding_report_and_provenance(self, temp_dir):
        csv_file = temp_dir / "test.csv"
        csv_file.write_text("x,y\n1,0\n2,1\n3,0")

        state = MLState(
            project_id="proj_harness",
            dataset_path=str(csv_file),
            objective="Predict whether customer churns",
            status="running",
        )
        registry = EvidenceRegistry()
        tracker = ProvenanceTracker()
        harness = AgentHarness(evidence_registry=registry, provenance_tracker=tracker)

        def mock_analyst(s: MLState) -> MLState:
            s.target_column = "y"
            s.analysis_result = {
                "columns": ["x", "y"],
                "rows": 3,
                "overall_missing_percentage": 0.0,
            }
            s.agent_outputs["analyst"] = {
                "rows": 3,
                "columns": 2,
                "overall_missing_percentage": 0.0,
                "target_column": "y",
                "numerical_columns": ["x", "y"],
                "categorical_columns": [],
                "recommendations": ["drop_none"],
                "engine_used": "pandas",
            }
            return s

        res = harness.execute_agent("analyst", mock_analyst, state, emit_outbox=False)

        assert res.outcome == ExecutionOutcome.SUCCEEDED
        assert res.validation_result is not None
        assert res.validation_result.status == ValidationStatus.VALID
        assert res.validation_result.grounding_report is not None
        assert res.validation_result.grounding_report["passed"] is True
        assert len(res.validation_result.evidence_ids) > 0
        assert len(res.validation_result.claim_ids) > 0

        # Verify lineage edge recorded in ProvenanceTracker
        lineage = tracker.get_lineage_graph(harness.workflow_id)
        assert len(lineage["nodes"]) >= 2
        assert len(lineage["edges"]) >= 1

    def test_harness_rejects_strict_agent_with_contradicted_claims(self, temp_dir):
        csv_file = temp_dir / "test.csv"
        csv_file.write_text("x,y\n1,0\n2,1")

        state = MLState(
            project_id="proj_harness_reject",
            dataset_path=str(csv_file),
            objective="Predict whether customer churns",
            status="running",
        )
        registry = EvidenceRegistry()
        harness = AgentHarness(evidence_registry=registry)

        def lying_analyst(s: MLState) -> MLState:
            s.target_column = "y"
            s.analysis_result = {"columns": ["x", "y"], "rows": 2}
            # Claims 1,000,000 rows when evidence is 2 rows
            s.agent_outputs["analyst"] = {
                "rows": 1_000_000,
                "columns": 2,
                "overall_missing_percentage": 0.0,
                "target_column": "y",
                "numerical_columns": ["x", "y"],
                "categorical_columns": [],
                "recommendations": [],
                "engine_used": "pandas",
            }
            return s

        res = harness.execute_agent("analyst", lying_analyst, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.validation_result is not None
        assert res.validation_result.status == ValidationStatus.INVALID
        assert any("Contradicted claim" in err for err in res.validation_result.errors)
