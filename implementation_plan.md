# ML Orchestrator AI — MVP Implementation Plan

## Current State Assessment

The workspace has a **partial scaffold** with ~10% implementation:

| Layer | Status | Details |
|-------|--------|---------|
| **Agents** | ~20% | `PlannerAgent` + `AnalystAgent` have real code; 5 others are empty files |
| **ML Engine** | ~15% | `analysis/` has 5 modules; `preprocessing/`, `features/`, `training/`, `evaluation/` are empty |
| **Orchestrator** | ~25% | `MLWorkflowState` exists (partial fields), LangGraph wires planner→analyst only |
| **API** | 0% | All route files empty, no FastAPI app configured |
| **Database** | 0% | All model/session/base files empty |
| **Schemas** | 0% | All Pydantic schema files empty |
| **Services** | 0% | All service files empty |
| **LLM** | ~10% | Prompt templates exist, client.py is empty |
| **Frontend** | 0% | Default Next.js template, no custom pages |
| **Infra** | 0% | No Docker, no docker-compose, no .env, no Celery, no alembic |
| **Missing agents** | 0% | No `deployment_agent.py` or `monitoring_agent.py` files at all |

---

## User Review Required

> [!IMPORTANT]
> **MVP Simplifications for Feasibility** — Given the enormous scope (10 stages, 8+ agents, full-stack, Docker infra), the following simplifications are proposed to deliver a working, demoable MVP:

1. **SQLite instead of PostgreSQL for initial dev** — We can swap to PostgreSQL via Docker later, but SQLite lets us start immediately without Docker as a hard dependency for development. Docker Compose will include PostgreSQL for the "one-command" production setup.

2. **In-process background tasks instead of Celery+Redis for Phase 1** — FastAPI's `BackgroundTasks` + `asyncio` for the initial wiring. The Celery+Redis layer will be added in a later phase and wired into Docker Compose. This avoids blocking on infrastructure setup.

3. **LLM calls are optional / gracefully degraded** — The planner already uses keyword heuristics. We'll structure all agents to work without an LLM if `OPENAI_API_KEY` is not configured, using rule-based fallbacks. When configured, agents use LLM for enhanced intelligence.

4. **Qdrant vector DB** — Will be included in Docker Compose but the knowledge base integration is minimal for MVP (stores run summaries as embeddings, retrievable by planner for future runs).

5. **MLflow** — Will run via Docker Compose. Training agent logs experiments there. If MLflow is not available, falls back to local file-based tracking.

6. **Evidently AI for drift** — Will compute drift reports comparing training vs simulated production distributions. Real production monitoring requires an actual deployed model receiving traffic.

7. **Docker deployment agent** — Generates a Dockerfile and FastAPI wrapper for the model. Builds the image locally. Does NOT push to cloud registries (stubbed as TODO).

> [!WARNING]
> **Typo in existing code**: The file `clearning_agent.py` has a typo — should be `cleaning_agent.py`. Will rename.

## Open Questions

1. **LLM Provider** — The spec says "GPT or Llama (configurable via .env)". Do you have an OpenAI API key ready, or should I configure it for a local Ollama setup as the default? Either way, the system will work without an LLM via heuristic fallbacks.

2. **ShadCN UI** — The frontend spec requests ShadCN. The project uses Next.js 16 + Tailwind v4. I'll initialize ShadCN during setup. Confirm this is acceptable.

3. **Dataset for testing** — I'll include a sample `telco_churn.csv` dataset in the repo for demo/testing. Acceptable?

---

## Proposed Changes

The implementation is organized into **8 phases**, each producing a testable increment.

---

### Phase 1: Foundation — Config, Database, Schemas

Set up the core infrastructure layer that everything else depends on.

#### [MODIFY] [config.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/config.py)
- Pydantic `Settings` class with all env vars: `DATABASE_URL`, `REDIS_URL`, `OPENAI_API_KEY`, `MLFLOW_TRACKING_URI`, `QDRANT_URL`, `STORAGE_DIR`, `SECRET_KEY`
- `.env` file loading via `pydantic-settings`

#### [NEW] [.env](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/.env)
- Template with all configuration variables and sensible defaults

#### [MODIFY] [base.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/base.py)
- SQLAlchemy `Base` declarative model, table registry

#### [MODIFY] [session.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/session.py)
- Engine creation, `SessionLocal`, `get_db` dependency

#### [MODIFY] [project.py (DB model)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/models/project.py)
- `projects` table: id, name, objective, status, dataset_id, created_at, updated_at

#### [MODIFY] [dataset.py (DB model)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/models/dataset.py)
- `datasets` table: id, project_id, file_path, file_name, columns_json, statistics_json, created_at

#### [MODIFY] [experiment.py (DB model)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/models/experiment.py)
- `experiments` table: id, project_id, model_name, parameters_json, metrics_json, created_at

#### [NEW] [model.py (DB model)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/models/model.py)
- `models` table: id, experiment_id, project_id, version, file_path, accuracy, status (staging/production), created_at

#### [MODIFY] [workflow.py (DB model)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/models/workflow.py)
- `agent_tasks` table: id, project_id, agent_name, status, input_json, output_json, logs, started_at, completed_at, error

#### [NEW] [__init__.py (DB models)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/database/models/__init__.py)
- Import all models for Alembic discovery

#### All 5 Pydantic schema files:
- `project.py`: `ProjectCreate`, `ProjectResponse`, `ProjectStatus`
- `dataset.py`: `DatasetUploadResponse`, `DatasetAnalysis`
- `experiment.py`: `ExperimentResponse`, `LeaderboardEntry`
- `workflow.py`: `AgentStatus`, `PipelineStatus`, `StageStatus`
- `auth.py`: `UserStub` (placeholder for future auth)

---

### Phase 2: Backend Core — FastAPI App, API Routes, Services

#### [MODIFY] [main.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/main.py)
- Full FastAPI application with CORS, lifespan (DB init), router includes, static file serving

#### [MODIFY] [router.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/api/router.py)
- Master APIRouter aggregating all sub-routers under `/api/v1/`

#### [MODIFY] [projects.py (API)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/api/projects.py)
- `POST /api/v1/projects` — create project
- `GET /api/v1/projects/{id}` — get project + status
- `DELETE /api/v1/projects/{id}` — delete project
- `GET /api/v1/projects` — list all projects

#### [MODIFY] [datasets.py (API)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/api/datasets.py)
- `POST /api/v1/datasets/upload` — CSV upload with file validation
- `GET /api/v1/datasets/{id}/analysis` — get Stage-3 report

#### [MODIFY] [workflows.py (API)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/api/workflows.py)
- `POST /api/v1/agents/start` — kick off orchestrator
- `GET /api/v1/agents/status/{project_id}` — per-stage status (SSE endpoint for live streaming)

#### [MODIFY] [experiments.py (API)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/api/experiments.py)
- `GET /api/v1/models/{project_id}` — leaderboard + winner
- `POST /api/v1/models/{id}/deploy` — trigger deployment

#### [NEW] [monitoring.py (API)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/api/monitoring.py)
- `GET /api/v1/monitoring/drift/{project_id}` — drift report
- `GET /api/v1/monitoring/performance/{project_id}` — perf metrics
- `POST /api/v1/monitoring/retrain/{project_id}` — retrain trigger

#### All 4 service files:
- `project_service.py`: CRUD + status aggregation
- `dataset_service.py`: File handling + validation
- `workflow_service.py`: Orchestrator dispatch + status queries
- `experiment_service.py`: Leaderboard queries

---

### Phase 3: Orchestrator Engine — LangGraph FSM + State

#### [MODIFY] [state.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/orchestrator/state.py)
- Full `MLState` with all fields from spec: `project_id`, `dataset_path`, `objective`, `problem_type`, `target_column`, `analysis_result`, `cleaned_dataset_path`, `feature_set_path`, `candidate_models`, `training_results`, `best_model_id`, `evaluation_report`, `deployment_url`, `monitoring_report`, `status`, `current_stage`, `error_log`

#### [MODIFY] [workflow.py (orchestrator)](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/orchestrator/workflow.py)
- Full 9-stage LangGraph `StateGraph`: planner → analyst → cleaner → feature_engineer → model_selector → trainer → evaluator → deployer → monitor
- Conditional edges for retry logic
- Error handling at each node transition

#### [MODIFY] [executor.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/orchestrator/executor.py)
- `PipelineExecutor` class: runs the graph, persists state to DB after each stage, handles retries, updates `agent_tasks` rows

#### [NEW] [task_manager.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/orchestrator/task_manager.py)
- Manages background pipeline runs, provides status queries, handles cancellation

---

### Phase 4: All 8 Agents — Real ML Logic

#### [MODIFY] [planner_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/planner_agent.py)
- Enhanced with LLM call (optional), adds deployment + monitoring to execution plan
- Persists plan to DB

#### [MODIFY] [analyst_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/analyst_agent.py)
- Add correlation analysis, class imbalance detection
- Generate human-readable data report
- Fix `DatasetRecommendations` call (current code uses wrong key names)

#### [RENAME+MODIFY] clearning_agent.py → [cleaning_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/cleaning_agent.py)
- Handle missing values (median for numeric, mode for categorical)
- Encode categoricals (LabelEncoder / OneHotEncoder based on cardinality)
- Remove duplicates
- Scale numeric columns (StandardScaler)
- Save cleaned dataset to disk
- Output: summary of changes

#### [MODIFY] [feature_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/feature_agent.py)
- Derive datetime features (year, month, day, day_of_week, hour)
- Create interaction features for top-correlated numerics
- Polynomial features (degree=2 for top features)
- Basic feature selection (variance threshold + correlation filter)
- Save feature set to disk

#### [MODIFY] [model_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/model_agent.py)
- Detect problem type from state
- Propose candidates based on dataset size + problem type:
  - Classification: LogisticRegression, RandomForest, XGBoost, LightGBM
  - Regression: LinearRegression, RandomForest, XGBoost, LightGBM
- Return ordered list with rationale

#### [MODIFY] [training_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/training_agent.py)
- Train each candidate model
- `RandomizedSearchCV` for hyperparameter tuning
- Log every run to MLflow (params + metrics)
- Cross-validation scoring
- Output: leaderboard + best model artifact saved via joblib

#### [MODIFY] [evaluation_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/evaluation_agent.py)
- Classification metrics: Accuracy, Precision, Recall, F1, ROC-AUC, confusion matrix
- Regression metrics: RMSE, MAE, R²
- SHAP feature importance (TreeExplainer for tree models, KernelExplainer fallback)
- Plain-English explanation of top features

#### [NEW] [deployment_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/deployment_agent.py)
- Generate a FastAPI `POST /predict` endpoint wrapper
- Generate a Dockerfile for the model server
- Build Docker image locally (`subprocess` call to `docker build`)
- Run container locally (`docker run -d -p`)
- Return: live local API URL, Docker image tag, deployment status
- Cloud deploy: clearly stubbed with `# TODO: cloud deploy (AWS/GCP/Azure)`

#### [NEW] [monitoring_agent.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/agents/monitoring_agent.py)
- Compare training feature distributions vs incoming/simulated production distributions
- Compute data drift using statistical tests (KS-test, PSI)
- Track prediction accuracy vs baseline
- Threshold-based alerting (drift > 0.1 or accuracy drop > 5%)
- Recommend retraining with reason
- Trigger feedback loop: re-invoke orchestrator from Training stage

---

### Phase 5: ML Engine Modules

#### [NEW] preprocessing/ modules:
- `imputer.py` — Smart imputation (median/mode/knn)
- `encoder.py` — Categorical encoding (label/onehot)
- `scaler.py` — StandardScaler/MinMaxScaler
- `deduplicator.py` — Duplicate detection and removal

#### [NEW] features/ modules:
- `datetime_features.py` — Extract datetime components
- `statistical_features.py` — Aggregations, interactions
- `selector.py` — Variance threshold, correlation-based selection

#### [NEW] training/ modules:
- `trainer.py` — Model training with cross-validation
- `hyperparameter.py` — RandomizedSearchCV param grids
- `mlflow_tracker.py` — MLflow experiment logging

#### [NEW] evaluation/ modules:
- `metrics.py` — Classification + regression metric computation
- `explainer.py` — SHAP integration

---

### Phase 6: LLM Integration

#### [MODIFY] [client.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/llm/client.py)
- OpenAI-compatible client (works with GPT or local Ollama)
- Graceful fallback when no API key configured
- Structured JSON output parsing

#### [NEW] Additional prompt templates as needed for agents

#### [NEW] [memory.py](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/backend/app/llm/memory.py)
- Simple conversation/run memory for the planner agent
- Qdrant integration stub for knowledge base retrieval

---

### Phase 7: Frontend — Next.js + Tailwind + ShadCN

#### [MODIFY] [layout.tsx](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/frontend/app/layout.tsx)
- Dark mode theme, Inter font, metadata update

#### [MODIFY] [globals.css](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/frontend/app/globals.css)
- Premium dark theme design system with CSS variables

#### [MODIFY] [page.tsx](file:///c:/Users/Jitendra%20Chaudhary/OneDrive/Desktop/ML-Orchestrator/frontend/app/page.tsx)
- Landing/home page with project list + "New Project" CTA

#### [NEW] app/projects/new/page.tsx — **New Project Page**
- Dataset upload (drag-and-drop)
- Objective text input
- "Run ML Agent" button

#### [NEW] app/projects/[id]/page.tsx — **Live Run Dashboard**
- Vertical stepper showing all 9 stages
- Real-time status polling (pending/running/done/failed)
- Expandable per-stage output cards
- Auto-scrolling log viewer

#### [NEW] app/projects/[id]/results/page.tsx — **Results Dashboard**
- Best model card (name, accuracy, metric)
- Live API endpoint with "Copy" + "Test It" button
- Artifacts list (model file, Docker image, report)
- Status badge

#### [NEW] app/projects/[id]/monitoring/page.tsx — **Monitoring Page**
- Drift visualization chart
- Performance-over-time chart
- "Retrain Now" button
- Alert banner

#### [NEW] components/ — Shared UI components
- `Sidebar.tsx` — App navigation
- `StageCard.tsx` — Pipeline stage visualization
- `StepperProgress.tsx` — Multi-step progress indicator
- `DataTable.tsx` — Generic data table
- `MetricCard.tsx` — KPI display cards
- `FileUpload.tsx` — Drag-and-drop upload
- `JsonViewer.tsx` — Formatted JSON display

#### [NEW] lib/api.ts — API client
- Typed fetch wrappers for all backend endpoints
- SSE/polling support for live status updates

---

### Phase 8: Docker & Infrastructure

#### [NEW] docker/docker-compose.yml
- Services: `backend`, `frontend`, `postgres`, `redis`, `mlflow`, `qdrant`
- Volume mounts for data persistence
- Network configuration

#### [NEW] docker/Dockerfile (backend)
- Python 3.11, pip install, uvicorn entrypoint

#### [NEW] docker/Dockerfile.frontend
- Node 20, npm build, serve

#### [NEW] backend/.env.example
- All env vars documented

#### [NEW] alembic.ini + migrations/
- Database migration setup (deferred to Docker Compose phase)

#### [NEW] workers/ (Celery — Phase 2 of infra)
- `celery_worker.py`, `tasks.py`, `scheduler.py`
- Wired to Redis from Docker Compose

---

## Verification Plan

### Automated Tests
```bash
# Backend unit tests
cd backend && python -m pytest tests/ -v

# API integration test
curl -X POST http://localhost:8000/api/v1/datasets/upload -F "file=@telco_churn.csv"
curl -X POST http://localhost:8000/api/v1/agents/start -H "Content-Type: application/json" -d '{"project_id": "..."}'
curl http://localhost:8000/api/v1/agents/status/{project_id}
```

### Manual Verification (Acceptance Criteria)
1. Upload `telco_churn.csv` + type "Build a customer churn prediction system" → Click "Run ML Agent"
2. Watch all 9 stages complete with real outputs in the UI
3. See final outcome: winning model name, accuracy, live `/predict` endpoint
4. Call the `/predict` endpoint and get a real prediction
5. View monitoring page: drift report + performance
6. Click "Retrain Now" → confirm pipeline re-runs from Training stage
7. `docker-compose up` brings up all services

### Build Verification
```bash
# Frontend builds
cd frontend && npm run build

# Backend starts
cd backend && uvicorn app.main:app --reload

# Docker Compose
docker-compose -f docker/docker-compose.yml up
```

---

## Execution Order

I will implement in this order, which allows incremental testing:

1. **Phase 1** → Database & schemas (foundation everything depends on)
2. **Phase 2** → FastAPI app + routes (testable API surface)
3. **Phase 5** → ML engine modules (agents depend on these)
4. **Phase 4** → All 8 agents (core logic)
5. **Phase 3** → Orchestrator (wires agents together)
6. **Phase 6** → LLM integration (enhances agents)
7. **Phase 7** → Frontend (full UI)
8. **Phase 8** → Docker & infra

---

## Scope Boundaries (Explicit)

### ✅ In Scope (Working)
- All 9 pipeline stages + monitoring (10 total), fully wired end-to-end
- Real model training (LogisticRegression, RandomForest, XGBoost, LightGBM)
- Real local Docker deployment with `/predict` endpoint
- Real drift detection (statistical tests)
- MLflow experiment tracking (local)
- Full live-progress frontend
- Feedback loop (retrain from Training stage)

### ⏳ Explicitly Deferred (Architecture Preserved)
- Cloud deployment (AWS/GCP/Azure) — stub in deployment agent
- Kubernetes — Docker Compose only
- Multi-tenant auth/RBAC — `users` table + auth middleware stub
- Reviewer Agent / Auto-Research Agent — noted as roadmap items
- Excel/Parquet/JSON upload — CSV only
- Evidently AI library — using statistical tests (KS, PSI) directly instead (lighter dependency)
- Prometheus + Grafana — stretch goal, not MVP
- Qdrant full knowledge base — stores summaries, no full RAG
- Celery+Redis — in Docker Compose, but initial dev uses in-process background tasks
