"""
Report Service — generates HTML (and optionally PDF) reports for completed projects.
"""
import json
import logging
import os
from datetime import datetime
from typing import Optional

from jinja2 import Template
from sqlalchemy.orm import Session

from config import settings

logger = logging.getLogger(__name__)

REPORT_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>ML Orchestrator — Project Report: {{ project_name }}</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
         background: #0a0f1e; color: #e2e8f0; padding: 2rem; }
  h1 { font-size: 2rem; background: linear-gradient(135deg, #60a5fa, #a78bfa);
       -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 0.5rem; }
  h2 { font-size: 1.25rem; color: #93c5fd; margin: 2rem 0 1rem; border-bottom: 1px solid #1e3a5f; padding-bottom: 0.5rem; }
  .meta { color: #64748b; font-size: 0.875rem; margin-bottom: 2rem; }
  .card { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.08);
          border-radius: 12px; padding: 1.5rem; margin-bottom: 1rem; }
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
  .stat-box { background: rgba(96,165,250,0.08); border: 1px solid rgba(96,165,250,0.2);
               border-radius: 8px; padding: 1rem; }
  .stat-label { font-size: 0.75rem; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; }
  .stat-value { font-size: 1.5rem; font-weight: bold; color: #60a5fa; margin-top: 0.25rem; }
  table { width: 100%; border-collapse: collapse; }
  th { text-align: left; padding: 0.75rem; color: #64748b; font-size: 0.75rem;
       text-transform: uppercase; border-bottom: 1px solid #1e3a5f; }
  td { padding: 0.75rem; border-bottom: 1px solid rgba(255,255,255,0.05); }
  .badge { display: inline-block; padding: 0.2rem 0.6rem; border-radius: 9999px;
           font-size: 0.75rem; font-weight: 600; }
  .badge-green { background: rgba(34,197,94,0.15); color: #4ade80; border: 1px solid rgba(34,197,94,0.3); }
  .badge-blue  { background: rgba(96,165,250,0.15); color: #60a5fa; border: 1px solid rgba(96,165,250,0.3); }
  .footer { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #1e3a5f;
            color: #64748b; font-size: 0.75rem; text-align: center; }
</style>
</head>
<body>

<h1>{{ project_name }}</h1>
<div class="meta">Generated on {{ generated_at }} &bull; ML Orchestrator AI</div>

<h2>Objective</h2>
<div class="card">{{ objective }}</div>

<h2>Overview</h2>
<div class="grid-2">
  <div class="stat-box">
    <div class="stat-label">Best Model</div>
    <div class="stat-value">{{ best_model_name }}</div>
  </div>
  <div class="stat-box">
    <div class="stat-label">{{ metric_name }}</div>
    <div class="stat-value">{{ "%.4f"|format(metric_value) if metric_value else "N/A" }}</div>
  </div>
  <div class="stat-box">
    <div class="stat-label">Problem Type</div>
    <div class="stat-value" style="font-size:1rem">{{ problem_type }}</div>
  </div>
  <div class="stat-box">
    <div class="stat-label">Pipeline Status</div>
    <div class="stat-value" style="font-size:1rem">{{ status }}</div>
  </div>
</div>

<h2>Dataset Summary</h2>
<div class="card">
  <table>
    <tr><th>Property</th><th>Value</th></tr>
    <tr><td>Filename</td><td>{{ dataset_filename }}</td></tr>
    <tr><td>Rows</td><td>{{ dataset_rows }}</td></tr>
    <tr><td>Columns</td><td>{{ dataset_cols }}</td></tr>
    <tr><td>File Type</td><td>{{ dataset_type }}</td></tr>
    <tr><td>Version</td><td>v{{ dataset_version }}</td></tr>
  </table>
</div>

{% if cleaning_summary %}
<h2>Data Cleaning</h2>
<div class="card">
  <table>
    <tr><th>Step</th><th>Detail</th></tr>
    {% for k, v in cleaning_summary.items() %}
    <tr><td>{{ k }}</td><td>{{ v }}</td></tr>
    {% endfor %}
  </table>
</div>
{% endif %}

{% if feature_importances %}
<h2>Top Feature Importances</h2>
<div class="card">
  <table>
    <tr><th>Feature</th><th>Importance</th></tr>
    {% for feat in feature_importances[:10] %}
    <tr>
      <td>{{ feat.feature }}</td>
      <td>{{ "%.4f"|format(feat.importance) }}</td>
    </tr>
    {% endfor %}
  </table>
</div>
{% endif %}

{% if evaluation_report %}
<h2>Evaluation Metrics</h2>
<div class="card">
  <table>
    <tr><th>Metric</th><th>Value</th></tr>
    {% for k, v in evaluation_report.items() %}
    {% if v is not mapping %}
    <tr><td>{{ k }}</td><td>{{ "%.4f"|format(v) if v is number else v }}</td></tr>
    {% endif %}
    {% endfor %}
  </table>
</div>
{% endif %}

{% if plain_english_summary %}
<h2>Model Summary</h2>
<div class="card">{{ plain_english_summary }}</div>
{% endif %}

{% if deployment_url %}
<h2>Deployment</h2>
<div class="card">
  <table>
    <tr><th>Property</th><th>Value</th></tr>
    <tr><td>Endpoint URL</td><td>{{ deployment_url }}</td></tr>
    <tr><td>Docker Image</td><td>{{ docker_image }}</td></tr>
    <tr><td>Stage</td><td><span class="badge badge-green">{{ deployment_stage }}</span></td></tr>
  </table>
</div>
{% endif %}

{% if monitoring_report %}
<h2>Monitoring Summary</h2>
<div class="card">
  <table>
    <tr><th>Metric</th><th>Value</th></tr>
    <tr><td>Drift Detected</td><td>{{ monitoring_report.drift_detected }}</td></tr>
    <tr><td>Drift Score</td><td>{{ "%.4f"|format(monitoring_report.drift_score) if monitoring_report.drift_score else "N/A" }}</td></tr>
    <tr><td>Retrain Recommended</td><td>{{ monitoring_report.retrain_recommended }}</td></tr>
  </table>
</div>
{% endif %}

<div class="footer">ML Orchestrator AI &bull; {{ generated_at }}</div>
</body>
</html>
"""


class ReportService:
    def __init__(self, db: Session):
        self.db = db

    def generate_html_report(self, project_id: str) -> str:
        """Generate and save an HTML report. Returns the file path."""
        from app.database.models.project import Project
        from app.database.models.dataset import Dataset
        from app.database.models.model import MLModel
        from app.database.models.workflow import AgentTask

        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        dataset = (
            self.db.query(Dataset)
            .filter(Dataset.project_id == project_id)
            .order_by(Dataset.created_at.desc())
            .first()
        )

        best_model = (
            self.db.query(MLModel)
            .filter(MLModel.project_id == project_id)
            .order_by(MLModel.primary_metric_value.desc())
            .first()
        )

        monitor_task = (
            self.db.query(AgentTask)
            .filter(
                AgentTask.project_id == project_id,
                AgentTask.agent_name == "monitor",
                AgentTask.status == "done",
            )
            .first()
        )

        monitor_data = {}
        if monitor_task and monitor_task.output_json:
            try:
                monitor_data = json.loads(monitor_task.output_json)
            except Exception:
                pass

        eval_data = {}
        feature_importances = []
        if best_model:
            if best_model.evaluation_json:
                try:
                    eval_data = json.loads(best_model.evaluation_json)
                except Exception:
                    pass
            if best_model.feature_importance_json:
                try:
                    feature_importances = json.loads(best_model.feature_importance_json)
                except Exception:
                    pass

        context = {
            "project_name": project.name,
            "objective": project.objective,
            "status": project.status,
            "problem_type": project.problem_type or "Unknown",
            "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            "best_model_name": best_model.model_name if best_model else "N/A",
            "metric_name": best_model.primary_metric_name if best_model else "N/A",
            "metric_value": best_model.primary_metric_value if best_model else None,
            "dataset_filename": dataset.filename if dataset else "N/A",
            "dataset_rows": dataset.row_count if dataset else "N/A",
            "dataset_cols": dataset.column_count if dataset else "N/A",
            "dataset_type": dataset.file_type if dataset else "csv",
            "dataset_version": dataset.version if dataset else 1,
            "cleaning_summary": {},
            "feature_importances": feature_importances,
            "evaluation_report": eval_data,
            "plain_english_summary": None,
            "deployment_url": best_model.deploy_url if best_model else None,
            "docker_image": best_model.docker_image if best_model else None,
            "deployment_stage": best_model.stage if best_model else None,
            "monitoring_report": monitor_data,
        }

        template = Template(REPORT_TEMPLATE)
        html = template.render(**context)

        reports_dir = os.path.join(settings.STORAGE_DIR, "reports")
        os.makedirs(reports_dir, exist_ok=True)
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"{project_id}_report_{ts}.html"
        filepath = os.path.join(reports_dir, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(html)

        logger.info(f"Report generated: {filepath}")
        return filepath
