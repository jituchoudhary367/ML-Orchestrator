"""Feature selection — variance threshold + correlation filter."""
import logging

import numpy as np
import pandas as pd
from sklearn.feature_selection import VarianceThreshold

logger = logging.getLogger(__name__)

VARIANCE_THRESHOLD = 0.01   # Drop near-constant features
CORRELATION_THRESHOLD = 0.95  # Drop one of each highly correlated pair


class FeatureSelector:
    def __init__(self):
        self.dropped_variance: list[str] = []
        self.dropped_correlation: list[str] = []

    def select(
        self,
        df: pd.DataFrame,
        target_col: str | None = None,
        non_feature_cols: list[str] | None = None,
    ) -> tuple[pd.DataFrame, list[str]]:
        """Return df with low-variance and highly-correlated features removed."""
        df = df.copy()
        exclude = set(non_feature_cols or [])
        if target_col:
            exclude.add(target_col)

        feature_cols = [c for c in df.columns if c not in exclude]

        if not feature_cols:
            return df, feature_cols

        # ── Variance threshold ────────────────────────────────────────────
        try:
            vt = VarianceThreshold(threshold=VARIANCE_THRESHOLD)
            vt.fit(df[feature_cols].fillna(0))
            low_var = [feature_cols[i] for i, s in enumerate(vt.get_support()) if not s]
            self.dropped_variance = low_var
            feature_cols = [c for c in feature_cols if c not in low_var]
            df.drop(columns=low_var, inplace=True)
            logger.info(f"Dropped {len(low_var)} low-variance features.")
        except Exception as e:
            logger.warning(f"Variance threshold failed: {e}")

        # ── Correlation filter ─────────────────────────────────────────────
        try:
            corr_matrix = df[feature_cols].corr().abs()
            upper = corr_matrix.where(
                np.triu(np.ones(corr_matrix.shape), k=1).astype(bool)
            )
            to_drop = [
                col for col in upper.columns
                if any(upper[col] > CORRELATION_THRESHOLD)
            ]
            self.dropped_correlation = to_drop
            feature_cols = [c for c in feature_cols if c not in to_drop]
            df.drop(columns=to_drop, inplace=True)
            logger.info(f"Dropped {len(to_drop)} highly-correlated features.")
        except Exception as e:
            logger.warning(f"Correlation filter failed: {e}")

        return df, feature_cols
