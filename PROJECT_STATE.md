# ML Orchestrator AI — Current Project State

Last updated: 2026-08-17

---

# 1. PROJECT

**Name:** ML Orchestrator AI

**Current phase:** Phase 2 — Production Hardening / Real-Time / Robust Tabular ML

**Core objective:**

Build an autonomous ML orchestration platform that accepts a dataset and natural-language ML objective and orchestrates the ML lifecycle through specialized agents.

---

# 2. PRODUCT IDEA — DO NOT CHANGE

The fundamental product is:

```text
Dataset
+
Natural-language ML objective
        ↓
Autonomous ML orchestration
        ↓
Analysis
Cleaning
Feature Engineering
Model Selection
Training
Evaluation
Review
Deployment
Monitoring
Self-Healing
```

This is the ML Orchestrator.

Current work is strengthening this product, NOT changing the product idea.

---

# 3. CURRENT STACK

## Backend

```text
Python
FastAPI
Pydantic
SQLAlchemy
PostgreSQL
Redis
Celery
LangGraph
MLflow
Qdrant
Docker
```

## Frontend

```text
Next.js 15
React
TypeScript
Tailwind CSS
Zustand / existing event state
```

---

# 4. CURRENT AGENTS

```text
PlannerAgent
AnalystAgent
CleaningAgent
FeatureAgent
ModelAgent
TrainingAgent
EvaluatorAgent
ReviewerAgent
DeployerAgent
MonitorAgent
SelfHealer
```

---

# 5. CURRENT PIPELINE

```text
Planner
   ↓
Analyst
   ↓
Cleaning
   ↓
Feature Engineering
   ↓
Model Selection
   ↓
Training
   ↓
Evaluation
   ↓
Reviewer
   ↓
Deployment
   ↓
Monitoring
```

The pipeline is currently focused on **tabular machine learning**.

---

# 6. CAPABILITY AUDIT

## Fully Autonomous

Status:

```text
PARTIALLY PROVEN
```

What works:

- Autonomous tabular ML pipeline
- Real training
- Hyperparameter search
- MLflow tracking
- Model artifact generation
- Agent-driven lifecycle
- Persistent workflow state
- Idempotency
- Resume/retrain-from-stage behavior

Current limitations:

- Primarily tabular data
- No full NLP pipeline
- No computer vision pipeline
- No multimodal pipeline
- Complex relational datasets are not a supported autonomous modality
- Large/unstructured datasets need stronger handling

Current intended improvement:

```text
Polars
+
Dask
+
Pandas compatibility
+
Adaptive execution engine
+
Memory-aware processing
```

---

# 7. SELF-HEALING

Status:

```text
PROVEN
```

Existing behavior:

```text
Failure
 ↓
Exception detection
 ↓
SelfHealer diagnosis
 ↓
Safe fix identification
 ↓
Explicit fix ID
 ↓
Controlled state mutation
 ↓
Retry
```

Important safety rule:

The LLM does NOT have unrestricted arbitrary Python execution authority.

Self-healing uses predefined safe fixes.

Examples include:

```text
reduce_model_complexity
force_reimputation
other explicitly defined safe mutations
```

Unsafe failures should stop execution and require human intervention.

---

# 8. REAL-TIME

Status:

```text
PROVEN
```

Current architecture:

```text
Backend
   ↓
Domain Events
   ↓
Outbox
   ↓
Redis Streams
   ↓
SSE
   ↓
Frontend Event Store
   ↓
React UI
```

Realtime functionality currently covers the major application state changes.

Polling-based dashboard refresh has been removed as the primary realtime mechanism.

Important:

Do NOT replace the existing event-driven architecture with page-specific polling.

---

# 9. CLOUD DEPLOYMENT

Status:

```text
NOT IMPLEMENTED
```

Current deployment capability:

```text
Local Docker containerization
Local FastAPI inference endpoint
```

Not currently implemented:

```text
AWS ECR
AWS ECS
AWS SageMaker
GCP Vertex AI
Azure ML
```

Cloud deployment is intentionally deferred.

DO NOT spend implementation effort on cloud deployment unless explicitly requested.

---

# 10. CURRENT DEPLOYMENT FLOW

Current conceptual flow:

```text
Approved Model
      ↓
Generate inference server
      ↓
Generate requirements
      ↓
Generate Dockerfile
      ↓
Build local Docker image
      ↓
Run local container
      ↓
Local inference endpoint
```

Cloud deployment is a future phase.

---

# 11. CURRENT UI

The existing UI is already designed.

Current visual direction must be preserved.

Important dashboard areas:

```text
Dashboard
Projects
Datasets
Workflows
Experiments
Models
Deployments
Monitoring
Reports
Settings
Notifications
```

The goal is to make these screens genuinely reflect live backend state.

Do not redesign the UI unless explicitly requested.

---

# 12. CURRENT REALTIME UX

The frontend should behave as a live projection of backend state.

Examples:

```text
workflow.started
      ↓
workflow UI updates

training.progress
      ↓
training UI updates

deployment.ready
      ↓
deployment UI updates

drift.detected
      ↓
monitoring + alert UI updates

notification.created
      ↓
notification count updates
```

---

# 13. CURRENT ARCHITECTURAL DIRECTION

Target architecture:

```text
                    Next.js
                       │
                 SSE / WebSocket
                       │
                       ▼
              Realtime Gateway
                       │
                       ▼
                 Event Backbone
                 Redis Streams
                       │
       ┌───────────────┼────────────────┐
       ▼               ▼                ▼
    Celery        Notifications      Audit
       │
       ▼
    LangGraph
       │
       ▼
 ML Agent Lifecycle
       │
       ├── PostgreSQL
       ├── MLflow
       └── Qdrant
```

PostgreSQL remains the durable source of truth.

---

# 14. CURRENT PRIORITY

## NEXT FEATURE

### Adaptive Tabular Data Engine

Implement:

```text
Dataset
   ↓
Profiler
   ↓
Execution Plan
   ↓
Engine Selection
   ├── Polars
   ├── Pandas
   └── Dask
```

Goal:

Make tabular processing robust for small-to-large datasets.

---

# 15. POLARS

Purpose:

Preferred high-performance local dataframe engine.

Use for:

- CSV
- Parquet
- filtering
- projections
- joins
- aggregations
- transformations
- profiling
- feature engineering

Prefer lazy execution where useful.

Avoid unnecessary conversion to Pandas.

---

# 16. DASK

Purpose:

Large/out-of-core tabular workloads.

Use for:

- datasets exceeding safe memory limits
- partitioned processing
- large CSV
- large Parquet
- scalable transformations

Do not blindly materialize Dask dataframes into Pandas.

---

# 17. PANDAS

Pandas remains supported.

Use as:

```text
compatibility layer
small datasets
scikit-learn boundaries
libraries requiring Pandas
```

Do not remove Pandas.

Do not convert huge datasets to Pandas without a memory check.

---

# 18. DATA ENGINE SELECTION

Selection should consider:

```text
dataset file size
estimated in-memory size
available RAM
file format
operation complexity
library compatibility
```

The system should produce an execution plan such as:

```text
Engine: Polars
Mode: Lazy
Reason: Dataset safely fits memory
```

or:

```text
Engine: Dask
Mode: Partitioned
Reason: Dataset exceeds safe memory threshold
```

---

# 19. MEMORY SAFETY

Do not wait for an actual OOM crash.

Estimate memory requirements before expensive operations.

Potential strategies:

```text
Polars
Dask
sampling
partitioning
reduced model complexity
batching
safe failure
```

---

# 20. SELF-HEALING + DATA ENGINE

The SelfHealer should eventually understand safe data-processing failures such as:

```text
MemoryError
OOM
partition failure
compute timeout
worker failure
```

Potential safe recovery strategies:

```text
increase partition count
reduce partition size
switch engine
reduce model complexity
reduce batch size
sample data
retry
```

Only predefined safe fixes may be automatically applied.

---

# 21. CURRENT OUT-OF-SCOPE WORK

Do NOT implement during the current phase:

```text
AWS deployment
GCP deployment
Azure deployment
Kubernetes deployment
NLP
Computer Vision
Multimodal ML
LLM training
```

These are future capabilities.

---

# 22. FUTURE MODALITY ARCHITECTURE

Future direction:

```text
Dataset
   ↓
Modality Detection
   ├── Tabular
   │    ├── Polars
   │    ├── Pandas
   │    └── Dask
   │
   ├── Text
   ├── Image
   ├── Time Series
   └── Multimodal
```

Do not implement this prematurely.

---

# 23. IMPORTANT FILE AREAS

Use these as starting points when relevant.

## Backend agents

```text
backend/app/agents/
```

Important:

```text
analyst_agent.py
cleaning_agent.py
feature_agent.py
model_agent.py
training_agent.py
evaluation_agent.py
reviewer_agent.py
deployment_agent.py
monitoring_agent.py
planner_agent.py
```

## Orchestration

```text
backend/app/orchestrator/
```

Important:

```text
workflow.py
state.py
executor.py
task_manager.py
self_healer.py
```

## Data/ML

```text
backend/app/ml/
```

Relevant areas:

```text
analysis/
preprocessing/
features/
training/
evaluation/
```

## Services

```text
backend/app/services/
```

Relevant dataset/workflow/experiment services should be inspected when required.

## Events

Existing realtime/event infrastructure should be reused.

Relevant area:

```text
backend/app/events/
```

## Frontend

```text
frontend/app/(dashboard)/
frontend/lib/
frontend/components/
```

Use the existing event store/realtime implementation rather than creating duplicate realtime state systems.

---

# 24. CURRENT ENGINEERING RULE

Before touching code:

```text
Read CLAUDE.md
Read PROJECT_STATE.md
Identify relevant subsystem
Inspect only relevant files
Implement
Run targeted tests
Update PROJECT_STATE.md if state changes
```

---

# 25. DO NOT REDISCOVER

Do NOT repeatedly search for:

```text
"What is ML Orchestrator?"
"What agents exist?"
"What database is used?"
"Does the project have SSE?"
"Does the project have Celery?"
"Does it have self-healing?"
"Does it have MLflow?"
```

These answers are already documented here.

Only verify from source code when the current task specifically requires implementation-level confirmation.

---

# 26. CURRENT SUCCESS CRITERIA

The next data-engine phase should result in:

```text
Small dataset
→ Polars/Pandas
→ successful pipeline

Medium dataset
→ Polars
→ controlled memory

Large dataset
→ Dask
→ partitioned execution

Memory pressure
→ detected before OOM where possible

Data processing failure
→ structured failure

Recoverable failure
→ safe self-healing

Worker failure
→ workflow state preserved

Realtime
→ engine selection/progress visible through existing event system
```

---

# 27. CURRENT CLAIMS

After the latest audit:

```text
Fully Autonomous:
PARTIALLY PROVEN

Self-Healing:
PROVEN

Real-Time:
PROVEN

Zero-Touch Cloud Deployment:
FALSE / NOT IMPLEMENTED
```

Do not upgrade these claims without actual verification.

---

# 28. PROJECT PHILOSOPHY

The goal is not to create the largest possible architecture.

The goal is to create an ML Orchestrator that genuinely works.

Prefer:

```text
real execution
over mocks

measured performance
over assumptions

safe automation
over unrestricted autonomy

durable state
over temporary state

events
over polling

recovery
over restart-only behavior

tests
over README claims
```

---

# 29. LAST KNOWN TASK

## Tasks Completed
- Phase 1-12: **Adaptive Tabular Data Engine** (Implemented pandas/polars/dask, profiler, factory, agents integration, UI)
- Capability Audit Verification: **Test 1 — Fully Autonomous** executed successfully (Simulated pipeline failure, detected `workflow.stage.healing`, and verified pipeline autonomously completed `workflow.completed`).

Cloud deployment remains deferred.