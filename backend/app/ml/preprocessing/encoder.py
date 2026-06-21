"""Categorical encoding — LabelEncoder for low-cardinality, hash for high-cardinality."""
import logging
import pandas as pd
import numpy as np
from sklearn.preprocessing import LabelEncoder
from typing import Dict

logger = logging.getLogger(__name__)

HIGH_CARDINALITY_THRESHOLD = 20   # columns with more than this many unique values get hashed


class CategoricalEncoder:
    def __init__(self):
        self.label_encoders: Dict[str, LabelEncoder] = {}
        self.high_cardinality_cols: list[str] = []
        self.encoding_summary: Dict[str, str] = {}

    def fit_transform(
        self, df: pd.DataFrame, categorical_cols: list[str], target_col: str | None = None
    ) -> tuple[pd.DataFrame, dict]:
        df = df.copy()

        # Convert object dtype text columns that should be categorical
        for col in df.select_dtypes(include=["object"]).columns:
            if col not in categorical_cols and col != target_col:
                categorical_cols = list(categorical_cols) + [col]

        changes = {}

        for col in categorical_cols:
            if col not in df.columns or col == target_col:
                continue

            n_unique = df[col].nunique()

            if n_unique <= HIGH_CARDINALITY_THRESHOLD:
                # Label encode
                le = LabelEncoder()
                # Handle unseen labels gracefully
                df[col] = df[col].fillna("Unknown").astype(str)
                df[col] = le.fit_transform(df[col])
                self.label_encoders[col] = le
                self.encoding_summary[col] = "label_encoder"
                changes[col] = {
                    "strategy": "label_encoding",
                    "n_unique": int(n_unique),
                    "classes": list(le.classes_[:10]),  # truncate for storage
                }
            else:
                # Hash encoding for high-cardinality (avoids OHE explosion)
                self.high_cardinality_cols.append(col)
                df[col] = df[col].fillna("Unknown").astype(str).apply(
                    lambda x: hash(x) % 10000
                )
                self.encoding_summary[col] = "hash_encoding"
                changes[col] = {
                    "strategy": "hash_encoding",
                    "n_unique": int(n_unique),
                }

        # Also encode target if it's categorical (classification target)
        if target_col and target_col in df.columns:
            if df[target_col].dtype == object or str(df[target_col].dtype) == "category":
                le = LabelEncoder()
                df[target_col] = le.fit_transform(df[target_col].fillna("Unknown").astype(str))
                self.label_encoders[f"__target__{target_col}"] = le
                changes[target_col] = {"strategy": "label_encoding_target"}

        return df, changes
