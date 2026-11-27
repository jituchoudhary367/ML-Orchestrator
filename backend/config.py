"""
ML Orchestrator Configuration — Phase 2
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── App ────────────────────────────────────────────────────────────────
    APP_NAME: str = "ML Orchestrator AI"
    DEBUG: bool = True
    SECRET_KEY: str = "change-me-in-production-super-secret-key"
    FRONTEND_URL: str = "http://localhost:3000"

    # ── Database ───────────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite:///./ml_orchestrator.db"

    # ── Redis / Celery ─────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # ── JWT Auth ───────────────────────────────────────────────────────────
    JWT_SECRET: str = "change-me-jwt-secret-key-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 24

    # ── Encryption (for LLM API keys) ──────────────────────────────────────
    ENCRYPTION_KEY: str = "3kR5mR_uM8mO5M3b6P8W0U2t1P7g9K2n" # Fallback key, should be overridden in .env

    # ── OAuth ──────────────────────────────────────────────────────────────
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""

    # ── LLM ───────────────────────────────────────────────────────────────
    OPENAI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    LLM_MODEL: str = "moonshotai/kimi-k2.6:free"
    LLM_BASE_URL: str = "https://openrouter.ai/api/v1"

    # ── MLflow ─────────────────────────────────────────────────────────────
    MLFLOW_TRACKING_URI: str = "http://localhost:5000"

    # ── Qdrant (Vector DB / Knowledge Base) ────────────────────────────────
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "ml_orchestrator_runs"

    # ── Storage ────────────────────────────────────────────────────────────
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    SUPABASE_BUCKET: str = "ml-orchestrator-storage"
    STORAGE_DIR: str = "./storage"
    UPLOAD_DIR: str = "./storage/uploads"
    CLEANED_DIR: str = "./storage/cleaned"
    FEATURES_DIR: str = "./storage/features"
    MODELS_DIR: str = "./storage/models"
    DEPLOYMENTS_DIR: str = "./storage/deployments"

    # ── CORS ───────────────────────────────────────────────────────────────
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "https://mlorchestrator.netlify.app",
    ]

    # ── Monitoring thresholds ──────────────────────────────────────────────
    DRIFT_THRESHOLD: float = 0.1
    PERFORMANCE_DROP_THRESHOLD: float = 0.05

    # ── Alerting ───────────────────────────────────────────────────────────
    SLACK_WEBHOOK_URL: str = ""
    SES_REGION: str = "us-east-1"
    SES_FROM_EMAIL: str = ""

    # ── AWS (Cloud Deployment) ─────────────────────────────────────────────
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    ECR_REPOSITORY: str = ""
    ECS_CLUSTER: str = ""
    CLOUD_DEPLOY_ENABLED: bool = False

    # ── Feature Flags ─────────────────────────────────────────────────────
    PROMETHEUS_ENABLED: bool = False
    KNOWLEDGE_BASE_ENABLED: bool = True

    # ── Adaptive Data Engine ───────────────────────────────────────────────
    # Maximum fraction of available RAM the engine may safely use (0.0–1.0).
    # Default 0.80 leaves headroom for the OS and other processes.
    DATA_ENGINE_MEMORY_THRESHOLD: float = 0.80

    # Datasets whose estimated in-memory size exceeds this MB threshold will
    # be processed with Dask instead of Polars.  Default: 2 GB.
    DATA_ENGINE_DASK_MIN_MB: float = 2048.0

    # Rows sampled during lightweight profiling.  Increasing this improves
    # cardinality/null estimates but also increases profile time.
    DATA_ENGINE_SAMPLE_ROWS: int = 10_000

    # Target partition size for Dask dataframes (MB).
    DATA_ENGINE_DASK_PARTITION_MB: float = 128.0

    # Overhead multiplier applied to raw memory estimate to account for
    # intermediate copies during transformations (e.g. encoding, scaling).
    DATA_ENGINE_OVERHEAD_FACTOR: float = 2.5

    # When True, allow the engine to downsample the dataset to
    # DATA_ENGINE_SAMPLE_ROWS before passing to agents (for very large files
    # where Dask is also impractical in the current environment).
    DATA_ENGINE_ALLOW_SAMPLING: bool = True

    # ── Real-Time Event Infrastructure ────────────────────────────────────
    OUTBOX_POLL_INTERVAL: float = 0.5    # seconds between outbox polls
    EVENT_STREAM_MAX_LEN: int = 50_000  # max Redis Stream length (approximate)
    LOCK_DEFAULT_TTL: int = 300          # seconds for distributed lock TTL
    LOCK_ACQUIRE_TIMEOUT: int = 30       # seconds to wait for lock
    REALTIME_HEARTBEAT_INTERVAL: int = 20  # seconds between SSE heartbeats
    REALTIME_RECONNECT_BACKOFF_MAX: int = 30  # seconds max SSE reconnect delay

    # ── Production Hardening Limits ───────────────────────────────────────
    MAX_UPLOAD_BYTES: int = 100 * 1024 * 1024  # 100 MB dataset upload cap
    MAX_JSON_BODY_BYTES: int = 10 * 1024 * 1024  # 10 MB API JSON payload cap
    ALLOW_INSECURE_DEV_DEFAULTS: bool = True

    def validate_security_config(self) -> list[str]:
        """Return list of insecure configuration warnings (blocks insecure defaults in strict production)."""
        warnings: list[str] = []
        if "change-me" in self.JWT_SECRET:
            warnings.append("JWT_SECRET uses insecure default placeholder.")
        if "change-me" in self.SECRET_KEY:
            warnings.append("SECRET_KEY uses insecure default placeholder.")
        if self.ENCRYPTION_KEY == "3kR5mR_uM8mO5M3b6P8W0U2t1P7g9K2n":
            warnings.append("ENCRYPTION_KEY uses default fallback value.")
        if not self.DEBUG and not self.ALLOW_INSECURE_DEV_DEFAULTS and warnings:
            raise RuntimeError(
                "Refusing to start in production mode with insecure default secrets: "
                + "; ".join(warnings)
            )
        return warnings

    def get_storage_path(self, subdir: str) -> Path:
        path = Path(subdir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def ensure_dirs(self):
        for d in [
            self.STORAGE_DIR,
            self.UPLOAD_DIR,
            self.CLEANED_DIR,
            self.FEATURES_DIR,
            self.MODELS_DIR,
            self.DEPLOYMENTS_DIR,
            f"{self.STORAGE_DIR}/reports",
            f"{self.STORAGE_DIR}/report_schedules",
        ]:
            Path(d).mkdir(parents=True, exist_ok=True)


settings = Settings()
