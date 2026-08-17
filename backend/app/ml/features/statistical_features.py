"""Statistical and interaction feature engineering."""
import logging
from itertools import combinations

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MAX_INTERACTION_PAIRS = 5   # Limit to top N pairs to avoid feature explosion


class StatisticalFeatureEngineer:
    @staticmethod
    def create_interaction_features(
        df: pd.DataFrame,
        numerical_cols: list[str],
        target_col: str | None = None,
        top_n: int = MAX_INTERACTION_PAIRS,
    ) -> tuple[pd.DataFrame, list[str]]:
        """Create ratio and product interaction features between top correlated numerics."""
        df = df.copy()
        new_cols = []

        eligible = [c for c in numerical_cols if c in df.columns and c != target_col]

        if len(eligible) < 2:
            return df, new_cols

        # Select top correlated pairs with target (if available)
        if target_col and target_col in df.columns:
            try:
                corr = df[eligible].corrwith(df[target_col]).abs().sort_values(ascending=False)
                top_cols = corr.head(min(len(eligible), top_n + 2)).index.tolist()
            except Exception:
                top_cols = eligible[:top_n + 2]
        else:
            top_cols = eligible[:top_n + 2]

        pair_count = 0
        for c1, c2 in combinations(top_cols, 2):
            if pair_count >= top_n:
                break
            try:
                # Ratio feature (safe division)
                ratio_col = f"{c1}_div_{c2}"
                df[ratio_col] = df[c1] / (df[c2].replace(0, np.nan))
                df[ratio_col].fillna(0, inplace=True)
                new_cols.append(ratio_col)

                # Product feature
                prod_col = f"{c1}_x_{c2}"
                df[prod_col] = df[c1] * df[c2]
                new_cols.append(prod_col)

                pair_count += 1
            except Exception as e:
                logger.debug(f"Skipped interaction {c1}×{c2}: {e}")

        return df, new_cols

    @staticmethod
    def create_aggregation_features(
        df: pd.DataFrame,
        numerical_cols: list[str],
        target_col: str | None = None,
    ) -> tuple[pd.DataFrame, list[str]]:
        """Add row-level statistical aggregations across numeric features."""
        df = df.copy()
        new_cols = []

        eligible = [c for c in numerical_cols if c in df.columns and c != target_col]
        if len(eligible) < 2:
            return df, new_cols

        try:
            df["numeric_row_mean"] = df[eligible].mean(axis=1)
            df["numeric_row_std"] = df[eligible].std(axis=1).fillna(0)
            df["numeric_row_max"] = df[eligible].max(axis=1)
            df["numeric_row_min"] = df[eligible].min(axis=1)
            new_cols.extend([
                "numeric_row_mean", "numeric_row_std",
                "numeric_row_max", "numeric_row_min",
            ])
        except Exception as e:
            logger.warning(f"Could not create aggregation features: {e}")

        return df, new_cols
