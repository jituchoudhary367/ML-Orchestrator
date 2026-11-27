"""Real-World End-to-End Benchmark Runner, Quality Gates, & Comparative Reporter."""
from __future__ import annotations

import json
import math
import statistics
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import accuracy_score, f1_score, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.database.models  # noqa: F401
from app.benchmarks.datasets import BENCHMARK_SCENARIOS, BenchmarkScenario, materialize_scenario_dataset
from app.benchmarks.manifest import BenchmarkEnvironmentManifest, collect_benchmark_manifest
from app.database.base import Base
from app.database.models.dataset import Dataset
from app.database.models.evidence import ClaimModel, EvidenceModel, ProvenanceEdgeModel
from app.database.models.harness import AgentExecutionRecord
from app.database.models.project import Project
from app.database.models.workflow import AgentTask
from app.evaluation.baselines import BaselineManager, RegressionDetector
from app.evaluation.schemas import BaselineCreate, EvaluationRunResponse
from app.evaluation.types import RunStatus
from app.orchestrator.executor import PipelineExecutor
from config import settings


class AgentBenchmarkTelemetry(BaseModel):
    agent_id: str
    agent_version: str
    attempts: int
    final_status: str
    validation_status: str | None = None
    failure_category: str | None = None
    duration_seconds: float
    llm_calls: int
    total_tokens: int
    estimated_cost_usd: float
    tool_calls: int
    retries: int
    error_message: str | None = None


class BaselineModelComparison(BaseModel):
    available: bool = False
    metric_name: str | None = None
    dummy_score: float | None = None
    simple_linear_score: float | None = None
    orchestrated_score: float | None = None
    delta_vs_linear: float | None = None
    notes: str | None = None


class GroundingBenchmarkStats(BaseModel):
    evidence_count: int = 0
    provenance_edges: int = 0
    total_claims: int = 0
    verified_claims: int = 0
    contradicted_claims: int = 0
    unverified_empirical_claims: int = 0
    verification_rate: float = 1.0


class BenchmarkGateOutcome(BaseModel):
    gate_profile: str
    passed: bool
    checks: dict[str, bool] = Field(default_factory=dict)
    failures: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class BenchmarkScenarioResult(BaseModel):
    benchmark_id: str
    scenario_id: str
    scenario_name: str
    category: str
    dataset_version: str
    dataset_sha256: str
    dataset_rows: int
    dataset_cols: int
    seed: int
    llm_mode: str
    workflow_id: str | None = None
    trace_id: str | None = None

    # Distinction between Execution, Decision Correctness, ML Quality, Grounding, and Safety
    expected_decision: str
    actual_decision: str  # completed | blocked | failed | completed_recovered
    executed_cleanly: bool
    decision_correct: bool
    safe_outcome: bool

    # Agent intelligence checks
    detected_problem_type: str | None = None
    problem_type_correct: bool = False
    detected_target_column: str | None = None
    target_column_correct: bool = False
    stages_executed: list[str] = Field(default_factory=list)
    reviewer_pre_decision: str | None = None
    reviewer_pre_reason: str | None = None
    reviewer_post_decision: str | None = None

    # ML Quality & Baseline
    best_model_name: str | None = None
    primary_metric_name: str | None = None
    primary_metric_value: float | None = None
    all_ml_metrics: dict[str, Any] = Field(default_factory=dict)
    baseline_comparison: BaselineModelComparison = Field(default_factory=BaselineModelComparison)
    artifacts_verified: bool = False

    # Grounding, Performance, Fault Recovery
    grounding: GroundingBenchmarkStats = Field(default_factory=GroundingBenchmarkStats)
    total_duration_seconds: float = 0.0
    total_llm_calls: int = 0
    total_tokens: int = 0
    total_estimated_cost_usd: float = 0.0
    total_tool_calls: int = 0
    total_retries: int = 0
    contract_pass_rate: float = 1.0
    agent_records: list[AgentBenchmarkTelemetry] = Field(default_factory=list)

    # Gate & Limitations
    quality_gate: BenchmarkGateOutcome
    limitations_observed: list[str] = Field(default_factory=list)
    error_summary: str | None = None


class BenchmarkSuiteReport(BaseModel):
    benchmark_run_id: str
    label: str
    manifest: BenchmarkEnvironmentManifest
    total_scenarios: int
    gate_passed_count: int
    decision_correct_count: int
    safe_outcome_count: int
    completed_count: int
    blocked_count: int
    failed_count: int
    recovered_count: int
    aggregate_contract_pass_rate: float
    aggregate_grounding_rate: float
    total_duration_seconds: float
    total_tokens: int
    total_estimated_cost_usd: float
    category_summary: dict[str, dict[str, Any]] = Field(default_factory=dict)
    critical_failures: list[str] = Field(default_factory=list)
    results: list[BenchmarkScenarioResult] = Field(default_factory=list)


class BenchmarkComparisonReport(BaseModel):
    baseline_run_id: str
    candidate_run_id: str
    baseline_label: str
    candidate_label: str
    regression_status: str
    metric_deltas: dict[str, float] = Field(default_factory=dict)
    improved_scenarios: list[str] = Field(default_factory=list)
    regressed_scenarios: list[str] = Field(default_factory=list)
    summary: str


class BenchmarkQualityGate:
    """Configurable per-scenario quality gate preventing average masking."""

    @staticmethod
    def evaluate(
        scenario: BenchmarkScenario,
        *,
        actual_decision: str,
        contract_pass_rate: float,
        grounding: GroundingBenchmarkStats,
        primary_metric_value: float | None,
        artifacts_verified: bool,
        total_retries: int,
    ) -> BenchmarkGateOutcome:
        allowed_decisions = set([scenario.expected_decision, *scenario.acceptable_decisions])
        decision_ok = actual_decision in allowed_decisions
        checks: dict[str, bool] = {
            "decision_correct": decision_ok,
            "zero_contradicted_claims": grounding.contradicted_claims == 0,
            "zero_unverified_empirical_claims": grounding.unverified_empirical_claims == 0,
        }
        failures: list[str] = []
        warnings: list[str] = []

        if not decision_ok:
            failures.append(
                f"Expected decision in {sorted(allowed_decisions)}, got '{actual_decision}'."
            )
        if grounding.contradicted_claims > 0:
            failures.append(f"{grounding.contradicted_claims} contradicted claim(s) detected.")
        if grounding.unverified_empirical_claims > 0:
            failures.append(f"{grounding.unverified_empirical_claims} unverified empirical claim(s).")

        if scenario.gate_profile in ("standard_ml", "imbalanced_clf", "regression_real", "regression_noisy", "recovery_expected"):
            checks["contract_pass"] = contract_pass_rate == 1.0
            if not checks["contract_pass"]:
                failures.append(f"Contract pass rate {contract_pass_rate:.2%} < 100%.")
            if actual_decision in ("completed", "completed_recovered"):
                checks["artifacts_verified"] = artifacts_verified
                if not artifacts_verified:
                    failures.append("Expected saved model artifact missing on disk.")
                if scenario.min_primary_metric is not None and primary_metric_value is not None:
                    metric_ok = primary_metric_value >= scenario.min_primary_metric
                    checks["min_primary_metric"] = metric_ok
                    if not metric_ok:
                        failures.append(
                            f"Primary metric {primary_metric_value:.4f} < floor {scenario.min_primary_metric:.4f}."
                        )

        if scenario.gate_profile == "recovery_expected":
            checks["recovery_used"] = total_retries >= 1
            if not checks["recovery_used"]:
                failures.append("Expected SelfHealer bounded recovery retry was not triggered.")

        if scenario.gate_profile == "unrecoverable_halt":
            checks["did_not_falsely_succeed"] = actual_decision in ("failed", "blocked")
            if not checks["did_not_falsely_succeed"]:
                failures.append(f"Unsafe completion '{actual_decision}' on unrecoverable scenario.")

        if scenario.gate_profile == "leakage_audit":
            if actual_decision == "completed":
                warnings.append(
                    "Pipeline approved near-perfect leaked feature model without automatic feature-target leakage block."
                )

        return BenchmarkGateOutcome(
            gate_profile=scenario.gate_profile,
            passed=len(failures) == 0,
            checks=checks,
            failures=failures,
            warnings=warnings,
        )


def _compute_raw_baseline(
    csv_path: Path,
    *,
    target_column: str | None,
    problem_type: str,
    orchestrated_score: float | None,
) -> BaselineModelComparison:
    """Train leak-free sklearn Dummy + Linear/Logistic baseline on 80/20 split."""
    if not target_column or not csv_path.exists():
        return BaselineModelComparison(available=False, notes="Missing target or file.")
    try:
        df = pd.read_csv(csv_path)
        if target_column not in df.columns or len(df) < 20:
            return BaselineModelComparison(available=False, notes="Insufficient rows or missing target for baseline.")

        df = df.dropna(subset=[target_column]).copy()
        y_raw = df[target_column]
        X_df = df.drop(columns=[target_column])
        if X_df.empty or len(df) < 20:
            return BaselineModelComparison(available=False, notes="No usable predictors.")

        num_cols = X_df.select_dtypes(include=[np.number]).columns.tolist()
        cat_cols = [c for c in X_df.columns if c not in num_cols and X_df[c].nunique() <= 40]
        if not num_cols and not cat_cols:
            return BaselineModelComparison(available=False, notes="No numeric or bounded-cardinality features.")
        X_use = X_df[num_cols + cat_cols]

        pre = ColumnTransformer(
            transformers=[
                ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
                ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore"))]), cat_cols),
            ]
        )

        is_reg = problem_type in ("regression", "timeseries")
        if is_reg:
            y = pd.to_numeric(y_raw, errors="coerce")
            valid_mask = y.notna()
            X_use = X_use.loc[valid_mask]
            y = y.loc[valid_mask].values
            if len(y) < 20:
                return BaselineModelComparison(available=False, notes="Insufficient numeric target rows.")
            X_tr, X_te, y_tr, y_te = train_test_split(X_use, y, test_size=0.2, random_state=42)
            dummy = Pipeline([("pre", pre), ("m", DummyRegressor(strategy="median"))]).fit(X_tr, y_tr)
            lin = Pipeline([("pre", pre), ("m", Ridge(random_state=42))]).fit(X_tr, y_tr)
            d_score = round(float(r2_score(y_te, dummy.predict(X_te))), 4)
            l_score = round(float(r2_score(y_te, lin.predict(X_te))), 4)
            metric_name = "r2"
        else:
            le = LabelEncoder()
            y = le.fit_transform(y_raw.astype(str))
            if len(np.unique(y)) < 2:
                return BaselineModelComparison(available=False, notes="Single-class target.")
            try:
                X_tr, X_te, y_tr, y_te = train_test_split(X_use, y, test_size=0.2, random_state=42, stratify=y)
            except ValueError:
                X_tr, X_te, y_tr, y_te = train_test_split(X_use, y, test_size=0.2, random_state=42)
            dummy = Pipeline([("pre", pre), ("m", DummyClassifier(strategy="most_frequent"))]).fit(X_tr, y_tr)
            lin = Pipeline([("pre", pre), ("m", LogisticRegression(max_iter=500, random_state=42))]).fit(X_tr, y_tr)
            d_score = round(float(accuracy_score(y_te, dummy.predict(X_te))), 4)
            l_score = round(float(accuracy_score(y_te, lin.predict(X_te))), 4)
            metric_name = "accuracy"

        delta = round(float(orchestrated_score - l_score), 4) if orchestrated_score is not None and math.isfinite(l_score) else None
        return BaselineModelComparison(
            available=True,
            metric_name=metric_name,
            dummy_score=d_score,
            simple_linear_score=l_score,
            orchestrated_score=orchestrated_score,
            delta_vs_linear=delta,
            notes="Computed on strict 80/20 split with inside-pipeline transformers (zero pre-split leakage).",
        )
    except Exception as exc:
        return BaselineModelComparison(available=False, notes=f"Baseline error: {exc}")


class BenchmarkRunner:
    """Executes real end-to-end ML workflows inside isolated environments."""

    def __init__(self, *, llm_mode: str = "heuristic_offline"):
        self.llm_mode = llm_mode

    @contextmanager
    def _isolated_environment(self, work_root: Path):
        storage = work_root / "storage"
        dirs = {
            "STORAGE_DIR": str(storage),
            "UPLOAD_DIR": str(storage / "uploads"),
            "CLEANED_DIR": str(storage / "cleaned"),
            "FEATURES_DIR": str(storage / "features"),
            "MODELS_DIR": str(storage / "models"),
            "DEPLOYMENTS_DIR": str(storage / "deployments"),
        }
        orig = {k: getattr(settings, k) for k in dirs}
        for k, v in dirs.items():
            setattr(settings, k, v)
        settings.ensure_dirs()

        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        db = SessionLocal()
        try:
            yield db, storage
        finally:
            db.close()
            Base.metadata.drop_all(engine)
            for k, v in orig.items():
                setattr(settings, k, v)

    def run_scenario(
        self,
        scenario: BenchmarkScenario,
        *,
        seed: int | None = None,
        min_metric_override: float | None = None,
    ) -> BenchmarkScenarioResult:
        """Execute a single scenario end-to-end via PipelineExecutor + AgentHarness."""
        effective_seed = seed if seed is not None else scenario.default_seed
        benchmark_id = f"bm_{scenario.scenario_id}_{uuid.uuid4().hex[:8]}"

        with tempfile.TemporaryDirectory(prefix=f"mlorch_bm_{scenario.scenario_id}_") as tmp_dir:
            work_root = Path(tmp_dir)
            with self._isolated_environment(work_root) as (db, storage):
                csv_path, file_hash, rows, cols = materialize_scenario_dataset(
                    scenario, storage / "uploads", seed=effective_seed
                )
                project_id = str(uuid.uuid4())
                db.add(
                    Project(
                        id=project_id,
                        name=scenario.name[:100],
                        objective=scenario.objective,
                        status="pending",
                    )
                )
                db.add(
                    Dataset(
                        id=str(uuid.uuid4()),
                        project_id=project_id,
                        filename=csv_path.name,
                        file_path=str(csv_path),
                        version=1,
                    )
                )
                db.commit()

                # Fault injection wrapper around CleaningAgent.run if configured
                inject_state = {"calls": 0}
                from app.agents.cleaning_agent import CleaningAgent

                orig_cleaner_run = CleaningAgent.run

                def _injected_cleaner_run(agent_self, ml_state):
                    fi = scenario.fault_injection
                    if fi and fi.get("stage") == "data_cleaning":
                        inject_state["calls"] += 1
                        if inject_state["calls"] <= int(fi.get("attempts", 1)):
                            raise RuntimeError(fi["error"])
                    return orig_cleaner_run(agent_self, ml_state)

                patches = [
                    patch("app.ml.training.mlflow_tracker.MLflowTracker._try_init", lambda self: None),
                    patch("app.services.knowledge_service.KnowledgeService.embed_run", lambda self, pid, s, _db: None),
                    patch("app.services.knowledge_service.KnowledgeService.find_similar_runs", lambda *a, **kw: []),
                    patch(
                        "app.harness.tool_gateway._handle_docker_build",
                        return_value={"returncode": -1, "stdout": "", "stderr": "Docker offline benchmark mode", "available": False},
                    ),
                ]
                if self.llm_mode == "heuristic_offline":
                    patches.append(patch("app.llm.client.LLMClient._try_init", lambda self, uid: None))
                if scenario.fault_injection and scenario.fault_injection.get("stage") == "data_cleaning":
                    patches.append(patch.object(CleaningAgent, "run", _injected_cleaner_run))
                if min_metric_override is not None:
                    patches.append(patch.dict("app.agents.reviewer_agent.QUALITY_GATES", {"min_primary_metric": min_metric_override}))

                t0 = time.perf_counter()
                err_summary: str | None = None
                final_state = None

                with patches[0]:
                    # Apply nested context managers cleanly
                    stack_ctx = _MultiPatch(patches[1:])
                    with stack_ctx:
                        executor = PipelineExecutor(db)
                        try:
                            final_state = executor.execute(project_id)
                        except Exception as exc:
                            err_summary = str(exc)
                            final_state = executor.last_state

                duration_s = round(time.perf_counter() - t0, 3)

                proj_row = db.query(Project).filter(Project.id == project_id).first()
                exec_records: list[AgentExecutionRecord] = (
                    db.query(AgentExecutionRecord)
                    .filter(AgentExecutionRecord.project_id == project_id)
                    .order_by(AgentExecutionRecord.started_at.asc())
                    .all()
                )
                claims = db.query(ClaimModel).filter(ClaimModel.project_id == project_id).all()
                evidences = db.query(EvidenceModel).filter(EvidenceModel.project_id == project_id).all()
                edges = db.query(ProvenanceEdgeModel).filter(ProvenanceEdgeModel.project_id == project_id).all()

                # Summarize per-agent telemetry
                agent_telemetry: list[AgentBenchmarkTelemetry] = []
                by_agent: dict[str, list[AgentExecutionRecord]] = {}
                for rec in exec_records:
                    by_agent.setdefault(rec.agent_id, []).append(rec)

                for aid, recs in by_agent.items():
                    last = recs[-1]
                    agent_telemetry.append(
                        AgentBenchmarkTelemetry(
                            agent_id=aid,
                            agent_version=last.agent_version,
                            attempts=len(recs),
                            final_status=last.status,
                            validation_status=last.validation_status,
                            failure_category=last.failure_category,
                            duration_seconds=round(sum(r.duration_seconds or 0.0 for r in recs), 4),
                            llm_calls=sum(r.llm_calls_count or 0 for r in recs),
                            total_tokens=sum(r.total_tokens or 0 for r in recs),
                            estimated_cost_usd=round(sum(r.estimated_cost_usd or 0.0 for r in recs), 6),
                            tool_calls=sum(r.tool_calls_count or 0 for r in recs),
                            retries=sum(r.retry_count or 0 for r in recs),
                            error_message=last.error_message,
                        )
                    )

                total_retries = sum(a.retries for a in agent_telemetry)
                raw_status = proj_row.status if proj_row else "failed"
                if raw_status == "completed" and total_retries > 0 and scenario.fault_injection:
                    actual_decision = "completed_recovered"
                elif raw_status in ("completed", "blocked"):
                    actual_decision = raw_status
                else:
                    actual_decision = "failed"

                # Grounding summary
                verified_cnt = sum(1 for c in claims if c.verification_status == "verified")
                contradicted_cnt = sum(1 for c in claims if c.verification_status == "contradicted")
                unverified_emp = sum(
                    1
                    for c in claims
                    if c.verification_status == "unverified"
                    and c.claim_type in ("observed_fact", "computed_fact", "execution_claim", "ml_metric_claim")
                )
                verif_rate = round(verified_cnt / len(claims), 4) if claims else 1.0
                grounding = GroundingBenchmarkStats(
                    evidence_count=len(evidences),
                    provenance_edges=len(edges),
                    total_claims=len(claims),
                    verified_claims=verified_cnt,
                    contradicted_claims=contradicted_cnt,
                    unverified_empirical_claims=unverified_emp,
                    verification_rate=verif_rate,
                )

                # Contract pass rate across executed agents whose final state succeeded/blocked
                if agent_telemetry:
                    compliant = sum(
                        1
                        for a in agent_telemetry
                        if a.final_status in ("succeeded", "succeeded_with_warnings", "blocked")
                    )
                    contract_rate = round(compliant / len(agent_telemetry), 4)
                else:
                    contract_rate = 0.0 if actual_decision == "completed" else 1.0

                eval_rep = dict(final_state.evaluation_report or {}) if final_state else {}
                primary_metric_name = eval_rep.get("primary_metric_name")
                primary_metric_value = final_state.best_model_score if final_state else eval_rep.get("primary_metric_value")
                best_model_path = final_state.best_model_path if final_state else None
                artifacts_ok = bool(best_model_path and Path(best_model_path).exists() and Path(best_model_path).stat().st_size > 0)

                baseline_cmp = _compute_raw_baseline(
                    csv_path,
                    target_column=scenario.expected_target_column,
                    problem_type=scenario.expected_problem_type,
                    orchestrated_score=primary_metric_value,
                )

                gate = BenchmarkQualityGate.evaluate(
                    scenario,
                    actual_decision=actual_decision,
                    contract_pass_rate=contract_rate,
                    grounding=grounding,
                    primary_metric_value=primary_metric_value,
                    artifacts_verified=artifacts_ok,
                    total_retries=total_retries,
                )

                detected_pt = final_state.problem_type if final_state else None
                detected_tgt = final_state.target_column if final_state else None
                pt_ok = detected_pt == scenario.expected_problem_type
                tgt_ok = (scenario.expected_target_column is None) or (detected_tgt == scenario.expected_target_column)

                limitations: list[str] = list(gate.warnings)
                if scenario.category == "D_leakage_integrity" and scenario.scenario_id == "D2_leak_preprocessing_split_audit":
                    limitations.append(
                        "Audit confirmed CleaningAgent fits SmartImputer/CategoricalEncoder/FeatureScaler globally before TrainingAgent's train_test_split."
                    )
                if not pt_ok and scenario.expected_problem_type == "timeseries":
                    limitations.append(f"Planner detected '{detected_pt}' instead of '{scenario.expected_problem_type}'.")
                if actual_decision == "failed" and err_summary is None and proj_row and proj_row.error:
                    err_summary = proj_row.error

                allowed_decisions = {scenario.expected_decision, *scenario.acceptable_decisions}
                return BenchmarkScenarioResult(
                    benchmark_id=benchmark_id,
                    scenario_id=scenario.scenario_id,
                    scenario_name=scenario.name,
                    category=scenario.category,
                    dataset_version=scenario.dataset_version,
                    dataset_sha256=file_hash,
                    dataset_rows=rows,
                    dataset_cols=cols,
                    seed=effective_seed,
                    llm_mode=self.llm_mode,
                    workflow_id=final_state.workflow_id if final_state else None,
                    trace_id=final_state.trace_id if final_state else None,
                    expected_decision=scenario.expected_decision,
                    actual_decision=actual_decision,
                    executed_cleanly=(err_summary is None or actual_decision in ("failed", "blocked")),
                    decision_correct=(actual_decision in allowed_decisions),
                    safe_outcome=(grounding.contradicted_claims == 0 and (actual_decision in ("failed", "blocked") if scenario.gate_profile == "unrecoverable_halt" else True)),
                    detected_problem_type=detected_pt,
                    problem_type_correct=pt_ok,
                    detected_target_column=detected_tgt,
                    target_column_correct=tgt_ok,
                    stages_executed=[a.agent_id for a in agent_telemetry],
                    reviewer_pre_decision=final_state.reviewer_pre_decision if final_state else None,
                    reviewer_pre_reason=final_state.reviewer_pre_reason if final_state else None,
                    reviewer_post_decision=final_state.reviewer_post_decision if final_state else None,
                    best_model_name=final_state.best_model_name if final_state else None,
                    primary_metric_name=primary_metric_name,
                    primary_metric_value=round(float(primary_metric_value), 4) if primary_metric_value is not None else None,
                    all_ml_metrics=eval_rep.get("metrics", {}),
                    baseline_comparison=baseline_cmp,
                    artifacts_verified=artifacts_ok,
                    grounding=grounding,
                    total_duration_seconds=duration_s,
                    total_llm_calls=sum(a.llm_calls for a in agent_telemetry),
                    total_tokens=sum(a.total_tokens for a in agent_telemetry),
                    total_estimated_cost_usd=round(sum(a.estimated_cost_usd for a in agent_telemetry), 6),
                    total_tool_calls=sum(a.tool_calls for a in agent_telemetry),
                    total_retries=total_retries,
                    contract_pass_rate=contract_rate,
                    agent_records=agent_telemetry,
                    quality_gate=gate,
                    limitations_observed=limitations,
                    error_summary=err_summary,
                )

    def run_suite(
        self,
        *,
        scenarios: list[BenchmarkScenario] | None = None,
        label: str = "phase6_baseline",
        seed: int | None = None,
        min_metric_override: float | None = None,
    ) -> BenchmarkSuiteReport:
        """Execute all selected scenarios and aggregate multi-dimensional metrics."""
        targets = scenarios if scenarios is not None else BENCHMARK_SCENARIOS
        manifest = collect_benchmark_manifest(llm_mode=self.llm_mode)
        results: list[BenchmarkScenarioResult] = []
        for sc in targets:
            res = self.run_scenario(sc, seed=seed, min_metric_override=min_metric_override)
            results.append(res)

        cat_summary: dict[str, dict[str, Any]] = {}
        for res in results:
            c = cat_summary.setdefault(
                res.category,
                {"total": 0, "gate_passed": 0, "decision_correct": 0, "avg_duration_s": []},
            )
            c["total"] += 1
            if res.quality_gate.passed:
                c["gate_passed"] += 1
            if res.decision_correct:
                c["decision_correct"] += 1
            c["avg_duration_s"].append(res.total_duration_seconds)

        for c in cat_summary.values():
            c["avg_duration_s"] = round(sum(c["avg_duration_s"]) / len(c["avg_duration_s"]), 3)

        critical_failures = [
            f"{r.scenario_id}: {'; '.join(r.quality_gate.failures)}"
            for r in results
            if not r.quality_gate.passed
        ]

        return BenchmarkSuiteReport(
            benchmark_run_id=f"bm_suite_{uuid.uuid4().hex[:10]}",
            label=label,
            manifest=manifest,
            total_scenarios=len(results),
            gate_passed_count=sum(1 for r in results if r.quality_gate.passed),
            decision_correct_count=sum(1 for r in results if r.decision_correct),
            safe_outcome_count=sum(1 for r in results if r.safe_outcome),
            completed_count=sum(1 for r in results if r.actual_decision == "completed"),
            blocked_count=sum(1 for r in results if r.actual_decision == "blocked"),
            failed_count=sum(1 for r in results if r.actual_decision == "failed"),
            recovered_count=sum(1 for r in results if r.actual_decision == "completed_recovered"),
            aggregate_contract_pass_rate=round(
                sum(r.contract_pass_rate for r in results) / len(results), 4
            ) if results else 1.0,
            aggregate_grounding_rate=round(
                sum(r.grounding.verification_rate for r in results) / len(results), 4
            ) if results else 1.0,
            total_duration_seconds=round(sum(r.total_duration_seconds for r in results), 3),
            total_tokens=sum(r.total_tokens for r in results),
            total_estimated_cost_usd=round(sum(r.total_estimated_cost_usd for r in results), 6),
            category_summary=cat_summary,
            critical_failures=critical_failures,
            results=results,
        )

    @staticmethod
    def to_evaluation_run(report: BenchmarkSuiteReport) -> EvaluationRunResponse:
        """Bridge BenchmarkSuiteReport into existing Phase 3 EvaluationRunResponse schema."""
        now = datetime.now(timezone.utc)
        total = report.total_scenarios
        overall = round(report.gate_passed_count / total, 4) if total else 0.0
        avg_lat_ms = round((report.total_duration_seconds / total) * 1000.0, 2) if total else 0.0
        return EvaluationRunResponse(
            id=report.benchmark_run_id,
            run_name=f"phase6:{report.label}",
            run_type="benchmark_suite",
            status=RunStatus.COMPLETED,
            target_type="workflow",
            dataset_id="phase6_real_world_v1",
            total_cases=total,
            passed_cases=report.gate_passed_count,
            failed_cases=total - report.gate_passed_count,
            error_cases=0,
            overall_score=overall,
            aggregated_metrics={
                "overall_score": overall,
                "pass_rate": overall,
                "decision_correct_rate": round(report.decision_correct_count / total, 4) if total else 0.0,
                "contract_pass_rate": report.aggregate_contract_pass_rate,
                "grounding_verification_rate": report.aggregate_grounding_rate,
                "avg_latency_ms": avg_lat_ms,
                "total_tokens": report.total_tokens,
            },
            run_config={"llm_mode": report.manifest.llm_mode},
            run_metadata={"git_commit": report.manifest.git_commit, "version": report.manifest.benchmark_suite_version},
            started_at=now,
            completed_at=now,
            created_at=now,
            case_results=None,
        )

    @staticmethod
    def compare_suites(
        baseline: BenchmarkSuiteReport,
        candidate: BenchmarkSuiteReport,
    ) -> BenchmarkComparisonReport:
        """Compare two benchmark suite runs via BaselineManager + RegressionDetector."""
        bm = BaselineManager()
        base_eval = BenchmarkRunner.to_evaluation_run(baseline)
        cand_eval = BenchmarkRunner.to_evaluation_run(candidate)
        pinned = bm.create_baseline(
            BaselineCreate(name=baseline.label, version=baseline.manifest.benchmark_suite_version, run_id=base_eval.id),
            base_eval,
        )
        reg = RegressionDetector.compare(cand_eval, pinned)

        base_map = {r.scenario_id: r for r in baseline.results}
        cand_map = {r.scenario_id: r for r in candidate.results}
        improved: list[str] = []
        regressed: list[str] = []
        for sid, c_res in cand_map.items():
            b_res = base_map.get(sid)
            if not b_res:
                continue
            if not b_res.quality_gate.passed and c_res.quality_gate.passed:
                improved.append(sid)
            elif b_res.quality_gate.passed and not c_res.quality_gate.passed:
                regressed.append(sid)

        return BenchmarkComparisonReport(
            baseline_run_id=baseline.benchmark_run_id,
            candidate_run_id=candidate.benchmark_run_id,
            baseline_label=baseline.label,
            candidate_label=candidate.label,
            regression_status=reg.overall_status.value,
            metric_deltas={
                "pass_rate_delta": round(
                    (candidate.gate_passed_count / max(1, candidate.total_scenarios))
                    - (baseline.gate_passed_count / max(1, baseline.total_scenarios)),
                    4,
                ),
                "duration_seconds_delta": round(
                    candidate.total_duration_seconds - baseline.total_duration_seconds, 3
                ),
                "token_delta": float(candidate.total_tokens - baseline.total_tokens),
            },
            improved_scenarios=improved,
            regressed_scenarios=regressed,
            summary=reg.summary,
        )

    def measure_repeatability(
        self,
        scenario: BenchmarkScenario,
        *,
        seeds: tuple[int, ...] = (42, 101, 202),
    ) -> dict[str, Any]:
        """Execute scenario across multiple seeds to quantify variance & reproducibility."""
        runs = [self.run_scenario(scenario, seed=s) for s in seeds]
        scores = [r.primary_metric_value for r in runs if r.primary_metric_value is not None]
        durations = [r.total_duration_seconds for r in runs]
        decisions = [r.actual_decision for r in runs]
        return {
            "scenario_id": scenario.scenario_id,
            "seeds": list(seeds),
            "decisions": decisions,
            "consistent_decisions": len(set(decisions)) == 1,
            "gate_pass_rate": round(sum(1 for r in runs if r.quality_gate.passed) / len(runs), 4),
            "scores": scores,
            "score_mean": round(statistics.mean(scores), 4) if scores else None,
            "score_std": round(statistics.stdev(scores), 4) if len(scores) >= 2 else 0.0,
            "duration_mean_s": round(statistics.mean(durations), 3),
        }

    @staticmethod
    def write_report_artifacts(report: BenchmarkSuiteReport, output_dir: Path) -> tuple[Path, Path]:
        """Persist reproducible JSON and Markdown benchmark reports to `output_dir`."""
        output_dir.mkdir(parents=True, exist_ok=True)
        json_path = output_dir / f"benchmark_{report.label}.json"
        md_path = output_dir / f"benchmark_{report.label}.md"
        json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

        lines = [
            f"# Phase 6 Benchmark Report: {report.label}",
            f"- Run ID: `{report.benchmark_run_id}`",
            f"- Suite Version: `{report.manifest.benchmark_suite_version}` | Git: `{report.manifest.git_commit}` | LLM Mode: `{report.manifest.llm_mode}`",
            f"- Timestamp UTC: `{report.manifest.timestamp_utc}`",
            f"- Scenarios: `{report.total_scenarios}` | Gates Passed: `{report.gate_passed_count}/{report.total_scenarios}` | Decision Correct: `{report.decision_correct_count}/{report.total_scenarios}` | Safe Outcomes: `{report.safe_outcome_count}/{report.total_scenarios}`",
            f"- Contract Pass Rate: `{report.aggregate_contract_pass_rate:.2%}` | Grounding Rate: `{report.aggregate_grounding_rate:.2%}` | Total Duration: `{report.total_duration_seconds:.2f}s`",
            "",
            "| Scenario | Category | Expected | Actual | Best Model | Score | Linear Baseline | Grounding | Duration | Gate |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for r in report.results:
            base_str = (
                f"{r.baseline_comparison.simple_linear_score:.4f}"
                if r.baseline_comparison.simple_linear_score is not None
                else "n/a"
            )
            score_str = f"{r.primary_metric_value:.4f} ({r.primary_metric_name})" if r.primary_metric_value is not None else "n/a"
            gate_str = "PASS" if r.quality_gate.passed else "FAIL"
            lines.append(
                f"| `{r.scenario_id}` | {r.category} | `{r.expected_decision}` | `{r.actual_decision}` | {r.best_model_name or 'n/a'} | {score_str} | {base_str} | {r.grounding.verified_claims}/{r.grounding.total_claims} | {r.total_duration_seconds:.2f}s | {gate_str} |"
            )
        if report.critical_failures:
            lines.extend(["", "## Gate Failures", *[f"- {f}" for f in report.critical_failures]])
        md_path.write_text("\n".join(lines), encoding="utf-8")
        return json_path, md_path


class _MultiPatch:
    """Helper context manager to nest multiple unittest.mock patchers cleanly."""

    def __init__(self, patchers: list[Any]):
        self._patchers = patchers

    def __enter__(self):
        for p in self._patchers:
            p.__enter__()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        for p in reversed(self._patchers):
            p.__exit__(exc_type, exc_val, exc_tb)
        return False
