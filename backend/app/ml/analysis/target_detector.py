"""
Target column detector — finds the most likely prediction target.
Uses column name heuristics + objective keyword matching.
"""
import pandas as pd

COMMON_TARGET_NAMES = [
    "churn", "target", "label", "class", "y", "output",
    "price", "sales", "revenue", "income", "salary", "cost", "value",
    "fraud", "default", "conversion", "approved", "survived",
    "clicked", "purchased", "subscribed", "cancelled", "result",
    "outcome", "diagnosis", "sentiment", "rating", "score",
]


class TargetDetector:
    @classmethod
    def detect(cls, df: pd.DataFrame, objective: str) -> str | None:
        # 1. Match column names to common target names
        lower_cols = {col.lower(): col for col in df.columns}
        for target in COMMON_TARGET_NAMES:
            if target in lower_cols:
                return lower_cols[target]

        # 2. Fuzzy match against objective keywords
        obj_words = set(objective.lower().split())
        for col_lower, col_orig in lower_cols.items():
            if any(w in col_lower or col_lower in w for w in obj_words if len(w) > 4):
                return col_orig

        # 3. Heuristic: last column is often the target in tabular ML datasets
        if len(df.columns) > 1:
            return df.columns[-1]

        return None
