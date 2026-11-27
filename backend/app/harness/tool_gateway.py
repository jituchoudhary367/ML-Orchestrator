"""
Centralized Tool Execution Gateway for ML Orchestrator AI.

All controlled agent tool invocations (file I/O, dataset reads, storage sync,
MLflow tracking, Docker build/run, HTTP health checks, Qdrant RAG, LLM calls)
pass through this gateway so that:
- Tool permissions are enforced per agent contract
- Inputs are schema-validated and sanitized (path traversal, command injection, SSRF)
- Execution timeouts, cancellation, and budgets are enforced
- Every tool call is traced, classified on failure, and recorded in telemetry
"""
from __future__ import annotations

import concurrent.futures
import logging
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError

from app.harness.budgets import BudgetController
from app.harness.context import ExecutionContext
from app.harness.session import get_active_session
from app.harness.types import (
    BudgetExceededError,
    ExecutionCancelledError,
    FailureCategory,
    HarnessError,
    ToolExecutionError,
    ToolPermissionError,
    ToolTimeoutError,
    ToolValidationError,
)
from app.middleware.metrics import harness_tool_calls_total
from config import settings

logger = logging.getLogger("ml_orchestrator.harness.tools")

_SAFE_DOCKER_TAG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.\-:/]{1,120}$")
_SAFE_CONTAINER_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.\-]{1,64}$")
_BLOCKED_METADATA_HOSTS = {"169.254.169.254", "metadata.google.internal", "metadata"}
_SENSITIVE_KEY_FRAGMENTS = ("api_key", "secret", "token", "password", "authorization", "credential")


class ToolExecutionRecord(BaseModel):
    """Structured record of a single tool invocation."""

    tool_call_id: str = Field(default_factory=lambda: f"tool_{uuid.uuid4().hex[:14]}")
    tool_name: str
    agent_id: str
    execution_id: str
    trace_id: str
    status: str  # success | failed | denied | timeout | cancelled
    duration_ms: float = 0.0
    sanitized_args: dict[str, Any] = Field(default_factory=dict)
    result_summary: str | None = None
    error: str | None = None
    failure_category: FailureCategory | None = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ToolDefinition(BaseModel):
    """Metadata and validation specification for a registered tool."""

    name: str
    description: str
    input_schema: type[BaseModel]
    output_schema: type[BaseModel] | None = None
    handler: Callable[..., Any]
    default_timeout_seconds: float = 60.0
    risk_level: str = "low"  # low | medium | high
    is_restricted: bool = False

    model_config = {"arbitrary_types_allowed": True}


# ── Path & Argument Sanitization Helpers ─────────────────────────────────────

def _allowed_write_roots() -> list[Path]:
    roots = [
        Path(settings.STORAGE_DIR).resolve(),
        Path(settings.UPLOAD_DIR).resolve(),
        Path(settings.CLEANED_DIR).resolve(),
        Path(settings.FEATURES_DIR).resolve(),
        Path(settings.MODELS_DIR).resolve(),
        Path(settings.DEPLOYMENTS_DIR).resolve(),
        Path(tempfile.gettempdir()).resolve(),
    ]
    return roots


def validate_safe_path(raw_path: str, *, require_write_root: bool = False) -> Path:
    """Reject traversal, null bytes, sensitive config files, and enforce write confinement."""
    if not raw_path or "\x00" in raw_path:
        raise ToolValidationError("Invalid or empty file path.")
    if ".." in Path(raw_path).parts:
        raise ToolValidationError(f"Path traversal ('..') is forbidden: {raw_path}")

    resolved = Path(raw_path).resolve()
    name_lower = resolved.name.lower()
    if name_lower in {".env", ".env.local", "id_rsa", "id_ed25519"} or name_lower.endswith(".pem"):
        raise ToolPermissionError(f"Access to sensitive file '{resolved.name}' is forbidden.")

    if require_write_root:
        allowed_roots = _allowed_write_roots()
        if not any(_is_relative_to(resolved, root) for root in allowed_roots):
            raise ToolPermissionError(
                f"Write path '{resolved}' is outside permitted storage directories."
            )
    return resolved


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def sanitize_args_for_log(args: dict[str, Any]) -> dict[str, Any]:
    """Redact sensitive values and truncate oversized payloads for safe telemetry."""
    sanitized: dict[str, Any] = {}
    for k, v in args.items():
        if any(frag in k.lower() for frag in _SENSITIVE_KEY_FRAGMENTS):
            sanitized[k] = "***REDACTED***"
        elif isinstance(v, str) and len(v) > 300:
            sanitized[k] = f"{v[:297]}..."
        elif isinstance(v, (list, dict)):
            sanitized[k] = f"<{type(v).__name__}:len={len(v)}>"
        else:
            sanitized[k] = v
    return sanitized


def validate_safe_http_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ToolValidationError(f"Invalid HTTP URL: {url}")
    hostname = (parsed.hostname or "").lower()
    if hostname in _BLOCKED_METADATA_HOSTS:
        raise ToolPermissionError(f"Access to host '{hostname}' is blocked.")
    return url


# ── Tool Input Schemas ───────────────────────────────────────────────────────

class DataReadArgs(BaseModel):
    path: str = Field(..., min_length=1)
    engine: str = "pandas"
    mode: str = "eager"
    estimated_memory_mb: float = 0.0
    sample_rows: int | None = None
    purpose: str = "general"


class DataInspectRowsArgs(BaseModel):
    path: str = Field(..., min_length=1)


class StorageSyncArgs(BaseModel):
    local_path: str = Field(..., min_length=1)


class ArtifactWriteTextArgs(BaseModel):
    path: str = Field(..., min_length=1)
    content: str


class ArtifactWriteCsvArgs(BaseModel):
    path: str = Field(..., min_length=1)
    dataframe: Any

    model_config = {"arbitrary_types_allowed": True}


class ArtifactWriteJoblibArgs(BaseModel):
    path: str = Field(..., min_length=1)
    payload: Any

    model_config = {"arbitrary_types_allowed": True}


class ArtifactLoadJoblibArgs(BaseModel):
    path: str = Field(..., min_length=1)


class ArtifactCopyArgs(BaseModel):
    src_path: str = Field(..., min_length=1)
    dst_path: str = Field(..., min_length=1)


class DockerBuildArgs(BaseModel):
    image_tag: str = Field(..., min_length=2)
    deploy_dir: str = Field(..., min_length=1)
    timeout_seconds: int = Field(default=120, ge=5, le=600)


class DockerRunArgs(BaseModel):
    image_tag: str = Field(..., min_length=2)
    container_name: str = Field(..., min_length=2)
    host_port: int = Field(..., ge=1024, le=65535)
    container_port: int = Field(default=8000, ge=1, le=65535)
    timeout_seconds: int = Field(default=30, ge=5, le=120)


class HttpHealthCheckArgs(BaseModel):
    url: str = Field(..., min_length=8)
    timeout_seconds: float = Field(default=10.0, gt=0.1, le=60.0)


class KnowledgeSearchArgs(BaseModel):
    objective: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


class MLflowLogRunArgs(BaseModel):
    tracking_uri: str = Field(..., min_length=1)
    experiment_name: str = Field(..., min_length=1)
    model_name: str = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    model: Any = None
    tags: dict[str, str] | None = None

    model_config = {"arbitrary_types_allowed": True}


class LLMCompleteJsonArgs(BaseModel):
    user_id: str | None = None
    system_prompt: str = Field(..., min_length=1)
    user_message: str = Field(..., min_length=1)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)


class DBPersistExperimentArgs(BaseModel):
    db: Any
    project_id: str = Field(..., min_length=1)
    model_name: str = Field(..., min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    primary_metric: float
    mlflow_run_id: str | None = None

    model_config = {"arbitrary_types_allowed": True}


class DBPersistModelArgs(BaseModel):
    db: Any
    project_id: str = Field(..., min_length=1)
    experiment_id: str | None = None
    model_name: str = Field(..., min_length=1)
    file_path: str = Field(..., min_length=1)
    primary_metric_name: str = Field(..., min_length=1)
    primary_metric_value: float
    evaluation_json: dict[str, Any] = Field(default_factory=dict)

    model_config = {"arbitrary_types_allowed": True}


class DBUpdateModelArgs(BaseModel):
    db: Any
    model_id: str = Field(..., min_length=1)
    updates: dict[str, Any] = Field(default_factory=dict)

    model_config = {"arbitrary_types_allowed": True}


# ── Tool Handler Implementations (wrapping existing infrastructure) ──────────

def _handle_data_read(args: DataReadArgs):
    import pandas as pd

    safe_path = validate_safe_path(args.path, require_write_root=False)
    if not safe_path.exists():
        raise FileNotFoundError(f"Dataset not found: {safe_path}")

    engine = (args.engine or "pandas").lower()
    path_str = str(safe_path)

    if engine == "polars":
        try:
            from app.data.engine import PolarsEngine
            pe = PolarsEngine()
            if args.purpose == "analysis":
                return pe.read(path_str).to_pandas()
            return pe.to_pandas(pe.read_lazy(path_str), estimated_mb=args.estimated_memory_mb)
        except Exception as e:
            logger.warning(f"[ToolGateway:data_read] Polars fallback to pandas: {e}")

    elif engine == "dask":
        try:
            from app.data.engine import DaskEngine
            from app.data.memory import get_available_memory_mb, is_safe_to_load

            dask_df = DaskEngine().read(path_str)
            if args.sample_rows and args.purpose == "analysis":
                return dask_df.head(n=args.sample_rows, compute=True)
            avail = get_available_memory_mb()
            if is_safe_to_load(args.estimated_memory_mb, avail):
                return dask_df.compute()
            sample_n = args.sample_rows or settings.DATA_ENGINE_SAMPLE_ROWS
            return dask_df.head(n=sample_n, compute=True)
        except Exception as e:
            logger.warning(f"[ToolGateway:data_read] Dask fallback to pandas: {e}")

    from app.data.engine import PandasEngine
    return PandasEngine().read(path_str)


def _handle_data_inspect_rows(args: DataInspectRowsArgs) -> int:
    safe_path = validate_safe_path(args.path, require_write_root=False)
    if not safe_path.exists():
        raise FileNotFoundError(f"Dataset not found: {safe_path}")
    with open(safe_path, "r", encoding="utf-8", errors="ignore") as f:
        return max(0, sum(1 for _ in f) - 1)


def _handle_storage_download(args: StorageSyncArgs) -> bool:
    safe_path = validate_safe_path(args.local_path, require_write_root=False)
    if safe_path.exists():
        return True
    try:
        from app.services.storage_service import StorageService
        return StorageService().download_file(str(safe_path))
    except ImportError:
        logger.debug("[ToolGateway:storage_download] supabase package not installed; skipping remote download.")
        return safe_path.exists()


def _handle_storage_upload(args: StorageSyncArgs) -> bool:
    safe_path = validate_safe_path(args.local_path, require_write_root=False)
    try:
        from app.services.storage_service import StorageService
        return StorageService().upload_file(str(safe_path))
    except ImportError:
        logger.debug("[ToolGateway:storage_upload] supabase package not installed; skipping remote upload.")
        return False


def _handle_artifact_write_text(args: ArtifactWriteTextArgs) -> str:
    safe_path = validate_safe_path(args.path, require_write_root=True)
    safe_path.parent.mkdir(parents=True, exist_ok=True)
    safe_path.write_text(args.content, encoding="utf-8")
    return str(safe_path)


def _handle_artifact_write_csv(args: ArtifactWriteCsvArgs) -> str:
    safe_path = validate_safe_path(args.path, require_write_root=True)
    safe_path.parent.mkdir(parents=True, exist_ok=True)
    args.dataframe.to_csv(safe_path, index=False)
    return str(safe_path)


def _handle_artifact_write_joblib(args: ArtifactWriteJoblibArgs) -> str:
    import joblib

    safe_path = validate_safe_path(args.path, require_write_root=True)
    safe_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(args.payload, safe_path)
    return str(safe_path)


def _handle_artifact_load_joblib(args: ArtifactLoadJoblibArgs) -> Any:
    import joblib

    safe_path = validate_safe_path(args.path, require_write_root=False)
    if not safe_path.exists():
        raise FileNotFoundError(f"Artifact not found: {safe_path}")
    return joblib.load(safe_path)


def _handle_artifact_copy(args: ArtifactCopyArgs) -> str:
    src = validate_safe_path(args.src_path, require_write_root=False)
    dst = validate_safe_path(args.dst_path, require_write_root=True)
    if not src.exists():
        raise FileNotFoundError(f"Source artifact not found: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return str(dst)


def _handle_docker_build(args: DockerBuildArgs) -> dict[str, Any]:
    if not _SAFE_DOCKER_TAG_RE.match(args.image_tag):
        raise ToolValidationError(f"Unsafe Docker image tag rejected: {args.image_tag}")
    deploy_dir = validate_safe_path(args.deploy_dir, require_write_root=True)
    if not deploy_dir.exists():
        raise FileNotFoundError(f"Deploy directory not found: {deploy_dir}")

    try:
        result = subprocess.run(
            ["docker", "build", "-t", args.image_tag, "."],
            cwd=str(deploy_dir),
            capture_output=True,
            text=True,
            timeout=args.timeout_seconds,
            shell=False,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout[:500],
            "stderr": result.stderr[:500],
            "available": True,
        }
    except FileNotFoundError:
        return {"returncode": -1, "stdout": "", "stderr": "Docker not found", "available": False}
    except subprocess.TimeoutExpired as exc:
        raise ToolTimeoutError(f"docker build timed out after {args.timeout_seconds}s") from exc


def _handle_docker_run(args: DockerRunArgs) -> dict[str, Any]:
    if not _SAFE_DOCKER_TAG_RE.match(args.image_tag):
        raise ToolValidationError(f"Unsafe Docker image tag rejected: {args.image_tag}")
    if not _SAFE_CONTAINER_NAME_RE.match(args.container_name):
        raise ToolValidationError(f"Unsafe Docker container name rejected: {args.container_name}")

    try:
        result = subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "-p",
                f"{args.host_port}:{args.container_port}",
                "--name",
                args.container_name,
                args.image_tag,
            ],
            capture_output=True,
            text=True,
            timeout=args.timeout_seconds,
            shell=False,
        )
        return {
            "returncode": result.returncode,
            "container_id": result.stdout.strip()[:12] if result.returncode == 0 else None,
            "stderr": result.stderr[:300],
        }
    except FileNotFoundError:
        return {"returncode": -1, "container_id": None, "stderr": "Docker not found"}
    except subprocess.TimeoutExpired as exc:
        raise ToolTimeoutError(f"docker run timed out after {args.timeout_seconds}s") from exc


def _handle_http_health_check(args: HttpHealthCheckArgs) -> dict[str, Any]:
    url = validate_safe_http_url(args.url)
    start = time.monotonic()
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=args.timeout_seconds) as res:
            latency_ms = (time.monotonic() - start) * 1000.0
            return {"status_code": res.status, "latency_ms": round(latency_ms, 2), "reachable": True}
    except urllib.error.URLError as exc:
        return {"status_code": None, "latency_ms": None, "reachable": False, "error": str(exc)}


def _handle_knowledge_search(args: KnowledgeSearchArgs) -> list[dict[str, Any]]:
    from app.services.knowledge_service import KnowledgeService
    return KnowledgeService().find_similar_runs(args.objective, top_k=args.top_k)


def _handle_mlflow_log_run(args: MLflowLogRunArgs) -> str | None:
    from app.ml.training.mlflow_tracker import MLflowTracker

    tracker = MLflowTracker(tracking_uri=args.tracking_uri, experiment_name=args.experiment_name)
    return tracker.log_run(
        args.model_name,
        args.params,
        args.metrics,
        model=args.model,
        tags=args.tags,
    )


def _handle_llm_complete_json(args: LLMCompleteJsonArgs) -> dict[str, Any] | None:
    from app.llm.client import get_llm_client

    client = get_llm_client(args.user_id)
    if not client.available:
        return None
    return client.complete_json(
        system_prompt=args.system_prompt,
        user_message=args.user_message,
        temperature=args.temperature,
    )


def _handle_db_persist_experiment(args: DBPersistExperimentArgs) -> Any:
    from app.services.experiment_service import ExperimentService

    svc = ExperimentService(args.db)
    return svc.save_experiment(
        project_id=args.project_id,
        model_name=args.model_name,
        parameters=args.parameters,
        metrics=args.metrics,
        primary_metric=args.primary_metric,
        mlflow_run_id=args.mlflow_run_id,
    )


def _handle_db_persist_model(args: DBPersistModelArgs) -> Any:
    from app.database.models.model import MLModel

    # Safely persist MLModel matching actual ORM columns
    prev = (
        args.db.query(MLModel)
        .filter(MLModel.project_id == args.project_id, MLModel.status == "production")
        .all()
    )
    for m in prev:
        m.status = "archived"

    import json
    ml_model = MLModel(
        project_id=args.project_id,
        experiment_id=args.experiment_id,
        model_name=args.model_name,
        model_path=args.file_path,
        primary_metric_name=args.primary_metric_name,
        primary_metric_value=args.primary_metric_value,
        evaluation_json=json.dumps(args.evaluation_json, default=str),
        status="trained",
    )
    args.db.add(ml_model)
    args.db.commit()
    args.db.refresh(ml_model)
    return ml_model


def _handle_db_update_model(args: DBUpdateModelArgs) -> bool:
    from app.database.models.model import MLModel

    ml_model = args.db.query(MLModel).filter(MLModel.id == args.model_id).first()
    if not ml_model:
        return False
    allowed_fields = {
        "primary_metric_name",
        "primary_metric_value",
        "evaluation_json",
        "feature_importance_json",
        "docker_image",
        "deploy_url",
        "status",
    }
    for k, v in args.updates.items():
        if k not in allowed_fields:
            raise ToolPermissionError(f"Updating MLModel field '{k}' via tool is not permitted.")
        setattr(ml_model, k, v)
    args.db.commit()
    return True


def _build_default_tools() -> dict[str, ToolDefinition]:
    defs = [
        ToolDefinition(
            name="data_read",
            description="Read tabular dataset via adaptive DataEngine (Pandas/Polars/Dask).",
            input_schema=DataReadArgs,
            handler=_handle_data_read,
            default_timeout_seconds=120.0,
            risk_level="low",
        ),
        ToolDefinition(
            name="data_inspect_rows",
            description="Count rows in a tabular dataset file without loading full dataframe.",
            input_schema=DataInspectRowsArgs,
            handler=_handle_data_inspect_rows,
            default_timeout_seconds=30.0,
            risk_level="low",
        ),
        ToolDefinition(
            name="storage_download",
            description="Download artifact from object storage to local cache if missing.",
            input_schema=StorageSyncArgs,
            handler=_handle_storage_download,
            default_timeout_seconds=60.0,
            risk_level="low",
        ),
        ToolDefinition(
            name="storage_upload",
            description="Upload artifact from local storage to remote object storage.",
            input_schema=StorageSyncArgs,
            handler=_handle_storage_upload,
            default_timeout_seconds=60.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="artifact_write_text",
            description="Write generated text artifact inside confined storage directories.",
            input_schema=ArtifactWriteTextArgs,
            handler=_handle_artifact_write_text,
            default_timeout_seconds=30.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="artifact_write_csv",
            description="Write dataframe CSV artifact inside confined storage directories.",
            input_schema=ArtifactWriteCsvArgs,
            handler=_handle_artifact_write_csv,
            default_timeout_seconds=120.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="artifact_write_joblib",
            description="Serialize model/preprocessor joblib artifact inside confined storage.",
            input_schema=ArtifactWriteJoblibArgs,
            handler=_handle_artifact_write_joblib,
            default_timeout_seconds=60.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="artifact_load_joblib",
            description="Load model/test joblib artifact from disk.",
            input_schema=ArtifactLoadJoblibArgs,
            handler=_handle_artifact_load_joblib,
            default_timeout_seconds=60.0,
            risk_level="low",
        ),
        ToolDefinition(
            name="artifact_copy",
            description="Copy artifact to confined deployment/storage directory.",
            input_schema=ArtifactCopyArgs,
            handler=_handle_artifact_copy,
            default_timeout_seconds=30.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="docker_build",
            description="Build local Docker image from validated deployment directory.",
            input_schema=DockerBuildArgs,
            handler=_handle_docker_build,
            default_timeout_seconds=180.0,
            risk_level="high",
        ),
        ToolDefinition(
            name="docker_run",
            description="Run local Docker inference container with validated tag and port.",
            input_schema=DockerRunArgs,
            handler=_handle_docker_run,
            default_timeout_seconds=45.0,
            risk_level="high",
        ),
        ToolDefinition(
            name="http_health_check",
            description="Perform HTTP GET health probe on deployed model server.",
            input_schema=HttpHealthCheckArgs,
            handler=_handle_http_health_check,
            default_timeout_seconds=15.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="knowledge_search",
            description="Search Qdrant vector store for similar historical pipeline runs.",
            input_schema=KnowledgeSearchArgs,
            handler=_handle_knowledge_search,
            default_timeout_seconds=15.0,
            risk_level="low",
        ),
        ToolDefinition(
            name="mlflow_log_run",
            description="Log parameters, metrics, and model artifact to MLflow.",
            input_schema=MLflowLogRunArgs,
            handler=_handle_mlflow_log_run,
            default_timeout_seconds=60.0,
            risk_level="low",
        ),
        ToolDefinition(
            name="llm_complete_json",
            description="Invoke configured LLM provider for structured JSON response.",
            input_schema=LLMCompleteJsonArgs,
            handler=_handle_llm_complete_json,
            default_timeout_seconds=30.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="db_persist_experiment",
            description="Persist experiment metadata to relational database.",
            input_schema=DBPersistExperimentArgs,
            handler=_handle_db_persist_experiment,
            default_timeout_seconds=15.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="db_persist_model",
            description="Persist trained MLModel record to relational database.",
            input_schema=DBPersistModelArgs,
            handler=_handle_db_persist_model,
            default_timeout_seconds=15.0,
            risk_level="medium",
        ),
        ToolDefinition(
            name="db_update_model",
            description="Update allowed evaluation/deployment fields on an existing MLModel record.",
            input_schema=DBUpdateModelArgs,
            handler=_handle_db_update_model,
            default_timeout_seconds=15.0,
            risk_level="medium",
        ),
    ]
    return {d.name: d for d in defs}


class ToolGateway:
    """
    Controlled runtime gateway enforcing permissions, input schemas, timeouts,
    budgets, cancellation, and structured telemetry for every tool call.
    """

    def __init__(self, tools: dict[str, ToolDefinition] | None = None):
        self._tools: dict[str, ToolDefinition] = _build_default_tools()
        if tools:
            self._tools.update(tools)

    def register_tool(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[str]:
        return sorted(self._tools.keys())

    def get_tool(self, tool_name: str) -> ToolDefinition | None:
        return self._tools.get(tool_name)

    def execute(
        self,
        tool_name: str,
        raw_args: dict[str, Any],
        *,
        context: ExecutionContext | None = None,
        budget: BudgetController | None = None,
        timeout_seconds: float | None = None,
    ) -> Any:
        """
        Execute a registered tool under strict contract permissions, schema validation,
        budget controls, cancellation checks, and timeout enforcement.
        """
        session = get_active_session()
        ctx = context or (session.context if session else None)
        bgt = budget or (session.budget if session else None)

        agent_id = ctx.agent_id if ctx else "unscoped"
        execution_id = ctx.execution_id if ctx else "unscoped"
        trace_id = ctx.trace_id if ctx else "unscoped"
        sanitized = sanitize_args_for_log(raw_args)
        t0 = time.monotonic()

        # 1. Fail closed on unregistered tools
        tool_def = self._tools.get(tool_name)
        if tool_def is None:
            self._record_event(
                session=session,
                tool_name=tool_name,
                agent_id=agent_id,
                execution_id=execution_id,
                trace_id=trace_id,
                status="denied",
                duration_ms=0.0,
                sanitized_args=sanitized,
                error=f"Unregistered tool '{tool_name}' blocked by gateway.",
                failure_category=FailureCategory.POLICY_VIOLATION,
            )
            raise ToolPermissionError(f"Tool '{tool_name}' is not registered in the ToolGateway.")

        # 2. Enforce agent-level permissions & restricted ops
        if ctx is not None:
            restricted = set(ctx.policy.get("restricted_operations", []))
            allowed = set(ctx.policy.get("allowed_tools", []))
            if tool_def.is_restricted or tool_name in restricted or tool_name not in allowed:
                err_msg = f"Agent '{agent_id}' is not permitted to invoke tool '{tool_name}'."
                self._record_event(
                    session=session,
                    tool_name=tool_name,
                    agent_id=agent_id,
                    execution_id=execution_id,
                    trace_id=trace_id,
                    status="denied",
                    duration_ms=0.0,
                    sanitized_args=sanitized,
                    error=err_msg,
                    failure_category=FailureCategory.POLICY_VIOLATION,
                )
                raise ToolPermissionError(err_msg)

            # 3. Cancellation check
            if ctx.is_cancelled():
                self._record_event(
                    session=session,
                    tool_name=tool_name,
                    agent_id=agent_id,
                    execution_id=execution_id,
                    trace_id=trace_id,
                    status="cancelled",
                    duration_ms=0.0,
                    sanitized_args=sanitized,
                    error="Execution cancelled before tool call.",
                    failure_category=FailureCategory.NON_RECOVERABLE_FAILURE,
                )
                raise ExecutionCancelledError(f"Execution cancelled before tool '{tool_name}'.")

        # 4. Validate tool input schema BEFORE consuming budget
        try:
            validated_args = tool_def.input_schema.model_validate(raw_args)
        except ValidationError as exc:
            err_msg = f"Invalid arguments for tool '{tool_name}': {exc.errors()}"
            self._record_event(
                session=session,
                tool_name=tool_name,
                agent_id=agent_id,
                execution_id=execution_id,
                trace_id=trace_id,
                status="failed",
                duration_ms=(time.monotonic() - t0) * 1000.0,
                sanitized_args=sanitized,
                error=err_msg,
                failure_category=FailureCategory.TOOL_FAILURE,
            )
            raise ToolValidationError(err_msg, details={"errors": exc.errors()}) from exc

        # 5. Enforce budgets (tool call count, remaining time, memory)
        effective_timeout = timeout_seconds or tool_def.default_timeout_seconds
        if bgt is not None:
            bgt.consume_tool_call()
            bgt.check_memory_budget()
            rem = bgt.remaining_seconds()
            if rem <= 0:
                raise BudgetExceededError("max_duration_seconds", bgt.limits.max_duration_seconds, bgt.elapsed_seconds(), scope=bgt.scope)
            effective_timeout = min(effective_timeout, rem)

        # 6. Execute with timeout enforcement
        try:
            result = _run_with_timeout(tool_def.handler, validated_args, effective_timeout)
            if tool_def.output_schema is not None:
                tool_def.output_schema.model_validate(result)

            if ctx is not None and ctx.is_cancelled():
                raise ExecutionCancelledError(f"Execution cancelled during tool '{tool_name}'.")

            duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
            self._record_event(
                session=session,
                tool_name=tool_name,
                agent_id=agent_id,
                execution_id=execution_id,
                trace_id=trace_id,
                status="success",
                duration_ms=duration_ms,
                sanitized_args=sanitized,
                result_summary=_summarize_result(result),
            )
            return result

        except ToolTimeoutError as exc:
            duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
            self._record_event(
                session=session,
                tool_name=tool_name,
                agent_id=agent_id,
                execution_id=execution_id,
                trace_id=trace_id,
                status="timeout",
                duration_ms=duration_ms,
                sanitized_args=sanitized,
                error=str(exc),
                failure_category=FailureCategory.TIMEOUT,
            )
            raise
        except HarnessError as exc:
            duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
            self._record_event(
                session=session,
                tool_name=tool_name,
                agent_id=agent_id,
                execution_id=execution_id,
                trace_id=trace_id,
                status="failed",
                duration_ms=duration_ms,
                sanitized_args=sanitized,
                error=str(exc),
                failure_category=exc.category,
            )
            raise
        except Exception as exc:
            duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
            self._record_event(
                session=session,
                tool_name=tool_name,
                agent_id=agent_id,
                execution_id=execution_id,
                trace_id=trace_id,
                status="failed",
                duration_ms=duration_ms,
                sanitized_args=sanitized,
                error=str(exc),
                failure_category=FailureCategory.TOOL_FAILURE,
            )
            raise ToolExecutionError(f"Tool '{tool_name}' execution failed: {exc}") from exc

    def _record_event(
        self,
        *,
        session: Any,
        tool_name: str,
        agent_id: str,
        execution_id: str,
        trace_id: str,
        status: str,
        duration_ms: float,
        sanitized_args: dict[str, Any],
        result_summary: str | None = None,
        error: str | None = None,
        failure_category: FailureCategory | None = None,
    ) -> None:
        record = ToolExecutionRecord(
            tool_name=tool_name,
            agent_id=agent_id,
            execution_id=execution_id,
            trace_id=trace_id,
            status=status,
            duration_ms=duration_ms,
            sanitized_args=sanitized_args,
            result_summary=result_summary,
            error=error,
            failure_category=failure_category,
        )
        if session is not None:
            session.tool_records.append(record)
        harness_tool_calls_total.labels(agent_id=agent_id, tool_name=tool_name, status=status).inc()
        log_fn = logger.info if status == "success" else logger.warning
        log_fn(
            f"[ToolGateway] agent={agent_id} tool={tool_name} status={status} "
            f"duration_ms={duration_ms} trace_id={trace_id} execution_id={execution_id}"
        )


def _run_with_timeout(handler: Callable[..., Any], validated_args: BaseModel, timeout_seconds: float) -> Any:
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(handler, validated_args)
        try:
            return future.result(timeout=timeout_seconds)
        except concurrent.futures.TimeoutError as exc:
            future.cancel()
            raise ToolTimeoutError(f"Tool execution timed out after {timeout_seconds:.2f}s") from exc


def _summarize_result(result: Any) -> str:
    if result is None:
        return "None"
    if isinstance(result, (bool, int, float)):
        return repr(result)
    if isinstance(result, str):
        return result if len(result) <= 120 else f"{result[:117]}..."
    if hasattr(result, "shape"):
        return f"{type(result).__name__}(shape={getattr(result, 'shape', None)})"
    if isinstance(result, (list, dict)):
        return f"{type(result).__name__}(len={len(result)})"
    return type(result).__name__


default_tool_gateway = ToolGateway()


def invoke_tool(tool_name: str, args: dict[str, Any], **kwargs: Any) -> Any:
    """Helper used by agents to execute a tool via the active harness gateway or default gateway."""
    session = get_active_session()
    gateway = session.gateway if session is not None else default_tool_gateway
    return gateway.execute(tool_name, args, **kwargs)
