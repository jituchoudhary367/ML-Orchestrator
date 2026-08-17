"""DateTime feature extraction — derives components from datetime columns."""
import logging

import pandas as pd

logger = logging.getLogger(__name__)


class DatetimeFeatureExtractor:
    @staticmethod
    def extract(df: pd.DataFrame, datetime_cols: list[str]) -> tuple[pd.DataFrame, list[str]]:
        df = df.copy()
        new_cols = []

        for col in datetime_cols:
            if col not in df.columns:
                continue
            try:
                dt = pd.to_datetime(df[col], errors="coerce")
                df[f"{col}_year"] = dt.dt.year
                df[f"{col}_month"] = dt.dt.month
                df[f"{col}_day"] = dt.dt.day
                df[f"{col}_day_of_week"] = dt.dt.dayofweek
                df[f"{col}_hour"] = dt.dt.hour
                df[f"{col}_is_weekend"] = dt.dt.dayofweek.isin([5, 6]).astype(int)
                new_cols.extend([
                    f"{col}_year", f"{col}_month", f"{col}_day",
                    f"{col}_day_of_week", f"{col}_hour", f"{col}_is_weekend",
                ])
                # Drop original datetime string col
                df.drop(columns=[col], inplace=True)
            except Exception as e:
                logger.warning(f"Could not extract datetime features from {col}: {e}")

        return df, new_cols
