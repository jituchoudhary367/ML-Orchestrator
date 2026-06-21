# ML Orchestrator AI — MVP

> **Autonomous ML lifecycle in 9 stages.** Upload a CSV, describe your goal in plain English, and watch the system run data analysis → cleaning → feature engineering → model selection → training → evaluation → deployment → monitoring — automatically.

---

## 🏗️ Architecture

```
frontend/          Next.js 15 + Tailwind v4 (Port 3000)
backend/           FastAPI + LangGraph + SQLite/PostgreSQL (Port 8000)
├── app/agents/    9 autonomous agents (one per pipeline stage)
├── app/ml/        ML engine (preprocessing, features, training, evaluation)
├── app/orchestrator/ Pipeline executor + LangGraph workflow
└── app/api/       REST + SSE endpoints

Infrastructure (Docker):
  PostgreSQL  → persistence
  Redis       → task queue (Celery-ready)
  MLflow      → experiment tracking (Port 5000)
  Qdrant      → vector store (Port 6333)
```

---

## 🚀 Quick Start (Local — No Docker)

### 1. Backend

```powershell
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Open: http://localhost:8000/docs

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open: http://localhost:3000

### 3. Test with the sample dataset

Upload `sample_churn.csv` (1,000 rows, 21 columns) with objective:
> _"Predict customer churn — classify which customers are likely to cancel."_

---

## 🐳 Docker (Full Stack)

```powershell
# Copy env file
copy backend\.env.example backend\.env

# Set your OpenAI key (optional — rule-based mode works without it)
# Edit backend\.env → OPENAI_API_KEY=sk-...

# Launch everything
docker-compose up --build
```

| Service      | URL                        |
|-------------|---------------------------|
| Frontend     | http://localhost:3000      |
| Backend API  | http://localhost:8000/docs |
| MLflow UI    | http://localhost:5000      |
| Qdrant UI    | http://localhost:6333      |

---

## 🤖 The 9 Pipeline Stages

| # | Stage | Agent | What It Does |
|---|-------|-------|-------------|
| 1 | Project Setup | — | Create project, upload CSV |
| 2 | Planning | PlannerAgent | Detect problem type (classification/regression), build execution plan |
| 3 | Data Analysis | AnalystAgent | Schema inference, missing values, outliers, correlations |
| 4 | Cleaning | CleaningAgent | Impute, deduplicate, encode, scale |
| 5 | Feature Engineering | FeatureAgent | Datetime extraction, interaction features, selection |
| 6 | Model Selection | ModelAgent | Choose candidate algorithms based on dataset size |
| 7 | Training | TrainingAgent | RandomizedSearchCV for all candidates, MLflow tracking |
| 8 | Evaluation | EvaluationAgent | Test-set metrics, SHAP feature importance, plain-English summary |
| 9 | Deployment | DeploymentAgent | Generate FastAPI server + Dockerfile, build + run container |
| 10 | Monitoring | MonitoringAgent | KS-test drift detection, performance comparison, retrain trigger |

---

## 🔧 Configuration

Edit `backend/.env`:

```env
OPENAI_API_KEY=sk-...           # Optional — enables LLM-enhanced planning
LLM_MODEL=gpt-4o-mini          # Or: local Ollama model name
LLM_BASE_URL=https://api.openai.com/v1  # Or: http://localhost:11434/v1
DATABASE_URL=sqlite:///./ml_orchestrator.db  # PostgreSQL in Docker
MLFLOW_TRACKING_URI=http://localhost:5000
DRIFT_THRESHOLD=0.1
PERFORMANCE_DROP_THRESHOLD=0.05
```

---

## 📡 Key API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/projects` | Create project |
| POST | `/api/v1/datasets/upload` | Upload CSV |
| POST | `/api/v1/agents/start` | Start pipeline |
| GET | `/api/v1/agents/status/{id}` | Poll status |
| GET | `/api/v1/agents/stream/{id}` | SSE live stream |
| GET | `/api/v1/models/{id}` | Model leaderboard |
| GET | `/api/v1/models/{id}/best` | Best deployed model |
| GET | `/api/v1/monitoring/drift/{id}` | Drift report |
| POST | `/api/v1/monitoring/retrain/{id}` | Trigger retrain |

---

## 📁 Project Structure

```
ML-Orchestrator/
├── backend/
│   ├── main.py                    # FastAPI entry point
│   ├── config.py                  # Settings (pydantic-settings)
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── sample_churn.csv           # Sample dataset for testing
│   └── app/
│       ├── agents/                # 9 pipeline agents
│       ├── api/                   # REST routes
│       ├── database/              # ORM models + sessions
│       ├── llm/                   # LLM client + prompts
│       ├── ml/                    # ML engine
│       │   ├── analysis/          # Profiler, schema detector, outlier detector
│       │   ├── preprocessing/     # Imputer, encoder, scaler
│       │   ├── features/          # Datetime, statistical, selector
│       │   ├── training/          # Trainer, MLflow tracker
│       │   └── evaluation/        # Metrics, SHAP explainer
│       ├── orchestrator/          # Executor, state, LangGraph workflow
│       └── services/              # Business logic layer
├── frontend/
│   ├── app/
│   │   ├── page.tsx               # Project list home
│   │   ├── projects/
│   │   │   ├── new/page.tsx       # Upload + objective form
│   │   │   └── [id]/
│   │   │       ├── page.tsx       # Live pipeline dashboard
│   │   │       ├── results/       # Leaderboard + endpoint
│   │   │       └── monitoring/    # Drift + retrain UI
│   └── lib/
│       ├── api.ts                 # Typed API client
│       └── utils.ts
├── docker-compose.yml             # Full stack in one command
└── sample_churn.csv               # 1,000-row test dataset
```

---

## 🔮 Production Roadmap

- [ ] Celery + Redis for true async task queue
- [ ] SMOTE oversampling for imbalanced datasets  
- [ ] AWS SageMaker / GCP Vertex AI cloud deployment
- [ ] LSTM / Prophet for proper time-series forecasting
- [ ] Real prediction log ingestion for monitoring
- [ ] Multi-user projects with auth (JWT)
- [ ] Optuna deep hyperparameter optimization
- [ ] Model versioning and rollback in the registry
