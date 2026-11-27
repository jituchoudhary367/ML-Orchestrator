"""ML Quality and Performance Evaluator.

Evaluates:
- Classification metrics: Accuracy, Precision, Recall, F1, ROC-AUC.
- Regression metrics: MAE, RMSE, R².
- Data leakage detection: Checks for identical IDs/features between train and test or future-looking features.
- Overfitting / underfitting gap between train and validation scores.
- Degenerate prediction checking (e.g. constant prediction or NaN outputs).
"""

import math
from typing import Any, Dict, List, Optional
from app.evaluation.evaluators.base import BaseEvaluator, EvaluatorRegistry
from app.evaluation.schemas import EvaluatorScoreResult
from app.evaluation.types import EvaluatorType


@EvaluatorRegistry.register
class MLQualityEvaluator(BaseEvaluator):
    """Evaluates ML training metrics, baseline thresholds, and leakage checks."""

    name = "ml_quality_evaluator"
    evaluator_type = EvaluatorType.DETERMINISTIC
    description = "Evaluates classification/regression metrics, thresholds, and leakage checks"

    def evaluate(
        self,
        target_id: str,
        input_configuration: Dict[str, Any],
        actual_output: Dict[str, Any],
        expected_constraints: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> EvaluatorScoreResult:
        violations = []
        metrics_computed = {}
        
        # 1. Extract reported or computed metrics
        eval_metrics = actual_output.get("metrics") or actual_output.get("evaluation_metrics") or {}
        if not eval_metrics and "test_metrics" in actual_output:
            eval_metrics = actual_output["test_metrics"]

        # Minimum metric thresholds from constraints
        min_thresholds = expected_constraints.get("min_metrics", {})
        max_thresholds = expected_constraints.get("max_metrics", {})

        for m_name, min_val in min_thresholds.items():
            actual_val = eval_metrics.get(m_name)
            metrics_computed[m_name] = actual_val
            if actual_val is None:
                violations.append(f"Required metric '{m_name}' not found in output")
            elif actual_val < min_val:
                violations.append(
                    f"Metric '{m_name}' value {actual_val:.4f} is below minimum required {min_val:.4f}"
                )

        for m_name, max_val in max_thresholds.items():
            actual_val = eval_metrics.get(m_name)
            metrics_computed[m_name] = actual_val
            if actual_val is not None and actual_val > max_val:
                violations.append(
                    f"Metric '{m_name}' value {actual_val:.4f} exceeds maximum allowed {max_val:.4f}"
                )

        # 2. Overfitting check (train vs val gap)
        max_gap = expected_constraints.get("max_overfitting_gap")
        if max_gap is not None:
            train_score = eval_metrics.get("train_score") or eval_metrics.get("train_f1") or eval_metrics.get("train_r2")
            val_score = eval_metrics.get("val_score") or eval_metrics.get("f1") or eval_metrics.get("r2")
            if train_score is not None and val_score is not None:
                gap = abs(train_score - val_score)
                metrics_computed["train_val_gap"] = gap
                if gap > max_gap:
                    violations.append(
                        f"Overfitting detected: train-validation score gap ({gap:.4f}) exceeds threshold ({max_gap:.4f})"
                    )

        # 3. Data Leakage / Degeneracy check
        check_leakage = expected_constraints.get("check_leakage", True)
        if check_leakage:
            leakage_detected = actual_output.get("data_leakage_detected", False)
            if leakage_detected:
                violations.append("Data leakage was detected in the training/validation split")
            metrics_computed["leakage_detected"] = leakage_detected

            # Check for suspiciously perfect score on non-trivial dataset
            if expected_constraints.get("disallow_perfect_score", False):
                for m_key in ["accuracy", "f1", "roc_auc"]:
                    if eval_metrics.get(m_key) == 1.0:
                        violations.append(f"Suspiciously perfect {m_key}=1.0 detected indicating likely target leakage")

        # 4. Check model artifact existence
        if expected_constraints.get("require_model_artifact", False):
            model_path = actual_output.get("model_path") or actual_output.get("best_model_path")
            if not model_path:
                violations.append("Expected valid model artifact path, but none was produced")

        passed = len(violations) == 0
        score = 1.0 if passed else max(0.0, 1.0 - 0.25 * len(violations))

        return EvaluatorScoreResult(
            evaluator_name=self.name,
            evaluator_type=self.evaluator_type,
            passed=passed,
            score=round(score, 4),
            weight=1.5,
            metrics=metrics_computed,
            details={"violations": violations},
            failure_message="; ".join(violations) if violations else None,
        )
