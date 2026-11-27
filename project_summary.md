# 🧠 ML Orchestrator AI — Complete Project Summary & Architecture Manual

> **Status:** Production-Ready (Phase 2 / Phase 3 Hardened)  
> **Core Objective:** Autonomous machine learning platform that accepts raw tabular datasets and natural-language objectives (e.g., *"Predict customer churn next month"*) and orchestrates the full end-to-end ML lifecycle through specialized AI agents with self-healing, RAG-backed optimization, and real-time streaming.

---

## 📑 Table of Contents
1. [Executive Overview & Core Value Proposition](#1-executive-overview--core-value-proposition)
2. [End-to-End System Architecture](#2-end-to-end-system-architecture)
3. [The 11 Specialized AI Agents](#3-the-11-specialized-ai-agents)
4. [Autonomous Self-Healing Engine](#4-autonomous-self-healing-engine)
5. [Backend Technical Deep Dive (`/backend`)](#5-backend-technical-deep-dive-backend)
   - 5.1 Architecture & Core Entry Points
   - 5.2 API Routers & Endpoints
   - 5.3 Database ORM Models
   - 5.4 Machine Learning Engine
   - 5.5 Event-Driven Architecture, Outbox Pattern & Redis Streams
   - 5.6 LLM Integration & BYOK (Bring Your Own Key)
   - 5.7 Services & Business Logic Layer
6. [Frontend Technical Deep Dive (`/frontend`)](#6-frontend-technical-deep-dive-frontend)
   - 6.1 Framework & Technical Stack
   - 6.2 Routes & Page Architecture
   - 6.3 Components & Global State
   - 6.4 Skeuomorphic Visual Design System
7. [Data Engines & Memory-Aware Processing](#7-data-engines--memory-aware-processing)
8. [MLflow, Qdrant RAG & External Integrations](#8-mlflow-qdrant-rag--external-integrations)
9. [Enterprise Security, RBAC & Observability](#9-enterprise-security-rbac--observability)
10. [Local Development, Docker & Deployment](#10-local-development-docker--deployment)
11. [Complete File Map & Directory Reference](#11-complete-file-map--directory-reference)

---

## 1. Executive Overview & Core Value Proposition

**ML Orchestrator AI** eliminates manual boilerplate in data science by turning human intent into production-grade machine learning pipelines. 

### Key Capabilities:
- **Zero-Code ML Workflow**: Users upload datasets (CSV, Parquet, Excel, JSON) and type an objective in plain natural language.
- **Agentic Multi-Stage Graph**: Powered by **LangGraph**, **FastAPI**, and **Celery**, 11 specialized autonomous agents break down, analyze, clean, engineer, train, review, deploy, and monitor models.
- **Deterministic & Safe Self-Healing**: Catches execution failures, parses Python stack traces, and remediates issues using safe, bounded repair strategies (e.g., automatic re-imputation, schema alignment, partition downscaling, engine fallback) without arbitrary unsafe code execution.
- **RAG-Powered Past Memory**: Embeds pipeline run configurations and outcomes into **Qdrant Vector DB** to learn from previous successes and optimize algorithm selection.
- **Quality Gates & Governance**: Enforces pre-deployment validation via `ReviewerAgent` to detect data leakage, overfitting, and threshold violations, with role-based human override capabilities.
- **Real-Time Visibility**: Emits domain events via the Transactional Outbox pattern into **Redis Streams** and feeds Server-Sent Events (SSE) to a live Next.js 15 dashboard.

---

## 2. End-to-End System Architecture

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        FRONTEND (Next.js 15)                           │
│     Tactile Skeuomorphic Dashboard • Zustand Event Store • SSE / REST   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTP / REST / SSE Stream
┌───────────────────────────────────▼────────────────────────────────────┐
│                       BACKEND (FastAPI API Layer)                      │
│   Auth / RBAC • Audit Log • Rate Limiting • Routers • Domain Events    │
└─────────┬─────────────────────────┬─────────────────────────┬──────────┘
          │                         │                         │
┌─────────▼──────────────┐ ┌────────▼──────────────┐ ┌────────▼──────────┐
│   ORCHESTRATOR ENGINE   │ │     CELERY WORKER    │ │  OUTBOX PUBLISHER  │
│  LangGraph StateGraph  │ │ Asynchronous Training│ │ Redis Streams Sync │
│  Self-Healer Loop      │ │ Distributed Locks    │ │ WebSocket / SSE    │
└─────────┬──────────────┘ └────────┬──────────────┘ └────────┬──────────┘
          │                         │                         │
┌─────────▼─────────────────────────▼─────────────────────────▼──────────┐
│                             DATA STORES                                │
│  PostgreSQL (Relational)  │  Redis (Cache/Streams) │  Qdrant (Vectors) │
│  MLflow (Runs/Artifacts)  │  Storage (Parquet/CSVs)│  AWS (ECR/ECS)    │
└────────────────────────────────────────────────────────────────────────┘
```

### Execution Flow:
1. **User Action**: Uploads dataset and initiates project with natural language goal.
2. **Planner**: Analyzes goal, checks Qdrant RAG memory, outputs structured `MLPlan`.
3. **Analyst**: Detects schema, types, missingness, target variable, correlations, and outliers.
4. **Cleaner**: Executes imputations, deduplication, string cleaning, and categorical encoding.
5. **Feature Engineer**: Extracts temporal features, interactions, and selects top features.
6. **Model Selector**: Chooses candidate models (e.g., LightGBM, XGBoost, Random Forest, Logistic/Ridge).
7. **Trainer**: Executes cross-validation and hyperparameter tuning (`RandomizedSearchCV`), logging metrics and artifacts to **MLflow**.
8. **Evaluator**: Generates holdout test metrics, confusion matrix, ROC-AUC, and SHAP explainability charts.
9. **Reviewer (Gate)**: Audits model for data leakage, accuracy thresholds, and stability.
10. **Deployer**: Builds a standalone FastAPI inference microservice, Dockerizes it, and publishes endpoints (local / AWS ECS).
11. **Monitor**: Continuously benchmarks live inference traffic using Kolmogorov-Smirnov (KS) drift tests, alerting on drift.
12. **Self-Healer**: Intercepts any stage failure across steps 2-10, diagnosing and auto-correcting state up to 3 times.

---

## 3. The 11 Specialized AI Agents

Each agent is implemented as an autonomous node with specialized prompts and deterministic Python fallbacks:

| # | Agent | Responsibility | Key Modules Used |
|---|---|---|---|
| 1 | **PlannerAgent** | Interprets natural language goal, determines ML task type (Binary/Multi-Class Classification, Regression), queries Qdrant for similar past pipelines, and outlines the execution graph. | `planner_agent.py`, `planner.py` prompt, `knowledge_service.py` |
| 2 | **AnalystAgent** | Automated Exploratory Data Analysis (EDA): schema detection, statistical profiling, target column resolution, skewness, and outlier detection. | `analyst_agent.py`, `profiler.py`, `schema_detector.py`, `target_detector.py` |
| 3 | **CleaningAgent** | Cleans dirty datasets: handles missing values (median/mode/iterative), drops duplicate records, normalizes string columns, and handles extreme anomalies. | `cleaning_agent.py`, `imputer.py`, `deduplicator.py`, `encoder.py` |
| 4 | **FeatureAgent** | Automated feature creation: parses datetime columns (cyclical hour/day/month), generates interaction terms, applies scaling (Standard/Robust/MinMax), and selects high-signal features. | `feature_agent.py`, `datetime_features.py`, `statistical_features.py`, `selector.py` |
| 5 | **ModelAgent** | Recommends candidate algorithms tailored to data size, sparsity, and problem type (e.g., LightGBM, XGBoost, CatBoost, Scikit-Learn models). | `model_agent.py`, `recommendations.py` |
| 6 | **TrainingAgent** | Dispatches asynchronous model training jobs, manages hyperparameter tuning, validates cross-validation splits, and tracks runs in MLflow. | `training_agent.py`, `trainer.py`, `mlflow_tracker.py` |
| 7 | **EvaluationAgent** | Evaluates the champion model on held-out test data, computes multi-metric scorecards, and computes SHAP value distributions. | `evaluation_agent.py`, `metrics.py`, `explainer.py` |
| 8 | **ReviewerAgent** | Automated quality & compliance gate. Checks for data leakage, negative R², poor F1-scores, or excessive inference latencies. Can block deployment. | `reviewer_agent.py`, `overrides.py` |
| 9 | **DeploymentAgent** | Generates standalone FastAPI microservice code, serializes artifacts, creates container specifications, and provisions endpoints locally or in AWS (ECR/ECS). | `deployment_agent.py`, `cloud_deployer.py` |
| 10 | **MonitoringAgent** | Observes inference payloads, calculates data drift using Kolmogorov-Smirnov (KS) tests and Population Stability Index (PSI), and triggers alerts. | `monitoring_agent.py`, `monitoring.py`, `alerts.py` |
| 11 | **SelfHealer** | Operational resilience agent. Intercepts runtime stack traces, identifies matching safe fix patterns, patches pipeline state, and re-triggers execution. | `self_healer.py`, `executor.py` |

---

## 4. Autonomous Self-Healing Engine

The `SelfHealer` in `backend/app/orchestrator/self_healer.py` provides resilient execution without allowing untrusted code generation:

### Safety Boundaries:
- **No Arbitrary Code Execution**: Fixes are strictly constrained to predefined `ALLOWED_FIX_IDS`.
- **Max Retries**: Capped at `MAX_SELF_HEAL_RETRIES = 3` per workflow to prevent infinite repair loops.
- **Human Escalation**: Unsafe errors (such as fundamental data leakage, corrupted ground-truth labels, or target missingness) pause the pipeline for manual operator review.

### Allowed Auto-Fix Catalogue:
1. `re_impute`: Re-imputes missing values across all columns using robust median/mode imputation.
2. `drop_unknown_cols`: Strips extraneous unseen columns to match training schema.
3. `reduce_model_complexity`: Cuts `max_depth` and `n_estimators` by 50% when memory bounds or timeouts are approached.
4. `force_utf8`: Enforces clean UTF-8 encoding reload on malformed file ingestion.
5. `skip_feature_eng`: Bypasses non-critical feature generation if feature extraction encounters zero-variance outputs.
6. `reset_dataset_path`: Resets dataset path resolution from database records if filesystem pointers drift.
7. `switch_to_dask`: Shifts from in-memory processing to Dask out-of-core computing when memory limits are hit.
8. `switch_to_pandas`: Falls back from Polars/LazyFrame when unsupported edge-case operations are encountered.
9. `reduce_partition_size`: Dynamically reduces chunk/partition size to relieve executor RAM pressure.
10. `enable_sampling`: Downsamples massive datasets during initial exploration and hyperparameter search.
11. `manual_review`: Pauses execution and dispatches an alert for human intervention.

---

## 5. Backend Technical Deep Dive (`/backend`)

### 5.1 Architecture & Core Entry Points
- **`backend/main.py`**: Initializes FastAPI, configures CORS, registers HTTP routers, attaches global error handlers, mounts middleware, and manages startup/shutdown lifespan events (such as Outbox publisher workers).
- **`backend/config.py`**: Pydantic `BaseSettings` reading environment configurations: Postgres URLs, Redis connection strings, MLflow tracking URI, Qdrant host, AWS keys, LLM credentials, and JWT secrets.
- **`backend/app/celery_app.py`**: Configures Celery instance backed by Redis for offloading heavy ML training tasks.

### 5.2 API Routers (`backend/app/api/`)
- `auth.py`: User registration, JWT login, OAuth2 callback flows (Google/GitHub), and token refresh.
- `projects.py`: CRUD operations for ML workspaces and objectives.
- `datasets.py`: File ingestion (CSV, Parquet, JSON), SHA-256 file hashing, data profiling metadata.
- `workflows.py`: Pipeline triggering, execution status queries, cancelation, and live **Server-Sent Events (SSE)** streaming.
- `experiments.py`: MLflow runs, hyperparameter parameters, metric histories, and loss curves.
- `deployments.py`: Start, stop, scale, and test active model inference microservices.
- `monitoring.py`: Real-time data drift reports, KS statistics, prediction logs, and feature distribution shifts.
- `reports.py`: Generation and download of comprehensive standalone HTML data science reports.
- `alerts.py` & `notifications.py`: Alert rule definition, threshold management, and in-app/webhook notification delivery.
- `overrides.py`: Team lead endpoints to bypass reviewer quality gates.
- `rbac.py`: Role assignments (Admin, Team Lead, Developer) and permission enforcement.
- `events.py`: Direct event stream subscription endpoint.

### 5.3 Database ORM Models (`backend/app/database/models/`)
- **`User` (`user.py`)**: User credentials, role (`admin`, `team_lead`, `developer`), encrypted BYOK API keys, OAuth provider IDs.
- **`Project` (`project.py`)**: Workspace metadata, natural language objective, created timestamps, user association.
- **`Dataset` (`dataset.py`)**: File paths, storage type, row/column counts, file hashes, profiling results JSON.
- **`Experiment` (`experiment.py`)**: MLflow experiment reference, run IDs, best metric values, hyperparameter artifacts.
- **`Model` (`model.py`)**: Model registry, versioning, deployment status (`dev`, `staging`, `production`), binary artifact paths.
- **`Workflow` & `AgentTask` (`workflow.py`)**: State machine execution status, current node, error logs, self-heal attempts, stage durations.
- **`Notification` (`notification.py`)**: Persistent system alerts, drift warnings, and pipeline notifications.

### 5.4 Machine Learning Engine (`backend/app/ml/`)
Structured into domain-specific operational libraries:
- **`analysis/`**: `schema_detector.py` (type inference), `target_detector.py` (label identification), `profiler.py` (correlations, missingness), `outlier_detector.py` (IQR & Isolation Forest), `recommendations.py`.
- **`preprocessing/`**: `imputer.py` (Simple, KNN, Median/Mode), `scaler.py` (Standard, Robust, MinMax), `encoder.py` (Target, One-Hot, Ordinal), `deduplicator.py`.
- **`features/`**: `datetime_features.py` (hour, day of week, cyclical sine/cosine transforms), `statistical_features.py` (aggregations, interactions), `selector.py` (Mutual Information, SelectKBest, VarianceThreshold).
- **`training/`**: `trainer.py` (Cross-validation loops, LightGBM, XGBoost, CatBoost, Scikit-Learn classifiers/regressors), `mlflow_tracker.py` (Logging params, metrics, model artifacts to MLflow server).
- **`evaluation/`**: `metrics.py` (Accuracy, Precision, Recall, F1, ROC-AUC, RMSE, MAE, R²), `explainer.py` (SHAP TreeExplainer & LinearExplainer).

### 5.5 Event-Driven Architecture, Outbox Pattern & Redis Streams (`backend/app/events/`)
To guarantee consistency across asynchronous agent workflows:
- **Transactional Outbox (`outbox.py`)**: Events are committed atomically to the database in the same transaction as state changes.
- **Publisher Worker (`publisher.py`)**: Periodically reads uncommitted outbox events and pushes them to **Redis Streams**.
- **Redis Streams (`redis_streams.py`)**: Serves as the high-throughput pub/sub backbone for WebSocket/SSE consumers.
- **Idempotency Service (`idempotency.py`)**: Ensures duplicate event processing does not trigger repeat agent steps.
- **Distributed Locks (`distributed_lock.py`)**: Redis-backed locks preventing race conditions in parallel pipeline execution.

### 5.6 LLM Integration & BYOK (`backend/app/llm/`)
- **`client.py`**: Multi-provider wrapper supporting **Groq**, **OpenRouter**, **OpenAI**, and **Ollama** (local).
- **BYOK (Bring Your Own Key)**: Users can supply their own encrypted API keys in settings. The system securely decrypts them per-request (`security.py`).
- **Structured Prompts (`prompts/`)**: Engineered prompt templates forcing strict JSON schema outputs from LLMs across all agent roles.

### 5.7 Services Layer (`backend/app/services/`)
Separates database operations and business logic from API endpoints:
- `auth_service.py`, `project_service.py`, `dataset_service.py`, `workflow_service.py`, `experiment_service.py`, `report_service.py`, `notification_service.py`, `cloud_deployer.py` (AWS ECS/ECR container orchestration), `knowledge_service.py` (Qdrant semantic index), `secrets_manager.py`, `security.py`.

---

## 6. Frontend Technical Deep Dive (`/frontend`)

### 6.1 Framework & Technical Stack
- **Framework**: **Next.js 15 (App Router)** with React 19 and TypeScript.
- **Styling**: **Tailwind CSS v4** with a custom tactile, skeuomorphic design theme.
- **State Management**: **Zustand** event store for live streaming, React Contexts for Authentication (`AuthContext.tsx`) and Theme (`ThemeContext.tsx`).
- **Real-Time Layer**: Native EventSource (SSE) connected to `/api/v1/workflows/{id}/stream`.

### 6.2 Routes & Page Architecture
```text
frontend/app/
├── (auth)/
│   ├── login/page.tsx                     # Authentication portal
│   └── auth/[provider]/callback/page.tsx # OAuth callback handler
├── (dashboard)/
│   ├── dashboard/page.tsx                 # High-level system overview
│   ├── datasets/page.tsx                  # Dataset upload & catalog
│   ├── projects/
│   │   ├── page.tsx                       # Projects grid
│   │   ├── new/page.tsx                   # Wizard for project & goal creation
│   │   └── [id]/
│   │       ├── page.tsx                   # Project pipeline overview
│   │       ├── results/page.tsx           # Evaluation metrics & SHAP charts
│   │       └── monitoring/page.tsx        # Project-specific drift analytics
│   ├── workflows/page.tsx                 # Live multi-agent LangGraph monitor
│   ├── experiments/page.tsx               # MLflow runs and comparison charts
│   ├── models/page.tsx                    # Model registry & deployment promotions
│   ├── deployments/page.tsx               # Live API endpoints, latency, & health
│   ├── monitoring/page.tsx                # Global data drift & distribution monitor
│   ├── reports/page.tsx                   # Data science report viewers
│   └── settings/page.tsx                  # Profile, BYOK API keys, Alert rules
└── (marketing)/
    └── page.tsx                           # Landing page
```

### 6.3 Components & Global State
- **`Sidebar.tsx`**: Collapsible primary navigation with tactile pressed-state indicators.
- **`Header.tsx`**: Top bar with project breadcrumbs, real-time connection status pill, and notification center.
- **`RealtimeProvider.tsx`**: Manages global WebSocket/SSE connectivity and broadcasts events to local components.
- **Design System Atoms (`components/ui/`)**: `badge.tsx`, `button.tsx`, `card.tsx`, `table.tsx`, `skeleton.tsx`, `empty-state.tsx`.

### 6.4 Skeuomorphic Visual Design System
The frontend implements a physical, tactile desktop-control aesthetic:
- **Palette**: Warm Parchment (`#E8D8B8`), Light Cream (`#F1E4C8`), Warm Beige (`#D2B98D`), Leather Brown (`#5A402B`), Deep Brown (`#241A13`), Muted Gold (`#A88655`).
- **Surfaces**: Subtle noise texture, physical bevels, recessed inputs (`inset` shadows), raised physical cards with multi-layered drop shadows.
- **Zero Neon / AI Gradients**: No generic purple/cyan neon SaaS tropes; built to feel like high-precision physical laboratory equipment.

---

## 7. Data Engines & Memory-Aware Processing

The platform features an adaptive multi-engine data processing layer (`backend/app/data/`):
- **Polars Engine**: High-speed, multi-threaded columnar data transformations and lazy query execution.
- **Pandas Engine**: Fallback compatibility engine ensuring 100% interoperability with custom scikit-learn transformers.
- **Dask Engine**: Out-of-core distributed execution for datasets exceeding physical machine RAM.
- **`DataEngineFactory`**: Dynamically profiles file size and hardware memory to pick the optimal execution engine.
- **`DatasetProfiler` & `MemoryMonitor`**: Continuously monitors RSS memory consumption during feature transformations to prevent Out-Of-Memory (OOM) fatal crashes.

---

## 8. MLflow, Qdrant RAG & External Integrations

### MLflow Tracking & Artifact Storage
- Automatically records every run under an experiment named after the project.
- Logs hyperparameter dictionaries, CV fold scores, training run duration, ROC/PR curves, confusion matrices, and serialized model binaries (`model.pkl` / `model.onnx`).
- Accessible via built-in MLflow UI at port `5000`.

### Qdrant Vector Knowledge Base (RAG)
- Historical pipeline outcomes (dataset metadata, problem type, engineered features, top-performing model family, best hyperparameters) are embedded and stored in Qdrant.
- On new project creation, `PlannerAgent` performs a cosine-similarity search against past successful pipelines to warm-start algorithm selection and search spaces.

### External Dispatch Channels
- **Slack Webhooks**: Dispatches pipeline completion, reviewer blocks, and drift alerts to designated channels.
- **AWS SES**: Sends email notifications to team leads when human overrides are required.
- **AWS ECR / ECS**: Automated container builds and deployment for cloud inference endpoints.

---

## 9. Enterprise Security, RBAC & Observability

### Security Architecture:
- **JWT Authentication**: Secure Bearer tokens with configurable expiration.
- **Role-Based Access Control (RBAC)**:
  - `Admin`: Full access, user management, system settings.
  - `Team Lead`: Can review and override model deployment blocks, configure alert destinations.
  - `Developer`: Can create projects, upload datasets, run workflows, and inspect models.
- **Audit Logging Middleware (`audit.py`)**: Intercepts every mutating API call and logs user identity, IP address, timestamp, and payload metadata for enterprise compliance.
- **Rate Limiting Middleware (`rate_limit.py`)**: Redis-backed sliding window rate limiter safeguarding against API abuse.

### Observability & Metrics:
- **Prometheus Metrics**: Exposes pipeline stage duration histograms, active pipeline gauges, and error counters (`middleware/metrics.py`).
- **Health Checks (`observability/health.py`)**: Probes status of PostgreSQL, Redis, Qdrant, and MLflow endpoints.

---

## 10. Local Development, Docker & Deployment

### Quick Launch via Docker Compose:
```bash
# 1. Setup environment variables
cp backend/.env.example backend/.env

# 2. Start full stack (Postgres, Redis, Qdrant, MLflow, Backend, Celery, Frontend)
docker-compose up --build
```

### Local Bare-Metal Execution:
- **Native Launch Script**: `.\run_local.ps1` boots all background services and launches Next.js and FastAPI.
- **Database Init**: `python backend/setup_mlorch_db.py` creates tables and default admin users.
- **Postgres Credentials Setup**: `python backend/setup_postgres_password.py`.

### Port Mapping:
- **Frontend Dashboard**: `http://localhost:3000` (or `3001` in local script)
- **FastAPI Backend & Swagger Docs**: `http://localhost:8000/docs`
- **MLflow Tracking Server**: `http://localhost:5000`
- **PostgreSQL Database**: `localhost:5432`
- **Redis Cache & Streams**: `localhost:6379`
- **Qdrant Vector Engine**: `localhost:6333`

---

## 11. Complete File Map & Directory Reference

```text
ML-Orchestrator/
├── docker-compose.yml              # Multi-container orchestration definition
├── run_local.ps1                   # Native Windows PowerShell development runner
├── setup_native_services.ps1       # Native database/Redis setup utility
├── secure_postgres.py              # Script configuring native Postgres security
├── fetch_logs.py                   # Diagnostic utility fetching agent logs
├── sample_churn.csv                # Reference tabular dataset for quick-testing
├── CLAUDE.md                       # Project architecture reference guide
├── README.md                       # Repository overview & quick start
├── PROJECT_SUMMARY.md              # THIS FILE: Comprehensive project summary
│
├── backend/                        # FastAPI Backend Application
│   ├── Dockerfile                  # Container instructions for API
│   ├── main.py                     # Primary FastAPI application entry point
│   ├── config.py                   # Pydantic BaseSettings environment loader
│   ├── config_postgres.py          # PostgreSQL connection overrides
│   ├── requirements.txt            # Python dependencies
│   ├── pyproject.toml              # Build & package configuration
│   ├── setup_mlorch_db.py          # Database schema migration runner
│   │
│   └── app/
│       ├── celery_app.py           # Celery asynchronous task definition
│       ├── agents/                 # 11 LangGraph Autonomous Agents
│       │   ├── planner_agent.py    # Pipeline planning & RAG recall
│       │   ├── analyst_agent.py    # Automated EDA & profiling
│       │   ├── cleaning_agent.py   # Missing data & imputation
│       │   ├── feature_agent.py    # Feature engineering & selection
│       │   ├── model_agent.py      # Algorithm recommendation
│       │   ├── training_agent.py   # Training loop & MLflow tracking
│       │   ├── evaluation_agent.py # Holdout evaluation & SHAP
│       │   ├── reviewer_agent.py   # Quality gate & leakage check
│       │   ├── deployment_agent.py # Endpoint & Docker creation
│       │   └── monitoring_agent.py # KS-test drift analysis
│       │
│       ├── orchestrator/           # Pipeline Execution & Graph Management
│       │   ├── workflow.py         # LangGraph StateGraph definition
│       │   ├── state.py            # MLState schema definition
│       │   ├── executor.py         # Pipeline execution & outbox event emitter
│       │   ├── self_healer.py      # Autonomous error diagnostics & fix engine
│       │   └── task_manager.py     # Celery workflow task bridge
│       │
│       ├── api/                    # REST API Endpoints
│       │   ├── router.py           # Main aggregated API router
│       │   ├── auth.py             # User login, register, OAuth
│       │   ├── projects.py         # Project workspace CRUD
│       │   ├── datasets.py         # Data upload & profiling
│       │   ├── workflows.py        # Pipeline triggering & SSE streaming
│       │   ├── experiments.py      # MLflow runs & metrics
│       │   ├── deployments.py      # Active model microservices
│       │   ├── monitoring.py       # Drift metrics & distributions
│       │   ├── reports.py          # HTML science report downloads
│       │   ├── alerts.py           # Alert configuration
│       │   ├── notifications.py    # System notification inbox
│       │   ├── overrides.py        # Reviewer quality gate bypasses
│       │   ├── rbac.py             # Role management
│       │   └── events.py           # Real-time event subscription
│       │
│       ├── database/               # SQLAlchemy ORM Layer
│       │   ├── session.py          # Engine & session pool management
│       │   ├── base.py             # Declarative base
│       │   └── models/             # Relational schemas
│       │       ├── user.py         # User & BYOK API keys
│       │       ├── project.py      # Projects
│       │       ├── dataset.py      # Datasets & file metadata
│       │       ├── experiment.py   # Experiments & parameters
│       │       ├── model.py        # Model registry & stages
│       │       ├── workflow.py     # Workflow execution state
│       │       └── notification.py # Notifications & alerts
│       │
│       ├── ml/                     # Reusable Machine Learning Logic
│       │   ├── analysis/           # Schema, outlier, target detectors
│       │   ├── preprocessing/      # Imputer, scaler, encoder, deduplicator
│       │   ├── features/           # Datetime, statistical, selector
│       │   ├── training/           # Trainer engine & MLflow tracker
│       │   └── evaluation/         # Metrics calculator & SHAP explainer
│       │
│       ├── events/                 # Event-Driven Architecture
│       │   ├── outbox.py           # Transactional outbox emitter
│       │   ├── publisher.py        # Redis Streams outbox sync worker
│       │   ├── redis_streams.py    # Pub/Sub broker logic
│       │   ├── idempotency.py      # Duplicate event defense
│       │   ├── distributed_lock.py # Redis distributed locks
│       │   ├── schemas.py          # DomainEvent pydantic schemas
│       │   └── types.py            # EventType enumeration
│       │
│       ├── data/                   # Adaptive Data Engines
│       │   ├── factory.py          # Polars/Dask/Pandas engine selector
│       │   ├── memory.py           # Memory tracking & OOM prevention
│       │   └── profiler.py         # High-speed data profiling
│       │
│       ├── llm/                    # Language Model Abstraction
│       │   ├── client.py           # Multi-provider client (Groq/OpenRouter/OpenAI/Ollama)
│       │   └── prompts/            # Agent prompt templates
│       │
│       ├── middleware/             # HTTP Middleware
│       │   ├── audit.py            # Audit logging trail
│       │   ├── rate_limit.py       # Sliding-window rate limiting
│       │   └── metrics.py          # Prometheus telemetry
│       │
│       └── services/               # Core Business Logic Layer
│           ├── auth_service.py     # Password hashing & JWT
│           ├── dataset_service.py  # File validation & storage
│           ├── project_service.py  # Workspace logic
│           ├── workflow_service.py # Workflow tracking
│           ├── experiment_service.py
│           ├── report_service.py   # HTML report generation
│           ├── notification_service.py
│           ├── cloud_deployer.py   # AWS ECR/ECS deployment
│           ├── knowledge_service.py# Qdrant RAG interaction
│           ├── secrets_manager.py  # Credential resolution
│           ├── security.py         # AES-256 API key encryption
│           ├── cache.py            # Redis cache helper
│           └── storage_service.py  # Disk/S3 artifact storage
│
└── frontend/                       # Next.js 15 App Router Frontend
    ├── package.json                # NPM dependencies
    ├── next.config.ts              # Next.js build & proxy settings
    ├── tsconfig.json               # TypeScript configuration
    │
    ├── app/
    │   ├── layout.tsx              # Root HTML wrapper
    │   ├── globals.css             # Skeuomorphic CSS variables & styles
    │   ├── (auth)/                 # Login & OAuth routes
    │   ├── (marketing)/            # Landing page
    │   └── (dashboard)/            # Authenticated Application Views
    │       ├── dashboard/          # Platform overview
    │       ├── datasets/           # Dataset catalog & uploader
    │       ├── projects/           # Project list, creation wizard & details
    │       ├── workflows/          # Real-time multi-agent pipeline streaming
    │       ├── experiments/        # MLflow experiment comparative UI
    │       ├── models/             # Model Registry & stage promotion
    │       ├── deployments/        # Live endpoint monitoring & testing
    │       ├── monitoring/         # Drift detection & KS alerts
    │       ├── reports/            # Data science report viewer
    │       └── settings/           # BYOK keys, alert rules, security
    │
    ├── components/                 # Reusable UI Library
    │   ├── Sidebar.tsx             # Physical tactile navigation menu
    │   ├── Header.tsx              # Top navigation & notifications
    │   ├── RealtimeProvider.tsx    # Live SSE/WebSocket event consumer
    │   └── ui/                     # Badges, Buttons, Cards, Tables, Skeletons
    │
    ├── contexts/                   # Global React State
    │   ├── AuthContext.tsx         # JWT token management
    │   └── ThemeContext.tsx        # UI Theme state
    │
    └── lib/
        ├── api.ts                  # Axios HTTP client with JWT interceptor
        └── utils.ts                # Formatting and utility functions
```

---

## 🏁 Summary Checklist
- [x] **Autonomous Workflow**: 11 agents orchestrating end-to-end ML lifecycle.
- [x] **Self-Healing**: 11 safe repair patterns with automatic retries up to 3 times.
- [x] **RAG Knowledge Base**: Qdrant vector storage learning from past runs.
- [x] **Scalable Data Engine**: Multi-backend engine supporting Pandas, Polars, and Dask.
- [x] **Real-Time Architecture**: Transactional outbox, Redis Streams, and SSE streaming.
- [x] **Quality Gate**: Reviewer agent checking for leakage and performance with lead override.
- [x] **Modern UI**: Next.js 15 frontend with a unique, high-fidelity tactile skeuomorphic design system.
