"""Duplicate row detection and removal."""
import logging

import pandas as pd

logger = logging.getLogger(__name__)


class Deduplicator:
    @staticmethod
    def remove_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
        n_before = len(df)
        df = df.drop_duplicates()
        n_removed = n_before - len(df)
        logger.info(f"Removed {n_removed} duplicate rows.")
        return df, {"rows_removed": n_removed, "rows_remaining": len(df)}
