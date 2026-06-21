"""MLflow experiment tracking integration."""
import logging
import json
from typing import Optional

logger = logging.getLogger(__name__)


class MLflowTracker:
    """
    Wraps MLflow tracking calls with graceful fallback when MLflow is unavailable.
    """

    def __init__(self, tracking_uri: str, experiment_name: str = "ml_orchestrator"):
        self.tracking_uri = tracking_uri
        self.experiment_name = experiment_name
        self._available = False
        self._mlflow = None
        self._try_init()

    def _try_init(self):
        try:
            import mlflow
            mlflow.set_tracking_uri(self.tracking_uri)
            mlflow.set_experiment(self.experiment_name)
            self._mlflow = mlflow
            self._available = True
            logger.info(f"MLflow tracking initialized at {self.tracking_uri}")
        except Exception as e:
            logger.warning(
                f"MLflow not available ({e}). Training results will be stored in DB only."
            )

    def log_run(
        self,
        model_name: str,
        params: dict,
        metrics: dict,
        model=None,
        tags: Optional[dict] = None,
    ) -> Optional[str]:
        """Log a training run. Returns the MLflow run_id or None."""
        if not self._available:
            return None

        try:
            with self._mlflow.start_run(run_name=model_name) as run:
                self._mlflow.log_params(
                    {k: str(v)[:250] for k, v in (params or {}).items()}
                )
                self._mlflow.log_metrics(
                    {k: float(v) for k, v in metrics.items() if isinstance(v, (int, float))}
                )
                if tags:
                    self._mlflow.set_tags(tags)
                if model is not None:
                    try:
                        self._mlflow.sklearn.log_model(model, artifact_path=model_name)
                    except Exception as e:
                        logger.debug(f"Could not log model artifact to MLflow: {e}")
                return run.info.run_id
        except Exception as e:
            logger.warning(f"MLflow logging failed: {e}")
            return None
