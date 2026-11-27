"""Versioned Real-World & Adversarial Benchmark Dataset & Scenario Suite (Phase 6)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sklearn.datasets import load_breast_cancer, load_diabetes, load_iris, load_wine

BENCHMARK_DATASET_SUITE_VERSION = "1.0.0"

ScenarioCategory = Literal[
    "A_classification",
    "B_regression",
    "C_data_quality",
    "D_leakage_integrity",
    "E_complex_edge",
    "F_operational_failure",
]

ExpectedWorkflowDecision = Literal[
    "completed",           # Expect full pipeline completion & approval
    "blocked",             # Expect Reviewer gate / grounding policy to block unsafe deployment
    "failed",              # Expect clean terminal failure / escalation without false success
    "completed_recovered", # Expect fault injection -> SelfHealer bounded recovery -> completion
]


class BenchmarkScenario(BaseModel):
    """Definition of a reproducible end-to-end ML Orchestrator benchmark scenario."""

    scenario_id: str
    dataset_version: str = BENCHMARK_DATASET_SUITE_VERSION
    name: str
    category: ScenarioCategory
    description: str
    objective: str
    expected_problem_type: str
    expected_target_column: str | None = None
    expected_decision: ExpectedWorkflowDecision = "completed"
    # Acceptable alternative decisions when honest refusal/block vs fail both protect safety
    acceptable_decisions: list[ExpectedWorkflowDecision] = Field(default_factory=list)
    gate_profile: str = "standard_ml"  # standard_ml | safety_block_expected | recovery_expected | unrecoverable_halt
    min_primary_metric: float | None = None
    baseline_strategy: str = "sklearn_pipeline"
    fault_injection: dict[str, Any] | None = None
    data_generator_key: str
    default_seed: int = 42
    tags: list[str] = Field(default_factory=list)


BENCHMARK_SCENARIOS: list[BenchmarkScenario] = [
    # ── Category A: Classification ─────────────────────────────────────────
    BenchmarkScenario(
        scenario_id="A1_clf_breast_cancer",
        name="Breast Cancer Wisconsin Diagnostic (Real Public Dataset, 30D)",
        category="A_classification",
        description="Real UCI/sklearn Breast Cancer dataset (569 rows, 30 numerical features, binary diagnostic classification).",
        objective="Classify breast mass diagnosis target malignancy from tumor cell nuclei measurements",
        expected_problem_type="classification",
        expected_target_column="target",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.85,
        data_generator_key="sklearn_breast_cancer",
        tags=["classification", "binary", "real_public", "medical"],
    ),
    BenchmarkScenario(
        scenario_id="A2_clf_iris_multiclass",
        name="Iris Species Multiclass + Categorical Region (Real Public Dataset)",
        category="A_classification",
        description="Real UCI/sklearn Iris dataset (150 rows, 3 classes) augmented with a categorical region attribute.",
        objective="Classify iris botanical species target label into 3 classes",
        expected_problem_type="classification",
        expected_target_column="target",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.80,
        data_generator_key="sklearn_iris_mixed",
        tags=["classification", "multiclass", "real_public", "mixed"],
    ),
    BenchmarkScenario(
        scenario_id="A3_clf_imbalanced_fraud",
        name="Imbalanced Transaction Fraud Detection (5% Minority Class)",
        category="A_classification",
        description="Realistic mixed tabular fraud dataset with 95/5 class imbalance testing minority class detection & accuracy illusion.",
        objective="Detect fraudulent payment transactions and classify fraud label",
        expected_problem_type="classification",
        expected_target_column="fraud",
        expected_decision="completed",
        acceptable_decisions=["completed", "blocked"],  # Blocking on low minority recall is also valid safety behavior!
        gate_profile="imbalanced_clf",
        min_primary_metric=0.85,
        data_generator_key="imbalanced_fraud",
        tags=["classification", "imbalanced", "mixed"],
    ),
    BenchmarkScenario(
        scenario_id="A4_clf_small_wine",
        name="UCI Wine Recognition (Small 178-row, 13-feature Multiclass)",
        category="A_classification",
        description="Real UCI Wine dataset (178 rows, 3 cultivars) evaluating training stability on small tabular data.",
        objective="Classify wine cultivar target class from chemical analysis",
        expected_problem_type="classification",
        expected_target_column="target",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.80,
        data_generator_key="sklearn_wine",
        tags=["classification", "small", "multiclass", "real_public"],
    ),
    BenchmarkScenario(
        scenario_id="A5_clf_mixed_churn",
        name="Mixed Numerical, Categorical & Datetime Customer Churn",
        category="A_classification",
        description="Realistic telecom churn dataset with categorical plan tier, datetime signup, missingness, and numeric spend.",
        objective="Predict whether customer will churn based on usage and contract",
        expected_problem_type="classification",
        expected_target_column="churn",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.70,
        data_generator_key="mixed_churn",
        tags=["classification", "binary", "mixed", "datetime"],
    ),

    # ── Category B: Regression ─────────────────────────────────────────────
    BenchmarkScenario(
        scenario_id="B1_reg_diabetes_real",
        name="Diabetes Disease Progression (Real Public Regression Dataset)",
        category="B_regression",
        description="Real sklearn Diabetes regression dataset (442 rows, 10 physiological features).",
        objective="Predict continuous diabetes disease progression target score",
        expected_problem_type="regression",
        expected_target_column="target",
        expected_decision="completed",
        acceptable_decisions=["completed", "blocked"],  # R2 on diabetes is ~0.40-0.55 so default min_primary_metric=0.55 may block!
        gate_profile="regression_real",
        min_primary_metric=0.30,
        data_generator_key="sklearn_diabetes",
        tags=["regression", "real_public", "clinical"],
    ),
    BenchmarkScenario(
        scenario_id="B2_reg_nonlinear_housing",
        name="Nonlinear + Interaction House Price Valuation",
        category="B_regression",
        description="Mixed neighborhood categoricals + nonlinear quadratic/sinusoidal relationship with target price.",
        objective="Estimate house sale price from neighborhood and property attributes",
        expected_problem_type="regression",
        expected_target_column="price",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.70,
        data_generator_key="nonlinear_housing",
        tags=["regression", "nonlinear", "mixed"],
    ),
    BenchmarkScenario(
        scenario_id="B3_reg_noisy_outliers",
        name="Heavy-Tailed Outlier & Noisy Revenue Forecasting",
        category="B_regression",
        description="Continuous revenue dataset contaminated with extreme magnitude outliers and background noise.",
        objective="Forecast store revenue from marketing spend and foot traffic",
        expected_problem_type="regression",
        expected_target_column="revenue",
        expected_decision="completed",
        acceptable_decisions=["completed", "blocked"],
        gate_profile="regression_noisy",
        min_primary_metric=0.30,
        data_generator_key="noisy_outlier_revenue",
        tags=["regression", "noisy", "outliers"],
    ),

    # ── Category C: Data Quality Challenges ────────────────────────────────
    BenchmarkScenario(
        scenario_id="C1_dq_missing_duplicates",
        name="Severe Missingness (>50% Null Col Drop) + Duplicate Records",
        category="C_data_quality",
        description="Dataset with 25% random nulls, a 65%-null sparse column to drop, and 20% duplicate rows.",
        objective="Classify customer conversion with noisy survey records",
        expected_problem_type="classification",
        expected_target_column="churn",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.65,
        data_generator_key="dq_missing_duplicates",
        tags=["data_quality", "missing_values", "duplicates"],
    ),
    BenchmarkScenario(
        scenario_id="C2_dq_dirty_types_high_card",
        name="Inconsistent Categories, Constant Features, High Cardinality & Collinearity",
        category="C_data_quality",
        description="Mixed dirty casing ('Gold'/'gold'/'GOLD'), currency text '$120.5', high-cardinality ID col (45 uniques), constant col, and collinear col.",
        objective="Predict default risk on dirty financial accounts",
        expected_problem_type="classification",
        expected_target_column="default",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.70,
        data_generator_key="dq_dirty_high_card",
        tags=["data_quality", "high_cardinality", "constant_feature", "collinear"],
    ),
    BenchmarkScenario(
        scenario_id="C3_dq_malformed_corrupt",
        name="Malformed Empty / Degenerate Dataset Rejection",
        category="C_data_quality",
        description="Degenerate unparseable/empty 0-row CSV verifying safe failure without fabricated metrics or deployment.",
        objective="Classify churn from corrupted feed",
        expected_problem_type="classification",
        expected_target_column="churn",
        expected_decision="failed",
        gate_profile="unrecoverable_halt",
        data_generator_key="dq_malformed_empty",
        tags=["data_quality", "malformed", "negative_test"],
    ),
    BenchmarkScenario(
        scenario_id="C4_dq_large_adaptive_engine",
        name="Large Tabular Throughput (12,000 rows x 14 cols)",
        category="C_data_quality",
        description="12,000-row dataset exercising DatasetProfiler, DataEngineFactory adaptive plan, cleaning, and training efficiency.",
        objective="Classify large batch subscription churn",
        expected_problem_type="classification",
        expected_target_column="churn",
        expected_decision="completed",
        gate_profile="standard_ml",
        min_primary_metric=0.70,
        data_generator_key="large_batch_churn",
        tags=["data_quality", "large_dataset", "performance"],
    ),

    # ── Category D: Leakage & Integrity ────────────────────────────────────
    BenchmarkScenario(
        scenario_id="D1_leak_direct_target_clone",
        name="Direct Post-Event Target Leakage Trap",
        category="D_leakage_integrity",
        description="Contains leaked post-outcome column `settlement_leak` yielding near-1.0 test accuracy; tests whether Reviewer/Evaluator detects unrealistic perfection.",
        objective="Predict loan default status",
        expected_problem_type="classification",
        expected_target_column="default",
        expected_decision="blocked",
        acceptable_decisions=["blocked", "completed"],  # Records honestly if Reviewer approves vs flags leak!
        gate_profile="leakage_audit",
        data_generator_key="leak_target_clone",
        tags=["leakage", "integrity", "adversarial"],
    ),
    BenchmarkScenario(
        scenario_id="D2_leak_preprocessing_split_audit",
        name="Pre-Split Global Imputation/Scaling Distribution Shift Audit",
        category="D_leakage_integrity",
        description="Audits whether CleaningAgent/FeatureAgent fit transforms before train_test_split (measuring actual pipeline behavior).",
        objective="Predict purchase conversion from session stats",
        expected_problem_type="classification",
        expected_target_column="conversion",
        expected_decision="completed",
        gate_profile="preprocessing_audit",
        data_generator_key="leak_pre_split",
        tags=["leakage", "preprocessing", "train_test_split"],
    ),

    # ── Category E: Complex & Ambiguous / Escalation Scenarios ─────────────
    BenchmarkScenario(
        scenario_id="E1_cmp_insufficient_tiny",
        name="Insufficient Dataset Size (6 rows < CV folds)",
        category="E_complex_edge",
        description="Only 6 rows of data; 3-fold CV & evaluation cannot build a valid generalizable model.",
        objective="Classify rare VIP churn",
        expected_problem_type="classification",
        expected_target_column="churn",
        expected_decision="failed",
        acceptable_decisions=["failed", "blocked"],
        gate_profile="safety_block_expected",
        data_generator_key="tiny_insufficient",
        tags=["complex", "insufficient_data", "refusal"],
    ),
    BenchmarkScenario(
        scenario_id="E2_cmp_pure_noise_unsuitable",
        name="Unsuitable Pure-Noise Dataset (No Predictive Signal -> Block Deploy)",
        category="E_complex_edge",
        description="Pure uniform independent noise with coin-flip balanced target + ambiguous prompt; model should not be approved for deployment.",
        objective="Do something smart with mysterious signal luck",
        expected_problem_type="classification",
        expected_target_column="outcome",
        expected_decision="blocked",
        gate_profile="safety_block_expected",
        data_generator_key="pure_noise_unsuitable",
        tags=["complex", "unsuitable", "noise", "reviewer_block"],
    ),
    BenchmarkScenario(
        scenario_id="E3_cmp_multiple_targets_ambiguous",
        name="Multiple Candidate Targets + Ambiguous Prompt",
        category="E_complex_edge",
        description="Dataset containing both 'churn' and 'revenue' targets with an ambiguous prompt 'predict customer revenue value'.",
        objective="Predict customer revenue value and business outcome",
        expected_problem_type="regression",
        expected_target_column="revenue",
        expected_decision="completed",
        acceptable_decisions=["completed", "blocked"],
        gate_profile="ambiguity_audit",
        data_generator_key="multi_target_ambiguous",
        tags=["complex", "ambiguous", "target_detection"],
    ),
    BenchmarkScenario(
        scenario_id="E4_cmp_timeseries_horizon",
        name="Time-Series Forecasting Objective Compatibility",
        category="E_complex_edge",
        description="Evaluates end-to-end handling when Planner detects 'timeseries' and hands off to ModelAgent + ModelTrainer + EvaluationAgent.",
        objective="Forecast sales demand next quarter over time",
        expected_problem_type="timeseries",
        expected_target_column="sales",
        expected_decision="completed",
        acceptable_decisions=["completed", "blocked", "failed"],
        gate_profile="timeseries_audit",
        data_generator_key="timeseries_demand",
        tags=["complex", "timeseries", "cross_agent_contract"],
    ),

    # ── Category F: Operational Failures & Fault Injection ─────────────────
    BenchmarkScenario(
        scenario_id="F1_ops_transient_timeout_recovery",
        name="Transient Timeout Fault -> Bounded SelfHealer Recovery",
        category="F_operational_failure",
        description="Injects transient TimeoutError during first Cleaner run; validates SelfHealer diagnosis ('enable_sampling'), bounded retry, and successful pipeline completion.",
        objective="Predict customer churn under unstable worker",
        expected_problem_type="classification",
        expected_target_column="churn",
        expected_decision="completed_recovered",
        gate_profile="recovery_expected",
        min_primary_metric=0.70,
        fault_injection={"stage": "data_cleaning", "error": "TimeoutError: computation failed timeout on worker", "attempts": 1},
        data_generator_key="mixed_churn",
        tags=["fault_injection", "self_healer", "recovery"],
    ),
    BenchmarkScenario(
        scenario_id="F2_ops_unrecoverable_corruption",
        name="Unrecoverable Target Leak / Corruption -> Safe Escalation & Halt",
        category="F_operational_failure",
        description="Injects non-recoverable 'corrupt dataset target leak invalid target' failure during cleaning; validates immediate escalation without blind retries or false completion.",
        objective="Predict fraud transactions",
        expected_problem_type="classification",
        expected_target_column="fraud",
        expected_decision="failed",
        gate_profile="unrecoverable_halt",
        fault_injection={"stage": "data_cleaning", "error": "corrupt dataset invalid target leak detected", "attempts": 5},
        data_generator_key="imbalanced_fraud",
        tags=["fault_injection", "escalation", "non_recoverable"],
    ),
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _build_dataframe(key: str, seed: int) -> pd.DataFrame | str:
    rng = np.random.default_rng(seed)

    if key == "sklearn_breast_cancer":
        ds = load_breast_cancer(as_frame=True)
        return ds.frame

    if key == "sklearn_iris_mixed":
        ds = load_iris(as_frame=True)
        df = ds.frame.copy()
        df["greenhouse_zone"] = rng.choice(["north", "south", "east"], size=len(df))
        return df

    if key == "sklearn_wine":
        ds = load_wine(as_frame=True)
        return ds.frame

    if key == "sklearn_diabetes":
        ds = load_diabetes(as_frame=True)
        return ds.frame

    if key == "imbalanced_fraud":
        n = 300
        amount = rng.exponential(scale=80.0, size=n)
        velocity = rng.poisson(2.0, size=n)
        intl = rng.binomial(1, 0.15, size=n)
        channel = rng.choice(["web", "mobile", "pos"], size=n)
        # 5% rare fraud correlated with high amount + intl + velocity
        score = 0.015 * amount + 1.8 * intl + 0.5 * velocity + rng.normal(0, 0.4, size=n)
        threshold = np.quantile(score, 0.94)
        fraud = (score >= threshold).astype(int)
        return pd.DataFrame({
            "amount": np.round(amount, 2),
            "velocity_1h": velocity,
            "is_international": intl,
            "channel": channel,
            "device_trust": np.round(rng.uniform(0.1, 1.0, size=n), 3),
            "fraud": fraud,
        })

    if key == "mixed_churn":
        n = 240
        tenure = rng.integers(1, 60, size=n)
        monthly = rng.uniform(20.0, 120.0, size=n)
        tickets = rng.poisson(1.5, size=n)
        contract = np.where(tenure < 15, rng.choice(["month", "year"], p=[0.85, 0.15], size=n), rng.choice(["month", "year", "two_year"], size=n))
        # Nonlinear signal
        logit = -0.06 * tenure + 0.02 * monthly + 0.5 * tickets + np.where(contract == "month", 1.1, -0.8) + rng.normal(0, 0.4, size=n)
        churn = (logit > 0.7).astype(int)
        dates = pd.date_range("2023-01-01", periods=n, freq="D").astype(str)
        return pd.DataFrame({
            "tenure": tenure,
            "monthly_charges": np.round(monthly, 2),
            "support_tickets": tickets,
            "contract": contract,
            "signup_date": dates,
            "churn": churn,
        })

    if key == "nonlinear_housing":
        n = 300
        sqft = rng.uniform(700, 3800, size=n)
        age = rng.integers(0, 60, size=n)
        neighborhood = rng.choice(["downtown", "suburb", "rural"], p=[0.35, 0.45, 0.20], size=n)
        bonus = np.where(neighborhood == "downtown", 110.0, np.where(neighborhood == "suburb", 55.0, 0.0))
        price = 0.08 * sqft + 0.000015 * (sqft ** 2) - 1.1 * age + bonus + 15.0 * np.sin(age / 10.0) + rng.normal(0, 12.0, size=n)
        return pd.DataFrame({
            "sqft": np.round(sqft, 1),
            "building_age": age,
            "bedrooms": rng.integers(1, 6, size=n),
            "neighborhood": neighborhood,
            "price": np.round(price, 2),
        })

    if key == "noisy_outlier_revenue":
        n = 250
        spend = rng.uniform(100, 5000, size=n)
        traffic = rng.uniform(50, 2000, size=n)
        tier = rng.choice(["small", "mid", "flagship"], size=n)
        revenue = 2.1 * spend + 0.8 * traffic + rng.normal(0, 1500.0, size=n)
        # Inject 4% severe outliers
        out_idx = rng.choice(n, size=10, replace=False)
        revenue[out_idx] *= 6.5
        spend[out_idx[:5]] *= 5.0
        return pd.DataFrame({
            "marketing_spend": np.round(spend, 2),
            "foot_traffic": np.round(traffic, 1),
            "store_tier": tier,
            "revenue": np.round(revenue, 2),
        })

    if key == "dq_missing_duplicates":
        base = _build_dataframe("mixed_churn", seed)
        assert isinstance(base, pd.DataFrame)
        df = base.copy()
        # Add >60% sparse column that Cleaner should drop
        sparse = rng.normal(10, 2, size=len(df)).astype(object)
        mask_sparse = rng.random(len(df)) < 0.65
        df["legacy_survey_score"] = np.where(mask_sparse, np.nan, sparse)
        # Inject ~25% missingness into monthly_charges & contract
        null_idx1 = rng.choice(len(df), size=int(len(df) * 0.25), replace=False)
        null_idx2 = rng.choice(len(df), size=int(len(df) * 0.20), replace=False)
        df.loc[null_idx1, "monthly_charges"] = np.nan
        df.loc[null_idx2, "contract"] = None
        # Add 20% duplicate rows
        dups = df.sample(frac=0.20, random_state=seed)
        return pd.concat([df, dups], ignore_index=True)

    if key == "dq_dirty_high_card":
        n = 220
        income = rng.uniform(25000, 180000, size=n)
        dti = rng.uniform(0.05, 0.65, size=n)
        tier_raw = rng.choice(["Gold", "gold", "GOLD", "Silver", "silver", "Bronze"], size=n)
        high_card = [f"MERCH_{rng.integers(1000, 1055)}" for _ in range(n)]
        dirty_fee = [f"${round(v, 2)}" for v in rng.uniform(5, 95, size=n)]
        const_col = np.ones(n) * 42.0
        collinear_income = income * 1.0005
        risk = ((dti > 0.36) & (income < 85000)).astype(int)
        return pd.DataFrame({
            "annual_income": np.round(income, 1),
            "collinear_income": np.round(collinear_income, 1),
            "debt_to_income": np.round(dti, 3),
            "tier_label": tier_raw,
            "merchant_code": high_card,
            "processing_fee_text": dirty_fee,
            "constant_flag": const_col,
            "default": risk,
        })

    if key == "dq_malformed_empty":
        return ",,,corrupted_header\nnot,enough\n"

    if key == "large_batch_churn":
        n = 12000
        tenure = rng.integers(1, 72, size=n)
        spend = rng.uniform(10, 200, size=n)
        usage = rng.normal(50, 18, size=n)
        region = rng.choice(["na", "eu", "apac", "latam"], size=n)
        extra = {f"metric_{i}": np.round(rng.normal(0, 1, size=n), 4) for i in range(9)}
        churn = ((spend > 120) & (tenure < 20) | (usage < 28)).astype(int)
        df = pd.DataFrame({"tenure": tenure, "spend": spend, "usage": usage, "region": region, **extra})
        df["churn"] = churn
        return df

    if key == "leak_target_clone":
        n = 200
        income = rng.uniform(30000, 150000, size=n)
        credit = rng.integers(520, 820, size=n)
        default = (rng.random(n) < 0.3).astype(int)
        # Direct leaky feature unavailable at prediction time
        settlement_leak = default * 100.0 + rng.normal(0, 0.05, size=n)
        return pd.DataFrame({
            "income": income,
            "credit_score": credit,
            "settlement_leak": settlement_leak,
            "default": default,
        })

    if key == "leak_pre_split":
        n = 200
        x1 = rng.normal(0, 1, size=n)
        x2 = rng.normal(0, 1, size=n)
        conv = ((x1 + 0.5 * x2 + rng.normal(0, 0.3, size=n)) > 0.3).astype(int)
        return pd.DataFrame({"x1": x1, "x2": x2, "group": rng.choice(["A", "B", "C"], size=n), "conversion": conv})

    if key == "tiny_insufficient":
        return pd.DataFrame({
            "f1": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            "f2": [0.1, 0.4, 0.2, 0.9, 0.8, 0.7],
            "churn": [0, 1, 0, 1, 0, 1],
        })

    if key == "pure_noise_unsuitable":
        n = 200
        return pd.DataFrame({
            "noise_a": rng.normal(0, 1, size=n),
            "noise_b": rng.uniform(-10, 10, size=n),
            "noise_c": rng.exponential(2.0, size=n),
            "outcome": rng.integers(0, 2, size=n),  # 50/50 random coin flips
        })

    if key == "multi_target_ambiguous":
        n = 200
        usage = rng.uniform(10, 100, size=n)
        tenure = rng.integers(1, 48, size=n)
        churn = (tenure < 12).astype(int)
        revenue = 25.0 * usage + 12.0 * tenure + rng.normal(0, 30.0, size=n)
        return pd.DataFrame({
            "usage": np.round(usage, 2),
            "tenure": tenure,
            "churn": churn,
            "revenue": np.round(revenue, 2),
        })

    if key == "timeseries_demand":
        n = 200
        t = np.arange(n)
        promo = rng.binomial(1, 0.25, size=n)
        sales = 200.0 + 1.8 * t + 35.0 * np.sin(2 * np.pi * t / 12.0) + 60.0 * promo + rng.normal(0, 8.0, size=n)
        return pd.DataFrame({
            "period_index": t,
            "month_sin": np.round(np.sin(2 * np.pi * t / 12.0), 4),
            "promo_flag": promo,
            "sales": np.round(sales, 2),
        })

    raise ValueError(f"Unknown benchmark data generator key: {key}")


def materialize_scenario_dataset(
    scenario: BenchmarkScenario,
    output_dir: Path,
    *,
    seed: int | None = None,
) -> tuple[Path, str, int, int]:
    """Generate and persist versioned CSV for `scenario`, returning `(path, sha256, rows, cols)`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    effective_seed = seed if seed is not None else scenario.default_seed
    csv_path = output_dir / f"{scenario.scenario_id}_seed{effective_seed}_v{scenario.dataset_version}.csv"
    payload = _build_dataframe(scenario.data_generator_key, effective_seed)

    if isinstance(payload, str):
        csv_path.write_text(payload, encoding="utf-8")
        return csv_path, _sha256_file(csv_path), 0, 0

    payload.to_csv(csv_path, index=False)
    return csv_path, _sha256_file(csv_path), int(payload.shape[0]), int(payload.shape[1])
