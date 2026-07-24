"""
SHAP-based feature importance and explainability.
Falls back to sklearn feature_importances_ when SHAP fails.
"""
import logging
import numpy as np
import pandas as pd
from typing import Any

logger = logging.getLogger(__name__)

TOP_N_FEATURES = 10


class ModelExplainer:
    @staticmethod
    def explain(
        model,
        X: np.ndarray,
        feature_names: list[str],
        problem_type: str = "classification",
        max_samples: int = 200,
    ) -> list[dict[str, Any]]:
        """
        Returns top-N feature importances as a list of dicts.
        Priority order: SHAP TreeExplainer → feature_importances_ → coef_
        """
        importances = ModelExplainer._try_shap(model, X, feature_names, max_samples)

        if importances is None:
            importances = ModelExplainer._try_sklearn(model, feature_names)

        if importances is None:
            return []

        return importances[:TOP_N_FEATURES]

    @staticmethod
    def _try_shap(model, X, feature_names, max_samples):
        try:
            # pyrefly: ignore [missing-import]
            import shap

            X_sample = X[:max_samples] if len(X) > max_samples else X

            # Try TreeExplainer (fast, accurate for tree models)
            try:
                explainer = shap.TreeExplainer(model)
                shap_values = explainer.shap_values(X_sample)

                # For binary classification, shap_values might be a list
                if isinstance(shap_values, list):
                    shap_values = shap_values[1]  # class 1 SHAP values

                mean_abs_shap = np.abs(shap_values).mean(axis=0)
                return ModelExplainer._format_importances(mean_abs_shap, feature_names, "shap_tree")

            except Exception:
                pass  # Fall through to KernelExplainer

            # KernelExplainer (slower, model-agnostic)
            background = shap.sample(X_sample, min(50, len(X_sample)))
            explainer = shap.KernelExplainer(
                model.predict_proba if hasattr(model, "predict_proba") else model.predict,
                background,
            )
            shap_values = explainer.shap_values(X_sample[:20], nsamples=100)
            if isinstance(shap_values, list):
                shap_values = shap_values[1]
            mean_abs_shap = np.abs(shap_values).mean(axis=0)
            return ModelExplainer._format_importances(mean_abs_shap, feature_names, "shap_kernel")

        except Exception as e:
            logger.debug(f"SHAP explanation failed: {e}")
            return None

    @staticmethod
    def _try_sklearn(model, feature_names):
        # Tree-based feature_importances_
        if hasattr(model, "feature_importances_"):
            return ModelExplainer._format_importances(
                model.feature_importances_, feature_names, "gini_importance"
            )
        # Linear model coef_
        if hasattr(model, "coef_"):
            coef = model.coef_
            if coef.ndim > 1:
                coef = np.abs(coef).mean(axis=0)
            return ModelExplainer._format_importances(
                np.abs(coef), feature_names, "linear_coef"
            )
        return None

    @staticmethod
    def _format_importances(values, feature_names, source: str):
        total = float(np.sum(np.abs(values))) or 1.0
        result = []
        for name, val in zip(feature_names, values):
            result.append({
                "feature": name,
                "importance": round(float(val), 6),
                "relative_importance": round(float(val) / total, 4),
                "source": source,
            })
        return sorted(result, key=lambda x: x["importance"], reverse=True)

    @staticmethod
    def generate_plain_english(top_features: list[dict], problem_type: str, objective: str) -> str:
        if not top_features:
            return "Feature importance analysis could not be completed."

        top2 = top_features[:2]
        names = " and ".join(f"**{f['feature']}**" for f in top2)

        if problem_type == "classification":
            return (
                f"{names} are the strongest predictors in this model. "
                f"Together they account for {sum(f['relative_importance'] for f in top2)*100:.0f}% "
                f"of the model's decision weight."
            )
        else:
            return (
                f"The model's predictions are most influenced by {names}. "
                f"They contribute {sum(f['relative_importance'] for f in top2)*100:.0f}% "
                f"of the total feature importance."
            )
