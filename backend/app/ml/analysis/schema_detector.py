"""
Schema detector — infers column types from pandas dtypes and cardinality.
Correctly distinguishes low-cardinality numeric columns as categorical.
"""
from dataclasses import dataclass

import pandas as pd

HIGH_CARDINALITY_TEXT_THRESHOLD = 50   # unique values > this → text column
CATEGORICAL_NUMERIC_THRESHOLD = 15      # numeric with ≤ this unique vals → categorical


@dataclass
class SchemaInfo:
    numerical_columns: list[str]
    categorical_columns: list[str]
    datetime_columns: list[str]
    boolean_columns: list[str]
    text_columns: list[str]


class SchemaDetector:
    @staticmethod
    def detect(df: pd.DataFrame) -> SchemaInfo:
        numerical = []
        categorical = []
        datetime_cols = []
        boolean_cols = []
        text_cols = []

        for col in df.columns:
            dtype = df[col].dtype
            n_unique = df[col].nunique()

            if pd.api.types.is_bool_dtype(dtype):
                boolean_cols.append(col)

            elif pd.api.types.is_datetime64_any_dtype(dtype):
                datetime_cols.append(col)

            elif pd.api.types.is_numeric_dtype(dtype):
                # Low-cardinality integers are often categorical
                if n_unique <= CATEGORICAL_NUMERIC_THRESHOLD and pd.api.types.is_integer_dtype(dtype):
                    categorical.append(col)
                else:
                    numerical.append(col)

            elif pd.api.types.is_string_dtype(dtype) or pd.api.types.is_object_dtype(dtype):
                # Try to parse as datetime
                sample = df[col].dropna().head(50).astype(str)
                is_dt = False
                try:
                    parsed = pd.to_datetime(sample, errors="coerce")
                    if parsed.notna().mean() > 0.8:
                        datetime_cols.append(col)
                        is_dt = True
                except Exception:
                    pass

                if not is_dt:
                    if n_unique <= HIGH_CARDINALITY_TEXT_THRESHOLD:
                        categorical.append(col)
                    else:
                        text_cols.append(col)

            else:
                categorical.append(col)

        return SchemaInfo(
            numerical_columns=numerical,
            categorical_columns=categorical,
            datetime_columns=datetime_cols,
            boolean_columns=boolean_cols,
            text_columns=text_cols,
        )