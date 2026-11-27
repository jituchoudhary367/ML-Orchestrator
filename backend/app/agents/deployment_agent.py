"""
Deployment Agent (Stage 9)
- Wraps best model in a FastAPI /predict endpoint
- Generates a Dockerfile for the model server
- Builds Docker image locally
- Runs container locally (port 8100+)
- Cloud deploy: stubbed with clear TODO hooks

MVP scope: local Docker only.
TODO (cloud deploy): AWS SageMaker / GCP Vertex / Azure ML endpoint.
"""
import logging
import subprocess
import time
from pathlib import Path

from sqlalchemy.orm import Session

from app.harness.tool_gateway import invoke_tool
from app.orchestrator.state import MLState
from config import settings

logger = logging.getLogger(__name__)

DEPLOY_PORT_BASE = 8100   # Model servers start at 8100, increment per project


class DeploymentAgent:
    name = "deployer"

    def __init__(self, db: Session | None = None):
        self.db = db

    def run(self, state: MLState) -> MLState:
        logger.info("[DeploymentAgent] Starting model deployment...")

        if not state.best_model_path:
            raise ValueError("No best model path found. Run TrainingAgent first.")

        project_id = state.project_id
        model_path = state.best_model_path
        feature_names = state.selected_features or []
        problem_type = state.problem_type or "classification"

        deploy_dir = Path(settings.DEPLOYMENTS_DIR) / project_id

        # ── 1. Generate FastAPI prediction server via ToolGateway ──────────
        server_code = self._generate_server_code(model_path, feature_names, problem_type)
        server_path = deploy_dir / "server.py"
        invoke_tool("artifact_write_text", {"path": str(server_path), "content": server_code})

        # ── 2. Generate requirements for model server ──────────────────────
        reqs = self._generate_requirements()
        invoke_tool("artifact_write_text", {"path": str(deploy_dir / "requirements.txt"), "content": reqs})

        # ── 3. Generate Dockerfile ─────────────────────────────────────────
        dockerfile = self._generate_dockerfile()
        invoke_tool("artifact_write_text", {"path": str(deploy_dir / "Dockerfile"), "content": dockerfile})

        # Copy model & preprocessor artifacts via ToolGateway
        invoke_tool("artifact_copy", {"src_path": model_path, "dst_path": str(deploy_dir / "model.joblib")})

        if state.preprocessor_path and Path(state.preprocessor_path).exists():
            invoke_tool(
                "artifact_copy",
                {"src_path": state.preprocessor_path, "dst_path": str(deploy_dir / "preprocessor.joblib")},
            )

        # ── 4. Build Docker image via ToolGateway ──────────────────────────
        image_tag = f"ml-orchestrator-{project_id[:8]}:latest"
        build_success = False

        try:
            build_res = invoke_tool(
                "docker_build",
                {"image_tag": image_tag, "deploy_dir": str(deploy_dir), "timeout_seconds": 120},
            )
            if not build_res.get("available", True):
                logger.warning("Docker not found. Skipping container build.")
            elif build_res.get("returncode") == 0:
                build_success = True
                logger.info(f"Docker image built: {image_tag}")
            else:
                logger.warning(f"Docker build failed: {build_res.get('stderr', '')[:500]}")
        except Exception as e:
            logger.warning(f"Docker build error: {e}")

        # ── 5. Run container locally via ToolGateway ───────────────────────
        deploy_url = None
        deploy_status = "not_started"
        container_id = None

        if build_success:
            port = self._get_available_port(project_id)
            try:
                run_res = invoke_tool(
                    "docker_run",
                    {
                        "image_tag": image_tag,
                        "container_name": f"ml-orch-{project_id[:8]}",
                        "host_port": port,
                        "container_port": 8000,
                        "timeout_seconds": 30,
                    },
                )
                if run_res.get("returncode") == 0:
                    container_id = run_res.get("container_id")
                    deploy_url = f"http://localhost:{port}"
                    deploy_status = "running"
                    logger.info(f"Container started: {container_id} → {deploy_url}")
                    time.sleep(2)
                else:
                    deploy_status = "failed"
                    logger.warning(f"Docker run failed: {run_res.get('stderr', '')[:200]}")
            except Exception as e:
                deploy_status = "failed"
                logger.warning(f"Docker run error: {e}")
        else:
            deploy_url = f"http://localhost:{DEPLOY_PORT_BASE}"
            deploy_status = "docker_unavailable"

        # ── TODO: Cloud deploy (future integration points) ────────────────
        # TODO: AWS SageMaker: boto3 sagemaker.create_endpoint(...)
        # TODO: GCP Vertex AI: google.cloud.aiplatform.Model.deploy(...)
        # TODO: Azure ML: azure.ai.ml endpoint deployment
        # TODO: Kubernetes: kubectl apply -f deployment.yaml

        # ── Update DB model record via ToolGateway ─────────────────────────
        if self.db and state.best_model_id:
            try:
                invoke_tool(
                    "db_update_model",
                    {
                        "db": self.db,
                        "model_id": state.best_model_id,
                        "updates": {
                            "docker_image": image_tag if build_success else None,
                            "deploy_url": deploy_url,
                            "status": "production",
                        },
                    },
                )
            except Exception as e:
                logger.warning(f"Could not update deployment info in DB: {e}")

        state.deployment_url = deploy_url
        state.docker_image = image_tag if build_success else None
        state.deployment_status = deploy_status

        state.agent_outputs[self.name] = {
            "deploy_url": deploy_url,
            "docker_image": image_tag if build_success else None,
            "deployment_status": deploy_status,
            "container_id": container_id,
            "predict_endpoint": f"{deploy_url}/predict" if deploy_url else None,
            "server_code_path": str(server_path),
            "dockerfile_path": str(deploy_dir / "Dockerfile"),
            "cloud_deploy": "TODO — see deployment_agent.py for integration hooks",
        }

        logger.info(
            f"[DeploymentAgent] Done. Status: {deploy_status}. URL: {deploy_url}"
        )
        return state

    def _get_available_port(self, project_id: str) -> int:
        """Simple hash-based port assignment to avoid collisions."""
        return DEPLOY_PORT_BASE + (hash(project_id) % 100)

    def _generate_server_code(
        self, model_path: str, feature_names: list[str], problem_type: str
    ) -> str:
        return f'''"""
Auto-generated FastAPI prediction server for ML Orchestrator deployment.
Model: {Path(model_path).stem}
Problem type: {problem_type}
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Any, Optional
import joblib
import numpy as np
import pandas as pd
from pathlib import Path

app = FastAPI(title="ML Orchestrator — Model Server")

# Load model on startup
model = joblib.load("model.joblib")
preprocessor = None
preprocessor_path = Path("preprocessor.joblib")
if preprocessor_path.exists():
    preprocessor = joblib.load(preprocessor_path)

FEATURE_NAMES = {feature_names}
PROBLEM_TYPE = "{problem_type}"


class PredictRequest(BaseModel):
    features: dict  # column_name → value


class PredictResponse(BaseModel):
    prediction: Any
    probability: Optional[float] = None
    problem_type: str
    model: str


@app.get("/health")
def health():
    return {{"status": "ok"}}


@app.post("/predict", response_model=PredictResponse)
def predict(request: PredictRequest):
    try:
        # Build feature vector in correct order
        row = {{}}
        for feat in FEATURE_NAMES:
            row[feat] = request.features.get(feat, 0)

        df = pd.DataFrame([row])
        X = df.values

        prediction = model.predict(X)[0]
        probability = None

        if PROBLEM_TYPE == "classification" and hasattr(model, "predict_proba"):
            probs = model.predict_proba(X)[0]
            probability = float(np.max(probs))

        return PredictResponse(
            prediction=prediction.item() if hasattr(prediction, "item") else prediction,
            probability=probability,
            problem_type=PROBLEM_TYPE,
            model=type(model).__name__,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
'''

    def _generate_requirements(self) -> str:
        return """fastapi>=0.110.0
uvicorn>=0.27.0
pandas>=2.0.0
numpy>=1.26.0
scikit-learn>=1.4.0
xgboost>=2.0.0
lightgbm>=4.0.0
joblib>=1.3.0
pydantic>=2.0.0
"""

    def _generate_dockerfile(self) -> str:
        return """FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
"""
