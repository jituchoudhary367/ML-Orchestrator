"""Phase 6 Real-World Validation & End-to-End Benchmarking suite.

Reuses PipelineExecutor, AgentHarness, EvidenceRegistry, EvaluationEngine,
QualityGateEngine, BaselineManager, and ObservabilityService without creating
any parallel orchestration engine.
"""
from app.benchmarks.datasets import (
    BENCHMARK_SCENARIOS,
    BenchmarkScenario,
    materialize_scenario_dataset,
)
from app.benchmarks.manifest import BenchmarkEnvironmentManifest, collect_benchmark_manifest
from app.benchmarks.runner import (
    BenchmarkComparisonReport,
    BenchmarkQualityGate,
    BenchmarkRunner,
    BenchmarkScenarioResult,
    BenchmarkSuiteReport,
)

__all__ = [
    "BENCHMARK_SCENARIOS",
    "BenchmarkComparisonReport",
    "BenchmarkEnvironmentManifest",
    "BenchmarkQualityGate",
    "BenchmarkRunner",
    "BenchmarkScenario",
    "BenchmarkScenarioResult",
    "BenchmarkSuiteReport",
    "collect_benchmark_manifest",
    "materialize_scenario_dataset",
]
