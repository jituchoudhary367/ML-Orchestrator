"""
Outlier detector using IQR method.
Returns a per-column count of outlier rows.
"""
import pandas as pd


class OutlierDetector:
    @staticmethod
    def detect(df: pd.DataFrame, numerical_cols: list[str]) -> dict[str, int]:
        outliers = {}
        for col in numerical_cols:
            if col not in df.columns:
                continue
            try:
                series = df[col].dropna()
                q1 = series.quantile(0.25)
                q3 = series.quantile(0.75)
                iqr = q3 - q1
                lower = q1 - 1.5 * iqr
                upper = q3 + 1.5 * iqr
                count = int(((series < lower) | (series > upper)).sum())
                if count > 0:
                    outliers[col] = count
            except Exception:
                pass
        return outliers