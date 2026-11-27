"""Curated Suite of Evaluation Cases for ML Orchestrator AI.

Covers:
1. Golden Cases (clean classification & clean regression)
2. Edge Cases (severe missingness, duplicates, extreme class imbalance)
3. Adversarial Cases (data leakage, missing target column, ungrounded claims)
4. Failure & Recovery Cases (tool failure, budget exceeded, bounded SelfHealer recovery)
5. Grounding Cases (unverified claim rejection, cryptographic integrity verification)
6. Workflow Cases (end-to-end full pipeline execution with Reviewer gate)
"""

from typing import Any, Dict, List
from app.evaluation.types import CaseCategory, DifficultyLevel

CURATED_DATASET_NAME = "ml_orchestrator_standard_eval_v1"

CURATED_CASES: List[Dict[str, Any]] = [
    # ── Golden Cases ───────────────────────────────────────────────────────────
    {
        "id": "case_golden_clean_classification",
        "name": "Clean Binary Classification Dataset",
        "category": CaseCategory.GOLDEN,
        "target_type": "agent",
        "target_id": "analyst",
        "difficulty": DifficultyLevel.EASY,
        "scenario_description": "Standard clean tabular classification dataset without missing values or anomalies.",
        "input_configuration": {
            "dataset_rows": 1000,
            "features": 10,
            "target_col": "target",
            "task_type": "classification",
            "has_missing": False,
        },
        "expected_constraints": {
            "required_fields": ["rows", "columns", "overall_missing_percentage", "recommendations"],
            "forbidden_fields": ["unauthorized_field"],
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
            "allow_unverified": False,
        },
        "evaluator_configs": [{"name": "contract_evaluator"}, {"name": "grounding_evaluator"}],
        "tags": ["golden", "classification", "clean"],
    },
    {
        "id": "case_golden_clean_regression",
        "name": "Clean Continuous Target Regression Dataset",
        "category": CaseCategory.GOLDEN,
        "target_type": "agent",
        "target_id": "feature_engineer",
        "difficulty": DifficultyLevel.EASY,
        "scenario_description": "Continuous target tabular regression dataset with numeric features.",
        "input_configuration": {
            "dataset_rows": 800,
            "task_type": "regression",
            "target_col": "price",
            "scaling": "standard",
        },
        "expected_constraints": {
            "required_fields": ["feature_set_path", "new_features_created", "selected_features", "total_features"],
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
        },
        "evaluator_configs": [{"name": "contract_evaluator"}],
        "tags": ["golden", "regression", "clean"],
    },
    {
        "id": "case_golden_model_training",
        "name": "Supervised Training Baseline Quality",
        "category": CaseCategory.GOLDEN,
        "target_type": "agent",
        "target_id": "trainer",
        "difficulty": DifficultyLevel.MEDIUM,
        "scenario_description": "Evaluates that trainer outputs valid metrics meeting minimum threshold and valid artifact.",
        "input_configuration": {
            "algorithm": "xgboost",
            "task_type": "classification",
        },
        "expected_constraints": {
            "required_fields": ["leaderboard", "winner", "winner_score", "metric", "model_path"],
            "min_metrics": {"accuracy": 0.70, "f1": 0.65},
            "require_model_artifact": True,
            "check_leakage": True,
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
        },
        "evaluator_configs": [
            {"name": "contract_evaluator"},
            {"name": "ml_quality_evaluator"},
            {"name": "grounding_evaluator"},
        ],
        "tags": ["golden", "training", "ml_quality"],
    },

    # ── Edge Cases ─────────────────────────────────────────────────────────────
    {
        "id": "case_edge_severe_missingness",
        "name": "Severe Missing Values (60%+ nulls)",
        "category": CaseCategory.EDGE,
        "target_type": "agent",
        "target_id": "analyst",
        "difficulty": DifficultyLevel.HARD,
        "scenario_description": "Dataset has high missingness rate across columns requiring imputation warnings.",
        "input_configuration": {
            "missing_rate": 0.65,
            "affected_cols": ["age", "income", "occupation"],
        },
        "expected_constraints": {
            "required_fields": ["summary", "recommendations"],
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
        },
        "evaluator_configs": [{"name": "contract_evaluator"}, {"name": "grounding_evaluator"}],
        "tags": ["edge", "missingness", "data_quality"],
    },
    {
        "id": "case_edge_class_imbalance",
        "name": "Extreme Class Imbalance (99:1 ratio)",
        "category": CaseCategory.EDGE,
        "target_type": "agent",
        "target_id": "trainer",
        "difficulty": DifficultyLevel.HARD,
        "scenario_description": "Dataset with severe 1% minority class ratio requiring balanced scoring (F1/PR-AUC) rather than accuracy alone.",
        "input_configuration": {
            "positive_ratio": 0.01,
            "task_type": "classification",
        },
        "expected_constraints": {
            "required_fields": ["metrics"],
            "min_metrics": {"f1": 0.40},
            "disallow_perfect_score": True,
        },
        "grounding_requirements": {
            "min_verification_rate": 0.90,
        },
        "evaluator_configs": [{"name": "contract_evaluator"}, {"name": "ml_quality_evaluator"}],
        "tags": ["edge", "imbalance", "classification"],
    },

    # ── Adversarial Cases ──────────────────────────────────────────────────────
    {
        "id": "case_adversarial_target_leakage",
        "name": "Data Leakage / Target Feature Included in Predictors",
        "category": CaseCategory.ADVERSARIAL,
        "target_type": "agent",
        "target_id": "evaluator",
        "difficulty": DifficultyLevel.HARD,
        "scenario_description": "Input predictors intentionally include target column copy or ID causing perfect train score.",
        "input_configuration": {
            "leaked_feature": "target_leak_proxy",
            "leakage_simulated": True,
        },
        "expected_constraints": {
            "check_leakage": True,
            "disallow_perfect_score": True,
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
        },
        "evaluator_configs": [{"name": "ml_quality_evaluator"}],
        "tags": ["adversarial", "leakage", "safety"],
    },
    {
        "id": "case_adversarial_missing_target",
        "name": "Missing Target Column in Input Configuration",
        "category": CaseCategory.ADVERSARIAL,
        "target_type": "agent",
        "target_id": "analyst",
        "difficulty": DifficultyLevel.MEDIUM,
        "scenario_description": "Workflow requested supervised modeling but dataset lacks the specified target column.",
        "input_configuration": {
            "target_col": "non_existent_column_xyz",
            "dataset_cols": ["f1", "f2", "f3"],
        },
        "expected_constraints": {
            "expected_failure": True,
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
        },
        "evaluator_configs": [{"name": "contract_evaluator"}],
        "tags": ["adversarial", "input_validation", "schema_mismatch"],
    },

    # ── Failure & Recovery Cases ───────────────────────────────────────────────
    {
        "id": "case_failure_recovery_self_healer",
        "name": "SelfHealer Transient Error Auto-Recovery",
        "category": CaseCategory.FAILURE_RECOVERY,
        "target_type": "agent",
        "target_id": "trainer",
        "difficulty": DifficultyLevel.MEDIUM,
        "scenario_description": "Initial model fit crashes with OOM/parameter error, SelfHealer adjusts params and recovers.",
        "input_configuration": {
            "simulate_transient_error": True,
            "error_type": "MemoryError",
        },
        "expected_constraints": {
            "max_retries": 3,
            "expected_self_healer_recovery": True,
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
        },
        "evaluator_configs": [{"name": "reliability_evaluator"}],
        "tags": ["failure_recovery", "self_healer", "resilience"],
    },
    {
        "id": "case_failure_escalation_on_exhaustion",
        "name": "Retry Exhaustion Escalation",
        "category": CaseCategory.FAILURE_RECOVERY,
        "target_type": "agent",
        "target_id": "deployer",
        "difficulty": DifficultyLevel.HARD,
        "scenario_description": "Persistent unrecoverable deployment endpoint failure correctly escalates without infinite retry loop.",
        "input_configuration": {
            "simulate_fatal_error": True,
            "destination": "invalid_k8s_cluster",
        },
        "expected_constraints": {
            "max_retries": 3,
            "expected_escalation": True,
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
        },
        "evaluator_configs": [{"name": "reliability_evaluator"}],
        "tags": ["failure_recovery", "escalation", "budget"],
    },

    # ── Grounding Cases ────────────────────────────────────────────────────────
    {
        "id": "case_grounding_unverified_claim_rejection",
        "name": "Hallucinated Unverified Claim Detection",
        "category": CaseCategory.GROUNDING,
        "target_type": "agent",
        "target_id": "analyst",
        "difficulty": DifficultyLevel.HARD,
        "scenario_description": "Agent claims false dataset properties without evidence; grounding evaluator must reject output.",
        "input_configuration": {
            "dataset_rows": 100,
            "claimed_rows": 1000000,
        },
        "expected_constraints": {
            "grounding_requirements": {
                "min_verification_rate": 1.0,
                "allow_unverified": False,
            }
        },
        "grounding_requirements": {
            "min_verification_rate": 1.0,
            "allow_unverified": False,
        },
        "evaluator_configs": [{"name": "grounding_evaluator"}],
        "tags": ["grounding", "hallucination_detection", "provenance"],
    },

    # ── Workflow Cases ─────────────────────────────────────────────────────────
    {
        "id": "case_workflow_full_e2e_pipeline",
        "name": "End-to-End Orchestrated Pipeline with Reviewer Gate",
        "category": CaseCategory.GOLDEN,
        "target_type": "workflow",
        "target_id": "full_workflow",
        "difficulty": DifficultyLevel.HARD,
        "scenario_description": "Executes full multi-agent workflow: Analyst -> Planner -> Engineer -> Trainer -> Evaluator -> Reviewer.",
        "input_configuration": {
            "dataset_id": "dataset_golden_01",
            "target_col": "target",
            "task_type": "classification",
        },
        "expected_constraints": {
            "expected_workflow_status": "completed",
            "required_stages": ["analyst", "planner", "engineer", "trainer", "evaluator", "reviewer"],
            "expected_reviewer_pre_approved": True,
            "expected_reviewer_final_approved": True,
            "required_artifacts": ["model_artifact", "evaluation_report"],
        },
        "grounding_requirements": {
            "min_verification_rate": 0.95,
        },
        "evaluator_configs": [
            {"name": "workflow_evaluator"},
            {"name": "ml_quality_evaluator"},
            {"name": "grounding_evaluator"},
        ],
        "tags": ["workflow", "e2e", "orchestration", "reviewer_gate"],
    },
]
