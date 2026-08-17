"""
Evaluation metrics — classification and regression.
"""
import logging
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)

logger = logging.getLogger(__name__)


class MetricsCalculator:
    @staticmethod
    def classification_metrics(y_true, y_pred, y_prob=None) -> dict[str, Any]:
        """Compute full classification metric suite."""
        metrics = {}

        try:
            metrics["accuracy"] = round(float(accuracy_score(y_true, y_pred)), 4)
            metrics["precision"] = round(float(precision_score(y_true, y_pred, average="weighted", zero_division=0)), 4)
            metrics["recall"] = round(float(recall_score(y_true, y_pred, average="weighted", zero_division=0)), 4)
            metrics["f1_score"] = round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4)

            # ROC-AUC (requires probability scores)
            if y_prob is not None:
                try:
                    n_classes = len(np.unique(y_true))
                    if n_classes == 2:
                        if y_prob.ndim > 1:
                            y_prob_use = y_prob[:, 1]
                        else:
                            y_prob_use = y_prob
                        metrics["roc_auc"] = round(float(roc_auc_score(y_true, y_prob_use)), 4)
                    else:
                        metrics["roc_auc"] = round(
                            float(roc_auc_score(y_true, y_prob, multi_class="ovr", average="weighted")), 4
                        )
                except Exception as e:
                    logger.debug(f"ROC-AUC calculation failed: {e}")

            # Confusion matrix
            cm = confusion_matrix(y_true, y_pred)
            metrics["confusion_matrix"] = cm.tolist()

        except Exception as e:
            logger.error(f"Classification metrics failed: {e}")

        return metrics

    @staticmethod
    def regression_metrics(y_true, y_pred) -> dict[str, Any]:
        """Compute full regression metric suite."""
        metrics = {}
        try:
            mse = mean_squared_error(y_true, y_pred)
            metrics["rmse"] = round(float(np.sqrt(mse)), 4)
            metrics["mae"] = round(float(mean_absolute_error(y_true, y_pred)), 4)
            metrics["r2"] = round(float(r2_score(y_true, y_pred)), 4)
            metrics["mse"] = round(float(mse), 4)
        except Exception as e:
            logger.error(f"Regression metrics failed: {e}")
        return metrics
