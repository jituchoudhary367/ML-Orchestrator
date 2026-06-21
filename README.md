# ML Orchestrator AI 🚀

> **Autonomous ML lifecycle in 9+ stages.** Upload a dataset (CSV, Excel, Parquet, JSON), describe your goal in plain English, and watch the system run data analysis → cleaning → feature engineering → model selection → training → evaluation → deployment → monitoring — automatically. 
> 
> *Now featuring Phase 2 production hardening: Auth, RBAC, Cloud Deployment, RAG Knowledge Base, Self-Healing Agents, and a complete 10-page React/Next.js interface.*

---

## 🏗️ Architecture

```text
frontend/          Next.js 15 + Tailwind v4 (Port 3000)
backend/           FastAPI + LangGraph + SQLAlchemy (Port 8000)
├── app/agents/    11 autonomous agents (including Reviewer & Self-Healer)
├── app/ml/        ML engine (preprocessing, features, training, evaluation)
├── app/orchestrator/ Pipeline executor + LangGraph workflow + Celery Workers
└── app/api/       REST + SSE endpoints + Auth + RBAC

Infrastructure (Docker Compose):
  PostgreSQL  → Data persistence
  Redis       → Task queue (Celery) & Rate Limiting
  MLflow      → Experiment tracking (Port 5000)
  Qdrant      → RAG Vector store / Knowledge Base (Port 6333)
```

---

## ✨ Phase 2 Features

This repository has been upgraded from a simple MVP to a **Production-Ready ML Platform**:

*   **🛡️ Security & Auth**: Full JWT Authentication, Role-Based Access Control (Admin, Team Lead, Developer), OAuth (Google/GitHub), API keys, Rate Limiting, and Audit Logging.
*   **🩺 Self-Healing Pipeline**: A dedicated `SelfHealer` agent automatically detects pipeline failures, parses stack traces, and applies code-fixes (up to a configured retry limit).
*   **✅ Reviewer Agent**: A strict `ReviewerAgent` enforces quality gates before and after model deployment. Team leads can override blocks in the UI.
*   **☁️ Cloud Deployment**: Native integration with AWS (ECS, ECR). Automatically containerizes and pushes models to cloud infrastructure. 
*   **📚 RAG Knowledge Base**: Historical pipeline runs are embedded into Qdrant to power a semantic "similar past runs" search during the planning phase.
*   **🔔 Notifications & Alerts**: Real-time event notifications via WebSockets, Slack Webhooks, and AWS SES emails based on customizable Alert Rules (e.g., *alert if Data Drift > 0.2*).
*   **📊 HTML Reporting**: Generates comprehensive, downloadable Jinja2 HTML reports summarizing model performance, SHAP feature importance, and drift metrics.
*   **🌐 Comprehensive UI**: A stunning, dark-mode 10-page Next.js dashboard covering Projects, Datasets, Workflows, Experiments, Model Registry, Deployments, Monitoring, Reports, and Settings.

---

## 🚀 Quick Start (Docker - Recommended)

The easiest way to launch the entire stack (Frontend, Backend, DB, MLflow, Qdrant, Redis) is via Docker Compose.

```bash
# 1. Copy env file
cp backend/.env.example backend/.env
# Note: Configure GROQ_API_KEY or OPENAI_API_KEY in the .env file

# 2. Launch everything
docker-compose up --build
```

| Service      | URL                        |
|-------------|---------------------------|
| Frontend UI  | http://localhost:3000      |
| Backend API  | http://localhost:8000/docs |
| MLflow UI    | http://localhost:5000      |
| Qdrant UI    | http://localhost:6333      |

---

## 💻 Local Development (Without Docker)

### 1. Backend

```bash
cd backend
pip install -r requirements.txt

# Start Redis and Postgres locally, or use SQLite (configured in .env)
# Start Celery worker:
celery -A app.celery_app worker --loglevel=info

# Start FastAPI server:
uvicorn main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

---

## 🤖 The Autonomous Agents

| # | Agent | What It Does |
|---|-------|-------------|
| 1 | **PlannerAgent** | Detects problem type, queries Knowledge Base for similar past runs, builds execution plan. |
| 2 | **AnalystAgent** | Schema inference, missing values detection, outlier analysis, correlation matrices. |
| 3 | **CleaningAgent** | Imputes, deduplicates, encodes categorical variables, and scales features. |
| 4 | **FeatureAgent** | Datetime extraction, interaction features, automated feature selection. |
| 5 | **ModelAgent** | Chooses candidate algorithms based on dataset size and MLflow history. |
| 6 | **TrainingAgent** | RandomizedSearchCV for all candidates, logs metrics and artifacts to MLflow. |
| 7 | **EvaluationAgent** | Test-set metrics, SHAP feature importance, plain-English summary. |
| 8 | **ReviewerAgent** | Strict quality gates. Validates model metrics before allowing deployment. |
| 9 | **DeploymentAgent** | Generates FastAPI server + Dockerfile, pushes to AWS ECR/ECS or runs locally. |
| 10 | **MonitoringAgent** | KS-test drift detection, performance comparison, triggers retraining. |
| 11 | **SelfHealer** | *Background Agent:* Diagnoses pipeline crashes and dynamically rewrites state logic to recover. |

---

## 🔧 Key Environment Variables

Edit `backend/.env` to configure external integrations:

```env
# LLM Provider (Groq, OpenRouter, OpenAI, local Ollama)
GROQ_API_KEY="your-api-key"
LLM_MODEL="llama-3.3-70b-versatile"

# Cloud Deployment (AWS)
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_REGION="us-east-1"
CLOUD_DEPLOY_ENABLED=false

# Alerting
SLACK_WEBHOOK_URL=
SES_FROM_EMAIL=
```

---

## 📡 Core API Modules

The API has been heavily expanded in Phase 2:
*   **`/auth`**: JWT Login, Registration, OAuth, API Key Generation
*   **`/projects`**: Create & manage ML projects
*   **`/datasets`**: Upload CSV/Excel/Parquet/JSON with versioning & hashing
*   **`/agents`**: Trigger pipelines and stream SSE logs
*   **`/models`**: Model Registry (Promote/Rollback between Dev/Staging/Prod)
*   **`/deployments`**: View active prediction endpoints
*   **`/monitoring`**: Drift reports, performance metrics, and retrain triggers
*   **`/alerts`**: Manage metric thresholds and notification channels
*   **`/reports`**: Generate and download HTML project summaries

---

## 🧪 Testing

A comprehensive Pytest suite is included for the backend API and Agents.

```bash
cd backend
pytest tests/
```

---

## 📄 License
MIT
