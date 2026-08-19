# 🧠 ML Orchestrator AI - Detailed Project Summary & File Map

## 🌟 Overview
**ML Orchestrator AI** is a fully autonomous machine learning platform. It bridges the gap between raw data and production-ready endpoints through a self-healing pipeline powered by Large Language Models (LLMs). Users provide a dataset and a plain English objective. In response, a multi-agent system built on **FastAPI** and **LangGraph** orchestrates 11 specialized AI agents to handle the entire machine learning lifecycle (cleaning, feature engineering, model selection, training, evaluation, review, deployment, and monitoring).

The platform features a modern, responsive frontend built with **Next.js 15** and **Tailwind CSS**, and a high-performance backend integrating **Celery** for background tasks, **MLflow** for tracking, **Qdrant** for RAG-based knowledge retrieval, and **PostgreSQL** for user data.

---

## 🏗️ Backend Structure & File Explanations (`/backend`)

The backend is a FastAPI application structured with Domain-Driven Design principles, integrating LangGraph for the multi-agent workflow.

### 1. Root Configuration & Scripts
Files in the root of the backend directory manage environment setup, dependencies, containerization, and initialization.
- **`.env`**: Stores secret environment variables (e.g., API keys, database URLs, LLM tokens).
- **`.python-version`**: Specifies the exact Python version required for the project (e.g., Python 3.11+).
- **`config.py`**: The central application configuration manager using Pydantic `BaseSettings`. Loads variables from `.env`.
- **`config_postgres.py`**: Specific configuration overrides and connection URI generation for PostgreSQL.
- **`Dockerfile`**: Instructions for containerizing the FastAPI backend for deployment (e.g., to AWS ECS).
- **`main.py`**: The primary entry point for the FastAPI application. It initializes the app, configures CORS, mounts routers, and applies middleware.
- **`pyproject.toml`**: Metadata and build system definitions for the Python project.
- **`requirements.txt`**: The complete list of Python package dependencies (FastAPI, LangGraph, Pandas, scikit-learn, etc.).
- **`setup_mlorch_db.py`**: A utility script used to initialize the application database schemas and run initial migrations.
- **`setup_postgres_password.py`**: A helper script to securely configure or update the PostgreSQL database credentials.
- **`test_load.py`**: A script used for load testing the API endpoints or testing data ingestion capabilities.
- **`mlflow.db` / `ml_orchestrator.db` / `ml_orchestrator.log`**: Local SQLite databases and log files generated during local development for MLflow tracking and application logs.

### 2. Core Application (`/backend/app`)
This directory contains the actual application code, separated by logical domains.
- **`__init__.py`**: Marks the `app` directory as a Python package.
- **`celery_app.py`**: Initializes the Celery worker and connects it to the Redis message broker for handling asynchronous tasks like model training.

#### 🤖 AI Agents (`/backend/app/agents/`)
Each file here defines a distinct LangGraph agent responsible for a specific phase of the ML pipeline.
- **`analyst_agent.py`**: Performs schema inference, detects missing values, and identifies data outliers or heavy correlations.
- **`cleaning_agent.py`**: Executes data cleaning (imputing missing data, deduplicating rows, encoding strings).
- **`feature_agent.py`**: Handles automated feature extraction (parsing dates, creating interaction variables) and selection.
- **`model_agent.py`**: Selects the best candidate ML algorithms (e.g., XGBoost, LightGBM) based on dataset characteristics.
- **`training_agent.py`**: Executes model training (like RandomizedSearchCV) and logs parameters and artifacts to MLflow.
- **`evaluation_agent.py`**: Calculates test-set metrics (Accuracy, RMSE, etc.) and generates SHAP feature importance charts.
- **`reviewer_agent.py`**: Acts as a strict quality gate. Evaluates metrics and blocks deployment if data leakage or poor performance is detected.
- **`deployment_agent.py`**: Containerizes the approved model, generates a FastAPI inference endpoint, and handles AWS deployment.
- **`monitoring_agent.py`**: Monitors live data for drift (e.g., using KS-tests) and triggers alerts or retraining if thresholds are breached.
- **`planner_agent.py`**: The initial orchestrator that identifies the problem type and queries the RAG knowledge base to build the workflow plan.

#### 🌐 API Routes (`/backend/app/api/`)
Defines the RESTful API endpoints exposed to the frontend.
- **`router.py`**: The main API router that aggregates all the sub-routers below.
- **`auth.py`**: Endpoints for user login, OAuth flows, and issuing JWT tokens.
- **`datasets.py`**: Endpoints for uploading datasets, hashing files, and retrieving raw data metadata.
- **`projects.py`**: Endpoints for creating and managing ML projects workspaces.
- **`experiments.py`**: Endpoints for viewing runs, metrics, and tracking ML experiment history.
- **`workflows.py`**: Endpoints to trigger LangGraph pipelines and subscribe to Server-Sent Events (SSE) for live streaming status.
- **`deployments.py`**: Endpoints to manage live model endpoints (start, stop, scaling).
- **`monitoring.py`**: Endpoints to fetch live data drift reports and model performance over time.
- **`alerts.py` / `notifications.py`**: Endpoints for managing and retrieving user alerts and system notifications.
- **`overrides.py`**: Admin endpoints allowing team leads to bypass the `reviewer_agent` blocks.
- **`rbac.py`**: Endpoints for managing Role-Based Access Control (assigning Admin, Team Lead, or Developer roles).
- **`reports.py`**: Endpoints that generate comprehensive, downloadable HTML data science reports.

#### 🗄️ Database Models (`/backend/app/database/`)
SQLAlchemy ORM definitions mapping Python classes to PostgreSQL tables.
- **`base.py`**: Defines the declarative base class for all ORM models.
- **`session.py`**: Manages database engine creation, connection pooling, and provides the DB session dependency.
- **`models/dataset.py`**: Schema for uploaded datasets (metadata, path, hash).
- **`models/experiment.py`**: Schema for ML experiments and associated parameters.
- **`models/model.py`**: Schema for trained models, versions, and their stages (Dev/Staging/Prod).
- **`models/project.py`**: Schema for grouping datasets, experiments, and models into projects.
- **`models/user.py`**: Schema for users, containing hashed passwords and roles.
- **`models/workflow.py`**: Schema for tracking the status of LangGraph pipeline executions.
- **`models/notification.py`**: Schema for persistent system alerts and user notifications.

#### 🧠 LLM Integration (`/backend/app/llm/`)
- **`client.py`**: The core HTTP client that abstracts interactions with LLM providers (OpenAI, Groq, OpenRouter).
- **`prompts/`**: Contains specialized system prompts injected into the agents to guide their reasoning (e.g., `analyst.py`, `evaluator.py`, `planner.py`).

#### 🛡️ Middleware (`/backend/app/middleware/`)
- **`audit.py`**: Middleware that intercepts requests to log user actions for enterprise audit trails.
- **`rate_limit.py`**: Middleware that restricts the number of API calls per user to prevent abuse.

#### 🔬 Machine Learning Logic (`/backend/app/ml/`)
The actual Python data science code executed by the LangGraph agents, abstracted into reusable modules.
- **`analysis/`**: Contains scripts like `outlier_detector.py`, `profiler.py`, and `schema_detector.py` to inspect pandas DataFrames.
- **`preprocessing/`**: Contains classes like `imputer.py`, `scaler.py`, and `encoder.py` for transforming raw data.
- **`features/`**: Code for creating new features, parsing dates (`datetime_features.py`), and filtering (`selector.py`).
- **`training/`**: Contains `trainer.py` (model fitting logic) and `mlflow_tracker.py` (logging metrics and artifacts).
- **`evaluation/`**: Contains `metrics.py` (calculating R2, Accuracy) and `explainer.py` (generating SHAP values).

#### ⚙️ Orchestration Engine (`/backend/app/orchestrator/`)
Manages the LangGraph execution flow.
- **`workflow.py`**: Defines the nodes and edges of the LangGraph state machine.
- **`state.py`**: Defines the `TypedDict` or Pydantic model representing the state passed between agents during execution.
- **`executor.py`**: The runner that compiles the graph and executes it based on the user's objective.
- **`task_manager.py`**: Bridges the LangGraph execution with Celery to run pipelines in the background.
- **`self_healer.py`**: A critical background process that catches pipeline crashes, analyzes Python stack traces via LLM, and patches the pipeline state to retry automatically.

#### 📄 Schemas (`/backend/app/schemas/`)
Pydantic models used for input validation and API serialization.
- **`auth.py`, `dataset.py`, `experiment.py`, `project.py`, `workflow.py`**: Define the JSON structure for API requests and responses.

#### 🛠️ Services (`/backend/app/services/`)
The business logic layer, keeping API routes clean.
- **`auth_service.py`**: Handles password hashing and JWT token lifecycle.
- **`cloud_deployer.py`**: Handles interactions with AWS APIs (ECR, ECS) to deploy models.
- **`knowledge_service.py`**: Interacts with the Qdrant vector database for RAG (Retrieval-Augmented Generation) on past pipelines.
- **`secrets_manager.py`**: Securely fetches credentials from environment or external secret managers.
- **`dataset_service.py`, `experiment_service.py`, `project_service.py`, `workflow_service.py`, `report_service.py`, `notification_service.py`**: Implement CRUD operations and specific domain logic.

---

## 🎨 Frontend Structure & File Explanations (`/frontend`)

The frontend is a modern web application built using **Next.js 15 (App Router)**. It provides a stunning, responsive 10-page dashboard.

### 1. Root Configuration
Files that manage the build process, styling, and dependencies.
- **`.env`**: Stores frontend environment variables (like the `NEXT_PUBLIC_API_URL`).
- **`next.config.ts`**: Next.js configuration, defining rewrites, strict mode, and build settings.
- **`package.json` & `package-lock.json`**: Defines Node.js dependencies (React, Tailwind, Axios, etc.) and build scripts.
- **`tsconfig.json` & `next-env.d.ts`**: TypeScript configuration ensuring strict type checking across the React app.
- **`eslint.config.mjs`**: Configuration for code linting and formatting.
- **`postcss.config.mjs`**: Configuration for PostCSS, required by Tailwind CSS to process utility classes.

### 2. Application Router (`/frontend/app/`)
Next.js 15 uses file-based routing. Directories with `page.tsx` represent routes.
- **`layout.tsx`**: The root layout wrapping the entire HTML document. Contains global context providers.
- **`globals.css`**: Global CSS file where Tailwind directives (`@tailwind base`, etc.) and custom root variables are defined.
- **`favicon.ico`**: The website icon.

#### Auth Routes (`/frontend/app/(auth)/`)
Routes related to user authentication.
- **`layout.tsx`**: A specific layout for auth pages (e.g., removing the sidebar, centering content).
- **`login/page.tsx`**: The login page component featuring email/password forms and OAuth buttons.
- **`auth/[provider]/callback/page.tsx`**: A dynamic route to handle redirect callbacks from OAuth providers (Google, GitHub).

#### Dashboard Routes (`/frontend/app/(dashboard)/`)
Protected routes requiring authentication, organized into a multi-page dashboard.
- **`layout.tsx`**: The dashboard layout containing the Sidebar and Header navigation.
- **`page.tsx`**: The main dashboard overview/home page showing high-level stats.
- **`datasets/page.tsx`**: UI for uploading CSV/Parquet files and viewing uploaded data catalogs.
- **`deployments/page.tsx`**: UI to view active API endpoints, their health, and latency.
- **`experiments/page.tsx`**: UI to track MLflow-style experiments, hyperparameter tuning runs, and metrics.
- **`models/page.tsx`**: The Model Registry UI to view versions and promote models to production.
- **`monitoring/page.tsx`**: A critical page showing live charts for data drift (KS-test alerts) and prediction distributions.
- **`reports/page.tsx`**: UI to view and download auto-generated HTML profiling reports.
- **`settings/page.tsx`**: UI for user preferences, alert configuration (Slack/SES), and API key generation.
- **`workflows/page.tsx`**: UI showing live Server-Sent Events (SSE) streaming of the LangGraph agents executing in real-time.

#### Project Specific Routes
Nested routes for managing specific project workspaces.
- **`projects/page.tsx`**: The project listing page.
- **`projects/new/page.tsx`**: A form wizard to create a new ML project and state the natural language objective.
- **`projects/[id]/page.tsx`**: Dynamic route showing details for a specific project ID.
- **`projects/[id]/monitoring/page.tsx`**: Drift monitoring specifically scoped to this project.
- **`projects/[id]/results/page.tsx`**: UI to view the final evaluation metrics and SHAP charts for the project's best model.

### 3. Components & UI Elements (`/frontend/components/`)
Reusable React components used across multiple pages.
- **`Header.tsx`**: The top navigation bar showing the user profile, breadcrumbs, and notification bell.
- **`Sidebar.tsx`**: The collapsible side navigation menu for moving between Dashboard routes.

### 4. Contexts & State (`/frontend/contexts/`)
React Context API files for global state management.
- **`AuthContext.tsx`**: Manages the user's authentication state, JWT token storage, and login/logout functions.
- **`ThemeContext.tsx`**: Manages light/dark mode toggling and applies Tailwind theme classes.

### 5. Libraries & API (`/frontend/lib/`)
Core utilities and API clients.
- **`api.ts`**: The Axios configuration instance setting up base URLs, interceptors for attaching JWT tokens, and handling 401 unauthenticated errors.
- **`utils.ts`**: Shared helper functions (e.g., date formatting, classNames merging for Tailwind, numeric rounding).

### 6. Public Assets (`/frontend/public/`)
Static assets served directly by Next.js.
- **`file.svg`, `globe.svg`, `next.svg`, `vercel.svg`, `window.svg`**: SVGs used for UI icons and branding.
