"""Dataset recommendations generator — fixed to match actual analysis output structure."""


class DatasetRecommendations:
    @staticmethod
    def generate(analysis_results: dict) -> list[str]:
        recs = []

        total_rows = analysis_results.get("rows", 0)
        duplicates = analysis_results.get("duplicates", 0)
        missing_values = analysis_results.get("missing_values", {})
        outliers = analysis_results.get("outliers", {})
        class_imbalance = analysis_results.get("class_imbalance", False)
        datetime_cols = analysis_results.get("datetime_columns", [])

        if duplicates > 0:
            recs.append(f"Remove {duplicates} duplicate rows.")

        total_outliers = sum(outliers.values()) if outliers else 0
        if total_outliers > 0:
            recs.append(f"Treat outliers ({total_outliers} detected across numerical columns).")

        for col, count in missing_values.items():
            if count > 0 and total_rows > 0:
                pct = count / total_rows
                if pct > 0.5:
                    recs.append(f"Consider dropping column '{col}' — {pct*100:.0f}% missing.")
                elif pct > 0.1:
                    recs.append(f"Impute '{col}' with median/mode ({pct*100:.1f}% missing).")
                else:
                    recs.append(f"Impute or drop rows with missing '{col}' ({pct*100:.1f}% missing).")

        if class_imbalance:
            recs.append(
                "Class imbalance detected. Consider SMOTE oversampling or class_weight='balanced'."
            )

        if datetime_cols:
            recs.append(f"Extract features from datetime columns: {', '.join(datetime_cols)}.")

        recs.append("Scale numerical features with StandardScaler.")
        recs.append("Encode categorical features before training.")

        return recs