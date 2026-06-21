"""
ML Orchestrator Configuration
Loads all settings from environment variables / .env file.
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

    # ── Database ───────────────────────────────────────────────────────────
    # Default: SQLite for dev; override with PostgreSQL in docker-compose
    DATABASE_URL: str = "sqlite:///./ml_orchestrator.db"

    # ── Redis / Celery ─────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # ── LLM ───────────────────────────────────────────────────────────────
    # Set OPENAI_API_KEY for GPT models.
    # Set GROQ_API_KEY for Groq models (e.g. llama3-70b-8192)
    # Set OPENROUTER_API_KEY for OpenRouter models.
    # Set LLM_BASE_URL to http://localhost:11434/v1 for local Ollama.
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
    ]

    # ── Monitoring thresholds ──────────────────────────────────────────────
    DRIFT_THRESHOLD: float = 0.1      # KS-test statistic threshold
    PERFORMANCE_DROP_THRESHOLD: float = 0.05  # 5% accuracy drop triggers alert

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
        ]:
            Path(d).mkdir(parents=True, exist_ok=True)


settings = Settings()
