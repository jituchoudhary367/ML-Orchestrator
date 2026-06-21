"""
Model Selection Agent (Stage 6)
- Detects/confirms problem type from objective + target column
- Proposes candidate models based on problem type + dataset size
- Returns ordered list with rationale
"""
import logging
import pandas as pd

from app.orchestrator.state import MLState

logger = logging.getLogger(__name__)

# Candidate catalog with rationale strings
CLASSIFICATION_CANDIDATES = [
    {
        "name": "LogisticRegression",
        "rationale": "Fast, interpretable baseline for binary/multiclass classification.",
        "suitable_size": "any",
        "priority": "speed",
    },
    {
        "name": "RandomForest",
        "rationale": "Robust ensemble; handles mixed feature types and non-linearity well.",
        "suitable_size": "any",
        "priority": "accuracy",
    },
    {
        "name": "XGBoost",
        "rationale": "Gradient boosting; typically top performer on tabular data.",
        "suitable_size": "medium_large",
        "priority": "accuracy",
    },
    {
        "name": "LightGBM",
        "rationale": "Faster gradient boosting; excellent for larger datasets.",
        "suitable_size": "large",
        "priority": "speed+accuracy",
    },
]

REGRESSION_CANDIDATES = [
    {
        "name": "LinearRegression",
        "rationale": "Fast, interpretable baseline for continuous target prediction.",
        "suitable_size": "any",
        "priority": "speed",
    },
    {
        "name": "RandomForest",
        "rationale": "Handles non-linear relationships and feature interactions well.",
        "suitable_size": "any",
        "priority": "accuracy",
    },
    {
        "name": "XGBoost",
        "rationale": "State-of-the-art gradient boosting for regression tasks.",
        "suitable_size": "medium_large",
        "priority": "accuracy",
    },
    {
        "name": "LightGBM",
        "rationale": "Efficient gradient boosting with lower memory footprint.",
        "suitable_size": "large",
        "priority": "speed+accuracy",
    },
]


class ModelAgent:
    name = "model_selector"

    def run(self, state: MLState) -> MLState:
        logger.info("[ModelAgent] Selecting candidate models...")

        problem_type = state.problem_type or "classification"
        n_rows = 0

        # Get dataset size for candidate filtering
        if state.feature_set_path:
            try:
                df = pd.read_csv(state.feature_set_path, nrows=1)
                # Approximate row count
                with open(state.feature_set_path) as f:
                    n_rows = sum(1 for _ in f) - 1
            except Exception:
                n_rows = 1000  # safe default

        candidates = self._select_candidates(problem_type, n_rows)

        state.candidate_models = candidates
        state.agent_outputs[self.name] = {
            "problem_type": problem_type,
            "dataset_size": n_rows,
            "candidates": candidates,
            "rationale": (
                f"Selected {len(candidates)} candidate algorithms for "
                f"a {problem_type} task on ~{n_rows} rows."
            ),
        }

        logger.info(
            f"[ModelAgent] Selected {len(candidates)} candidates for "
            f"{problem_type}: {[c['name'] for c in candidates]}"
        )
        return state

    def _select_candidates(self, problem_type: str, n_rows: int) -> list[dict]:
        if problem_type == "regression" or problem_type == "timeseries":
            candidates = list(REGRESSION_CANDIDATES)
        else:
            candidates = list(CLASSIFICATION_CANDIDATES)

        # Filter by dataset size
        size_label = "any"
        if n_rows >= 10000:
            size_label = "large"
        elif n_rows >= 1000:
            size_label = "medium_large"

        filtered = [
            c for c in candidates
            if c["suitable_size"] == "any" or size_label in c["suitable_size"]
        ]

        return filtered if filtered else candidates
