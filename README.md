<div align="center">

# 🧠 ML Orchestrator AI
**The Ultimate Autonomous Machine Learning Platform**

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-black?style=flat&logo=next.js)](https://nextjs.org/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

*Upload a dataset, type your goal in plain English, and watch 11 specialized AI agents handle the entire ML lifecycle—from data cleaning to cloud deployment.*

[Features](#-key-features) • [Architecture](#-architecture) • [Quick Start](#-quick-start) • [The Agents](#-meet-the-agents)

</div>

---

## 🌟 Overview

**ML Orchestrator AI** completely redefines how machine learning projects are executed. It bridges the gap between raw data and production-ready endpoints through a fully autonomous, self-healing pipeline powered by Large Language Models and state-of-the-art ML libraries.

Forget writing boilerplate code. Simply provide your dataset (CSV, Excel, Parquet, JSON) and an objective like: *"Predict which customers will churn next month."* The Orchestrator will autonomously analyze, engineer, train, review, deploy, and monitor the best possible model.

---

## ✨ Key Features (Phase 2 Production Ready)

| Feature | Description |
| :--- | :--- |
| **🛡️ Enterprise Security** | Full JWT Authentication, Role-Based Access Control (Admin, Team Lead, Developer), OAuth integrations, API keys, Rate Limiting, and Audit Logging. |
| **🩺 Self-Healing Pipelines** | Pipeline crashed? The `SelfHealer` agent dynamically parses stack traces and rewrites pipeline state to recover and retry autonomously. |
| **✅ Automated Quality Gates** | A strict `ReviewerAgent` evaluates models before deployment. Team leads can override blocks directly from the UI. |
| **☁️ Zero-Touch Cloud Deploy** | Native integration with AWS. Models are automatically containerized, pushed to ECR, and deployed to ECS. |
| **📚 RAG Knowledge Base** | Historical pipelines are embedded into Qdrant. The system actually *learns* from your team's past successes via semantic search. |
| **🔔 Real-Time Alerting** | Configurable Alert Rules monitor data drift and performance, dispatching notifications to WebSockets, Slack Webhooks, and AWS SES. |
| **🌐 Next-Gen Dashboard** | A stunning, responsive 10-page Next.js dashboard featuring live pipeline streaming, model registries, and rich analytics. |

---

## 🏗 Architecture

The platform is split into a high-performance backend and a modern React frontend, connected via REST and Server-Sent Events (SSE) for live streaming.

<details>
<summary><b>Click to expand the Architecture Diagram</b></summary>
<br>

```text
┌────────────────────────────────────────────────────────┐
│                      FRONTEND                          │
│        Next.js 15 + Tailwind CSS + Auth Context        │
└──────────────────────────┬─────────────────────────────┘
                           │ HTTP / REST / SSE
┌──────────────────────────▼─────────────────────────────┐
│                       BACKEND                          │
│          FastAPI + LangGraph + SQLAlchemy              │
│                                                        │
│  ┌─────────────┐   ┌─────────────┐   ┌──────────────┐  │
│  │ 11 AI Agents│   │  ML Engine  │   │ Celery Tasks │  │
│  └─────────────┘   └─────────────┘   └──────────────┘  │
└──────┬───────────────────┬────────────────────┬────────┘
       │                   │                    │
┌──────▼──────┐     ┌──────▼──────┐      ┌──────▼──────┐
│ PostgreSQL  │     │   MLflow    │      │   Qdrant    │
│ (User Data) │     │ (Tracking)  │      │ (RAG Store) │
└─────────────┘     └─────────────┘      └─────────────┘
```
</details>

---

## 🚀 Quick Start

The fastest way to experience ML Orchestrator AI is via **Docker Compose**.

### Prerequisites
- Docker & Docker Compose
- API Key from Groq, OpenRouter, or OpenAI

### 1. Clone & Configure
```bash
git clone https://github.com/jituchoudhary367/ML-Orchestrator.git
cd ML-Orchestrator

# Setup your environment variables
cp backend/.env.example backend/.env
```
> **Important:** Open `backend/.env` and add your LLM API key (e.g., `GROQ_API_KEY=your_key`).

### 2. Launch the Stack
```bash
docker-compose up --build
```

### 3. Access the Platform
Once the services are spinning, open your browser:
- 🖥️ **Platform UI:** [http://localhost:3000](http://localhost:3000)
- ⚙️ **API Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
- 📊 **MLflow:** [http://localhost:5000](http://localhost:5000)

---

## 🤖 Meet the Agents

The Orchestrator utilizes a multi-agent system built on **LangGraph**. Each agent specializes in a distinct phase of the ML lifecycle.

<div align="center">

| Agent | Responsibility |
|:---|:---|
| 📋 **PlannerAgent** | Identifies problem type (Classification/Regression), queries the RAG Knowledge Base, and builds the execution graph. |
| 🔍 **AnalystAgent** | Performs schema inference, missing value detection, and identifies heavy correlations or outliers. |
| 🧹 **CleaningAgent** | Imputes missing data, deduplicates rows, encodes categorical strings, and scales numerical columns. |
| ⚙️ **FeatureAgent** | Extracts rich features (e.g., datetime parsing, interaction variables) and performs automated feature selection. |
| 🎯 **ModelAgent** | Selects the best candidate algorithms (XGBoost, LightGBM, Random Forest, etc.) based on data characteristics. |
| 🏋️ **TrainingAgent** | Executes RandomizedSearchCV across all candidates, logging metrics, params, and artifacts directly to MLflow. |
| 📊 **EvaluatorAgent**| Calculates test-set metrics and generates SHAP feature importance charts. |
| 🔒 **ReviewerAgent** | The Quality Gate. Blocks deployment if metrics are poor or data leakage is suspected. |
| 🚀 **DeployerAgent** | Generates a dedicated FastAPI endpoint and Dockerfile, deploying the model locally or to AWS. |
| 👁️ **MonitorAgent**  | Calculates KS-test drift on live predictions and triggers automatic retraining if thresholds are breached. |
| 🩹 **SelfHealer**    | *Background process.* Catches exceptions, analyzes stack traces, and patches pipeline state logic on the fly. |

</div>

---

## 💻 Local Development (No Docker)

Want to run the services bare-metal for development?

**Backend Setup:**
```bash
cd backend
pip install -r requirements.txt

# Start the Celery Worker (requires Redis)
celery -A app.celery_app worker --loglevel=info

# Start the API
uvicorn main:app --reload --port 8000
```

**Frontend Setup:**
```bash
cd frontend
npm install
npm run dev
```

**Testing:**
```bash
cd backend
pytest tests/
```

---

## 📡 API Ecosystem

The platform exposes a massive, fully-typed API surface:

* 🔐 **`/auth`** — Manage JWT sessions, OAuth, and API Keys.
* 📁 **`/projects` & `/datasets`** — Upload your data with built-in versioning and hashing.
* 🧠 **`/agents`** — Trigger pipelines and subscribe to Server-Sent Events (SSE) for live streaming.
* 🏆 **`/models`** — View the Model Registry; promote or rollback model stages (Dev ➔ Staging ➔ Prod).
* 📈 **`/monitoring` & `/alerts`** — View live drift reports and configure Slack/SES alerting rules.
* 📄 **`/reports`** — Generate comprehensive HTML data-science reports.

---

<div align="center">
  <p>Built with ❤️ for the future of Autonomous Data Science.</p>
  <p><b>License:</b> MIT</p>
</div>
