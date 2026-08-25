"""
Cloud Deployer — AWS ECS/Fargate deployment with rollback support.
Falls back gracefully if AWS credentials are not configured.
"""
import logging
import subprocess
from pathlib import Path

from config import settings

logger = logging.getLogger(__name__)


K8S_DEPLOYMENT_TEMPLATE = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ service_name }}
  labels:
    app: {{ service_name }}
spec:
  replicas: 2
  selector:
    matchLabels:
      app: {{ service_name }}
  template:
    metadata:
      labels:
        app: {{ service_name }}
    spec:
      containers:
      - name: model-api
        image: {{ image_uri }}
        ports:
        - containerPort: 8080
        env:
        - name: MODEL_PATH
          value: "/models/model.pkl"
        resources:
          requests:
            memory: "512Mi"
            cpu: "250m"
          limits:
            memory: "1Gi"
            cpu: "500m"
        readinessProbe:
          httpGet:
            path: /health
            port: 8080
          initialDelaySeconds: 10
          periodSeconds: 5
---
apiVersion: v1
kind: Service
metadata:
  name: {{ service_name }}-svc
spec:
  selector:
    app: {{ service_name }}
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8080
  type: LoadBalancer
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: {{ service_name }}-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: {{ service_name }}
  minReplicas: 1
  maxReplicas: 5
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
"""


class AWSDeployer:
    """
    Deploys model inference APIs to AWS ECS/Fargate.
    Generates K8s manifests as a portable alternative.
    """

    def is_configured(self) -> bool:
        return bool(
            settings.AWS_ACCESS_KEY_ID
            and settings.ECR_REPOSITORY
            and settings.ECS_CLUSTER
            and settings.CLOUD_DEPLOY_ENABLED
        )

    def build_and_push_image(
        self,
        model_path: str,
        project_id: str,
        version: int,
    ) -> str | None:
        """Build Docker image and push to ECR. Returns image URI or None."""
        if not self.is_configured():
            logger.info("AWS not configured — skipping ECR push")
            return None

        try:
            import boto3
            image_tag = f"{project_id}-v{version}"
            image_uri = f"{settings.ECR_REPOSITORY}:{image_tag}"

            # Get ECR login token
            ecr = boto3.client("ecr", region_name=settings.AWS_REGION)
            token = ecr.get_authorization_token()
            token["authorizationData"][0]["proxyEndpoint"]

            logger.info(f"Building Docker image: {image_uri}")
            # Docker build (assumes Dockerfile exists in DEPLOYMENTS_DIR)
            deploy_dir = Path(settings.DEPLOYMENTS_DIR) / project_id
            deploy_dir.mkdir(parents=True, exist_ok=True)
            self._write_inference_dockerfile(deploy_dir, model_path)

            subprocess.run(
                ["docker", "build", "-t", image_uri, str(deploy_dir)],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["docker", "push", image_uri],
                check=True,
                capture_output=True,
            )
            logger.info(f"Pushed image: {image_uri}")
            return image_uri
        except Exception as e:
            logger.error(f"ECR push failed: {e}")
            return None

    def deploy_to_ecs(
        self,
        image_uri: str,
        service_name: str,
        project_id: str,
        version: int,
    ) -> str | None:
        """Create/update ECS Fargate service. Returns service ARN or None."""
        if not self.is_configured():
            return None

        try:
            import boto3
            ecs = boto3.client("ecs", region_name=settings.AWS_REGION)

            task_def = ecs.register_task_definition(
                family=service_name,
                networkMode="awsvpc",
                requiresCompatibilities=["FARGATE"],
                cpu="256",
                memory="512",
                containerDefinitions=[
                    {
                        "name": "model-api",
                        "image": image_uri,
                        "portMappings": [{"containerPort": 8080, "protocol": "tcp"}],
                        "essential": True,
                    }
                ],
            )
            task_def_arn = task_def["taskDefinition"]["taskDefinitionArn"]

            # Try update, create if not exists
            try:
                ecs.update_service(
                    cluster=settings.ECS_CLUSTER,
                    service=service_name,
                    taskDefinition=task_def_arn,
                    forceNewDeployment=True,
                )
            except ecs.exceptions.ServiceNotFoundException:
                ecs.create_service(
                    cluster=settings.ECS_CLUSTER,
                    serviceName=service_name,
                    taskDefinition=task_def_arn,
                    desiredCount=1,
                    launchType="FARGATE",
                )

            logger.info(f"ECS service deployed: {service_name}")
            return task_def_arn
        except Exception as e:
            logger.error(f"ECS deploy failed: {e}")
            return None

    def generate_k8s_manifests(
        self,
        service_name: str,
        image_uri: str,
        project_id: str,
    ) -> str:
        """Generate Kubernetes manifest YAML and save to disk. Returns file path."""
        from jinja2 import Template
        manifest = Template(K8S_DEPLOYMENT_TEMPLATE).render(
            service_name=service_name,
            image_uri=image_uri,
        )
        deploy_dir = Path(settings.DEPLOYMENTS_DIR) / project_id
        deploy_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = deploy_dir / "k8s-manifest.yaml"
        manifest_path.write_text(manifest)
        
        from app.services.storage_service import StorageService
        StorageService().upload_file(str(manifest_path))
        
        logger.info(f"K8s manifest written: {manifest_path}")
        return str(manifest_path)

    def get_deployment_status(self, service_name: str) -> dict:
        """Get live ECS service status."""
        if not self.is_configured():
            return {"status": "local", "note": "Cloud deploy not configured"}
        try:
            import boto3
            ecs = boto3.client("ecs", region_name=settings.AWS_REGION)
            response = ecs.describe_services(
                cluster=settings.ECS_CLUSTER,
                services=[service_name],
            )
            svc = response["services"][0] if response["services"] else {}
            return {
                "status": svc.get("status", "unknown"),
                "running_count": svc.get("runningCount", 0),
                "desired_count": svc.get("desiredCount", 0),
                "pending_count": svc.get("pendingCount", 0),
            }
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _write_inference_dockerfile(self, deploy_dir: Path, model_path: str):
        """Write a minimal Dockerfile for the inference API."""
        dockerfile = f"""FROM python:3.11-slim
WORKDIR /app
RUN pip install fastapi uvicorn scikit-learn xgboost lightgbm joblib pandas numpy --no-cache-dir
COPY . .
ENV MODEL_PATH={model_path}
EXPOSE 8080
CMD ["uvicorn", "inference_app:app", "--host", "0.0.0.0", "--port", "8080"]
"""
        (deploy_dir / "Dockerfile").write_text(dockerfile)


# Singleton
aws_deployer = AWSDeployer()
