"""ML analysis package."""
from app.ml.analysis.profiler import DatasetProfiler
from app.ml.analysis.schema_detector import SchemaDetector, SchemaInfo
from app.ml.analysis.target_detector import TargetDetector
from app.ml.analysis.outlier_detector import OutlierDetector
from app.ml.analysis.recommendations import DatasetRecommendations

__all__ = [
    "DatasetProfiler",
    "SchemaDetector",
    "SchemaInfo",
    "TargetDetector",
    "OutlierDetector",
    "DatasetRecommendations",
]
