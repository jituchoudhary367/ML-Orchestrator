"""
ML Orchestrator Configuration — Phase 2
"""
import os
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

    # ── OAuth ──────────────────────────────────────────────────────────────
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""

    # ── LLM ───────────────────────────────────────────────────────────────
    OPENAI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    LLM_MODEL: str = "llama3-70b-8192"
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"

    # ── MLflow ─────────────────────────────────────────────────────────────
    MLFLOW_TRACKING_URI: str = "http://localhost:5000"

    # ── Qdrant (Vector DB / Knowledge Base) ────────────────────────────────
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "ml_orchestrator_runs"

    # ── Storage ────────────────────────────────────────────────────────────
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

    # ── Real-Time Event Infrastructure ────────────────────────────────────
    OUTBOX_POLL_INTERVAL: float = 0.5    # seconds between outbox polls
    EVENT_STREAM_MAX_LEN: int = 50_000  # max Redis Stream length (approximate)
    LOCK_DEFAULT_TTL: int = 300          # seconds for distributed lock TTL
    LOCK_ACQUIRE_TIMEOUT: int = 30       # seconds to wait for lock
    REALTIME_HEARTBEAT_INTERVAL: int = 20  # seconds between SSE heartbeats
    REALTIME_RECONNECT_BACKOFF_MAX: int = 30  # seconds max SSE reconnect delay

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
