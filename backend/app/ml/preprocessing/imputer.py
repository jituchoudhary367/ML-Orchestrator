"""Smart imputation for missing values."""
import logging
import pandas as pd
import numpy as np
from typing import Dict, Any

logger = logging.getLogger(__name__)


class SmartImputer:
    """
    Imputes missing values using appropriate strategy per column type:
    - Numerical: median (robust to outliers)
    - Categorical / object: mode
    """

    def __init__(self):
        self.fill_values: Dict[str, Any] = {}

    def fit(self, df: pd.DataFrame, numerical_cols: list[str], categorical_cols: list[str]):
        for col in numerical_cols:
            if col in df.columns:
                self.fill_values[col] = df[col].median()

        for col in categorical_cols:
            if col in df.columns:
                mode = df[col].mode()
                self.fill_values[col] = mode[0] if len(mode) > 0 else "Unknown"

        return self

    def transform(self, df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
        df = df.copy()
        changes = {}

        for col, fill_val in self.fill_values.items():
            if col in df.columns:
                n_missing = df[col].isnull().sum()
                if n_missing > 0:
                    df[col].fillna(fill_val, inplace=True)
                    changes[col] = {
                        "strategy": "median" if isinstance(fill_val, (int, float)) else "mode",
                        "fill_value": str(fill_val),
                        "rows_imputed": int(n_missing),
                    }

        return df, changes

    def fit_transform(
        self,
        df: pd.DataFrame,
        numerical_cols: list[str],
        categorical_cols: list[str],
    ) -> tuple[pd.DataFrame, dict]:
        self.fit(df, numerical_cols, categorical_cols)
        return self.transform(df)
