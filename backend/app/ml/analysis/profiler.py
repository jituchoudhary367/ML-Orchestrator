"""Dataset profiler — computes per-column statistics."""
import pandas as pd


class DatasetProfiler:
    @staticmethod
    def profile(df: pd.DataFrame) -> dict:
        rows, cols = df.shape
        missing = {col: int(df[col].isnull().sum()) for col in df.columns}
        missing_pct = round(df.isnull().mean().mean() * 100, 2)
        duplicates = int(df.duplicated().sum())

        # Per-column stats
        col_stats = {}
        for col in df.columns:
            s = df[col]
            stat: dict = {
                "dtype": str(s.dtype),
                "n_unique": int(s.nunique()),
                "n_missing": int(s.isnull().sum()),
                "missing_pct": round(s.isnull().mean() * 100, 2),
            }
            if pd.api.types.is_numeric_dtype(s.dtype):
                stat.update({
                    "mean": round(float(s.mean()), 4) if not s.isnull().all() else None,
                    "std":  round(float(s.std()), 4)  if not s.isnull().all() else None,
                    "min":  round(float(s.min()), 4)  if not s.isnull().all() else None,
                    "max":  round(float(s.max()), 4)  if not s.isnull().all() else None,
                })
            col_stats[col] = stat

        return {
            "rows": rows,
            "columns": cols,
            "missing_values": missing,
            "overall_missing_percentage": missing_pct,
            "duplicates": duplicates,
            "column_stats": col_stats,
        }