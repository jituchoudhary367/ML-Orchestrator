"""
Model trainer — cross-validates each candidate with RandomizedSearchCV,
returns a ranked leaderboard.
"""
import logging
import time
import numpy as np
import pandas as pd
from sklearn.model_selection import cross_val_score, RandomizedSearchCV, StratifiedKFold, KFold
from sklearn.linear_model import LogisticRegression, LinearRegression, Ridge
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from typing import Optional

logger = logging.getLogger(__name__)

# ── Candidate model factories ───────────────────────────────────────────────

def get_classification_candidates():
    from xgboost import XGBClassifier
    from lightgbm import LGBMClassifier

    return {
        "LogisticRegression": (
            LogisticRegression(max_iter=1000, random_state=42),
            {"C": [0.01, 0.1, 1, 10], "solver": ["lbfgs", "liblinear"]},
        ),
        "RandomForest": (
            RandomForestClassifier(random_state=42, n_jobs=-1),
            {"n_estimators": [50, 100, 200], "max_depth": [None, 5, 10], "min_samples_split": [2, 5]},
        ),
        "XGBoost": (
            XGBClassifier(random_state=42, eval_metric="logloss", verbosity=0, n_jobs=-1),
            {"n_estimators": [50, 100], "max_depth": [3, 5, 7], "learning_rate": [0.01, 0.1, 0.3]},
        ),
        "LightGBM": (
            LGBMClassifier(random_state=42, n_jobs=-1, verbose=-1),
            {"n_estimators": [50, 100], "max_depth": [-1, 5, 10], "learning_rate": [0.01, 0.1]},
        ),
    }


def get_regression_candidates():
    from xgboost import XGBRegressor
    from lightgbm import LGBMRegressor

    return {
        "LinearRegression": (
            Ridge(random_state=42),
            {"alpha": [0.01, 0.1, 1, 10, 100]},
        ),
        "RandomForest": (
            RandomForestRegressor(random_state=42, n_jobs=-1),
            {"n_estimators": [50, 100, 200], "max_depth": [None, 5, 10]},
        ),
        "XGBoost": (
            XGBRegressor(random_state=42, verbosity=0, n_jobs=-1),
            {"n_estimators": [50, 100], "max_depth": [3, 5], "learning_rate": [0.01, 0.1]},
        ),
        "LightGBM": (
            LGBMRegressor(random_state=42, n_jobs=-1, verbose=-1),
            {"n_estimators": [50, 100], "max_depth": [-1, 5], "learning_rate": [0.01, 0.1]},
        ),
    }


class ModelTrainer:
    def __init__(self, problem_type: str, n_iter: int = 5, cv_folds: int = 3):
        self.problem_type = problem_type
        self.n_iter = n_iter
        self.cv_folds = cv_folds

    def train_all(
        self,
        X: np.ndarray,
        y: np.ndarray,
        candidate_names: Optional[list[str]] = None,
    ) -> list[dict]:
        """
        Train all candidate models with hyperparameter search.
        Returns leaderboard sorted by primary metric descending.
        """
        if self.problem_type == "regression":
            candidates = get_regression_candidates()
            scoring = "r2"
            cv = KFold(n_splits=self.cv_folds, shuffle=True, random_state=42)
        else:
            candidates = get_classification_candidates()
            scoring = "accuracy"
            cv = StratifiedKFold(n_splits=self.cv_folds, shuffle=True, random_state=42)

        # Filter to requested candidates
        if candidate_names:
            candidates = {k: v for k, v in candidates.items() if k in candidate_names}

        leaderboard = []

        for model_name, (base_model, param_grid) in candidates.items():
            logger.info(f"Training {model_name}...")
            t0 = time.time()

            try:
                search = RandomizedSearchCV(
                    estimator=base_model,
                    param_distributions=param_grid,
                    n_iter=min(self.n_iter, 10),
                    scoring=scoring,
                    cv=cv,
                    n_jobs=-1,
                    random_state=42,
                    refit=True,
                )
                search.fit(X, y)

                best_model = search.best_estimator_
                best_params = search.best_params_
                best_score = float(search.best_score_)
                elapsed = time.time() - t0

                leaderboard.append({
                    "model_name": model_name,
                    "model": best_model,
                    "best_params": best_params,
                    "cv_score": best_score,
                    "primary_metric": best_score,
                    "training_time_s": round(elapsed, 2),
                })

                logger.info(f"{model_name}: {scoring}={best_score:.4f} ({elapsed:.1f}s)")

            except Exception as e:
                logger.error(f"Training {model_name} failed: {e}", exc_info=True)
                leaderboard.append({
                    "model_name": model_name,
                    "model": None,
                    "cv_score": 0.0,
                    "primary_metric": 0.0,
                    "error": str(e),
                })

        leaderboard.sort(key=lambda x: x["primary_metric"], reverse=True)
        return leaderboard
