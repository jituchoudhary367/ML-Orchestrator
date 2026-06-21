"""Feature scaling — StandardScaler for numerical columns."""
import logging
import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
from typing import Dict

logger = logging.getLogger(__name__)


class FeatureScaler:
    def __init__(self):
        self.scaler = StandardScaler()
        self.fitted_cols: list[str] = []

    def fit_transform(
        self,
        df: pd.DataFrame,
        numerical_cols: list[str],
        target_col: str | None = None,
    ) -> tuple[pd.DataFrame, dict]:
        df = df.copy()

        # Exclude target column from scaling
        cols_to_scale = [
            c for c in numerical_cols
            if c in df.columns and c != target_col
        ]

        if not cols_to_scale:
            return df, {"scaled_columns": []}

        df[cols_to_scale] = self.scaler.fit_transform(df[cols_to_scale])
        self.fitted_cols = cols_to_scale

        return df, {
            "scaled_columns": cols_to_scale,
            "strategy": "standard_scaler",
        }

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if self.fitted_cols:
            present = [c for c in self.fitted_cols if c in df.columns]
            df[present] = self.scaler.transform(df[present])
        return df
