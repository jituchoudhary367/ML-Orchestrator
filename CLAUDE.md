# ML Orchestrator AI — Claude Project Instructions

## 1. PROJECT IDENTITY

Project name: **ML Orchestrator AI**

ML Orchestrator AI is an autonomous machine learning orchestration platform.

Core product idea:

> Upload a dataset, describe an ML objective in plain English, and let specialized AI agents orchestrate the machine-learning lifecycle from data analysis through training, evaluation, deployment, and monitoring.

The product idea MUST NOT be changed.

This project is being evolved into a production-grade implementation of that original idea.

---

# 2. CRITICAL CONTEXT RULE

## DO NOT REDISCOVER THE REPOSITORY ON EVERY PROMPT

This repository is large.

Do NOT repeatedly perform broad repository searches, recursively inspect every directory, or reread unrelated files when responding to a new task.

Before searching the codebase:

1. Read `PROJECT_STATE.md`.
2. Read this `CLAUDE.md`.
3. Determine which subsystem the current task concerns.
4. Use the file/module map below to identify the likely relevant files.
5. Inspect ONLY the files necessary for the current task.

Do NOT run broad searches such as:

```text
search entire repository
grep entire repository
read every source file
inspect every frontend page
inspect every backend module
```

unless the task explicitly requires a full repository audit.

Reuse known architecture and previously identified file locations.

If a task can be completed using the information already present in:

```text
CLAUDE.md
PROJECT_STATE.md
```

do not rediscover that information from the repository.

---

# 3. WHEN CODE INSPECTION IS REQUIRED

Inspect source code only when:

- modifying that code
- debugging that code
- verifying a specific claim
- determining an API contract
- tracing a specific execution path
- testing an integration
- resolving an ambiguity that project context cannot answer

When inspection is required:

1. Start with the smallest relevant file set.
2. Follow imports/dependencies only as necessary.
3. Do not expand into unrelated modules.
4. Do not reread files that have already been established as irrelevant.

Example:

If the task is:

> Add Polars/Dask support to dataset processing.

Start with:

```text
backend/app/ml/
backend/app/agents/analyst_agent.py
backend/app/agents/cleaning_agent.py
backend/app/agents/feature_agent.py
dataset-related services
dataset schemas/models
```

Do NOT inspect:

```text
frontend
authentication
RBAC
notifications
deployment
OAuth
reports
```

unless the implementation actually requires them.

---

# 4. PROJECT PRINCIPLES

Always preserve these principles:

### Product preservation

Do not change the core ML Orchestrator concept.

### Incremental engineering

Improve the existing system rather than rebuilding it.

### Production over demo

Prefer:

- explicit state
- durable persistence
- idempotency
- retries
- observability
- security
- fault tolerance
- testability

over shortcuts.

### Backend authority

PostgreSQL/backend state is authoritative.

Frontend state is a projection of backend state.

### Event-driven architecture

State-changing operations should produce domain events.

### No fake capabilities

Never describe a feature as implemented merely because:

- a file exists
- a class exists
- an endpoint exists
- a TODO exists
- a README claims it
- a mock returns a successful result

Verify actual behavior.

---

# 5. CURRENT PRODUCT ARCHITECTURE

## Frontend

```text
Next.js 15
React
TypeScript
Tailwind CSS
```

The frontend contains dashboard pages for:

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
```

Existing UI direction must be preserved.

Do not redesign the product unless explicitly requested.

---

# 6. BACKEND

Primary backend:

```text
FastAPI
Python
SQLAlchemy
Pydantic
PostgreSQL
Redis
Celery
LangGraph
MLflow
Qdrant
```

Backend responsibilities include:

```text
authentication
projects
datasets
workflows
experiments
models
deployments
monitoring
alerts
notifications
RBAC
audit logging
reports
AI agents
orchestration
self-healing
realtime events
```

---

# 7. AI AGENT ARCHITECTURE

The ML lifecycle uses specialized agents.

Current conceptual agents:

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

Their responsibilities must remain conceptually distinct.

Do not collapse all agents into one generic agent.

Do not introduce unnecessary agent frameworks.

---

# 8. CORE ML LIFECYCLE

The intended lifecycle is:

```text
Dataset
   ↓
Planner
   ↓
Analysis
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
   ↓
Retraining / Recovery
```

The orchestration layer is responsible for coordinating these stages.

---

# 9. REALTIME ARCHITECTURE

Realtime is already a major architectural capability.

Current direction:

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
UI
```

The system uses an event-driven approach.

Do NOT replace this with polling.

Do NOT introduce independent realtime mechanisms for every page.

The event architecture should remain centralized.

---

# 10. REALTIME RULES

Realtime events must be:

- structured
- typed
- scoped
- authenticated
- authorized
- ordered where required
- idempotent
- replayable where applicable

Frontend should reflect backend state automatically.

Avoid:

```text
setInterval(fetch...)
```

as the primary realtime mechanism.

---

# 11. DATABASE

PostgreSQL is the durable source of truth.

Do not use Redis as the permanent business-state database.

Redis is used for things such as:

```text
event transport
streams
Celery broker
caching
locks
temporary state
rate limiting
```

Use Alembic for schema changes.

Never modify production database schemas manually.

---

# 12. CELERY

Celery handles asynchronous/background work.

Long-running operations should have explicit states such as:

```text
PENDING
QUEUED
RUNNING
RETRYING
COMPLETED
FAILED
CANCELLED
```

Tasks should support, where appropriate:

- retries
- exponential backoff
- idempotency
- cancellation
- timeout
- correlation IDs
- structured failure information

---

# 13. LANGGRAPH

LangGraph is the orchestration mechanism for the agent workflow.

Do not replace LangGraph unless explicitly requested.

Workflow execution must remain observable and stateful.

---

# 14. SELF-HEALING

Self-healing is an existing core capability.

The safe architecture is:

```text
Failure
   ↓
Diagnosis
   ↓
Safe fix identification
   ↓
Explicit fix ID
   ↓
Controlled state mutation
   ↓
Retry
```

The LLM MUST NOT be given unrestricted authority to:

- execute arbitrary Python
- modify arbitrary files
- modify production infrastructure
- bypass reviewer gates
- bypass authorization

Safe fixes should remain explicitly defined.

---

# 15. MODEL TRAINING

MLflow is used for:

```text
experiments
parameters
metrics
artifacts
model tracking
model versions
```

Training must use actual ML execution.

Do not introduce mock training results.

---

# 16. MODEL REGISTRY

Models have lifecycle stages such as:

```text
Development
Staging
Production
```

Model promotion must respect:

- reviewer gates
- RBAC
- audit logging
- deployment policies

---

# 17. DEPLOYMENT

Current deployment capability is **local Docker deployment**.

Cloud deployment is NOT currently considered implemented.

Do not claim:

```text
AWS ECR
AWS ECS
SageMaker
GCP Vertex
Azure ML
```

unless those integrations are actually implemented and tested.

Cloud deployment is intentionally deferred.

---

# 18. DATA PROCESSING DIRECTION

The next major engineering phase is:

**Robust and scalable tabular data processing.**

The intended direction is:

```text
Dataset
   ↓
Profiler
   ↓
Execution Plan
   ↓
Adaptive Data Engine
   ├── Polars
   ├── Pandas
   └── Dask
```

Polars should be preferred for efficient local tabular processing.

Dask should be used when datasets require partitioned/out-of-core execution.

Pandas remains a compatibility layer.

Do NOT simply replace Pandas everywhere.

---

# 19. DATA ENGINE RULE

Agents should not independently decide how to load/process large datasets.

Prefer:

```text
Dataset
   ↓
Profiler
   ↓
ExecutionPlan
   ↓
DataEngine
   ↓
Agent
```

The execution engine should be selected based on factors such as:

```text
dataset size
estimated memory
available memory
file format
operation type
compatibility requirements
```

---

# 20. NLP / COMPUTER VISION

NLP, computer vision, and multimodal ML are NOT part of the current implementation phase.

Do not pretend Dask/Polars solves these problems.

Future architecture may support:

```text
Tabular
Text
Image
Time Series
Multimodal
```

but current work is focused on robust tabular ML.

---

# 21. SECURITY

Existing security concepts include:

```text
JWT
OAuth
RBAC
API keys
rate limiting
audit logging
```

Do not weaken security to simplify implementation.

Never expose:

- secrets
- API keys
- credentials
- private reasoning
- sensitive infrastructure details

to frontend users.

---

# 22. OBSERVABILITY

Production-oriented work should consider:

```text
structured logging
metrics
tracing
correlation IDs
task telemetry
agent telemetry
LLM telemetry
deployment telemetry
```

Every significant workflow should be traceable through:

```text
request_id
correlation_id
workflow_id
task_id
agent_id
experiment_id
model_id
deployment_id
```

---

# 23. FRONTEND RULES

Preserve the current UI.

Do not introduce unnecessary:

- redesigns
- new visual systems
- excessive animations
- gradients
- generic AI aesthetics
- unnecessary component rewrites

Realtime behavior should make the existing UI more alive through actual state changes.

---

# 24. TESTING PRINCIPLES

Every major capability must be tested behaviorally.

Do not consider:

```text
file exists
class exists
function exists
endpoint exists
```

as sufficient.

Prefer:

```text
input
→ execution
→ state transition
→ event
→ output
```

Tests should include failure conditions.

---

# 25. FAILURE-FIRST THINKING

For every major feature ask:

```text
What happens if the worker dies?
What happens if Redis disappears?
What happens if PostgreSQL disconnects?
What happens if the LLM times out?
What happens if the same request arrives twice?
What happens if the browser disconnects?
What happens if an event arrives twice?
What happens if an event is missed?
What happens if the dataset is too large?
What happens if a deployment fails?
```

Production readiness means handling failure, not just the happy path.

---

# 26. DO NOT OVER-ENGINEER

Do not add infrastructure simply because it sounds production-grade.

Every new component must have a concrete reason.

Prefer the simplest architecture that provides:

```text
correctness
reliability
observability
security
scalability
maintainability
```

---

# 27. TASK EXECUTION PROTOCOL

When given a new implementation task:

### Step 1

Read:

```text
CLAUDE.md
PROJECT_STATE.md
```

### Step 2

Determine:

```text
Which subsystem?
Which files?
Which dependencies?
```

### Step 3

Inspect only relevant code.

### Step 4

Plan the smallest coherent implementation.

### Step 5

Implement.

### Step 6

Run targeted tests.

### Step 7

Run broader tests only if the change affects shared infrastructure.

### Step 8

Update `PROJECT_STATE.md` if architecture, capability, files, or current phase changed.

### Step 9

Report:

```text
changed
tested
not tested
remaining risks
```

---

# 28. NEVER DO THIS

Do NOT:

- rescan the entire repository unnecessarily
- rewrite working architecture
- replace existing libraries without justification
- redesign the UI without being asked
- introduce mock implementations
- silently change product scope
- claim unsupported capabilities
- create duplicate services
- create duplicate state management
- bypass security
- expose private reasoning
- execute arbitrary LLM-generated code
- implement cloud deployment unless explicitly requested

---

# 29. WHEN TO PERFORM A FULL REPOSITORY AUDIT

A full repository inspection is justified only when explicitly requested, for example:

```text
"Audit the entire project."
"Find all architecture inconsistencies."
"Verify every capability."
"Prepare the project for production."
"Check the entire codebase for security issues."
```

Otherwise use targeted inspection.

---

# 30. PROJECT CONTEXT PRIORITY

When information conflicts:

```text
Current source code
        ↓
PROJECT_STATE.md
        ↓
CLAUDE.md
        ↓
README
```

The actual source code is authoritative for implementation behavior.

`PROJECT_STATE.md` is authoritative for current project status unless the source code clearly contradicts it.

`CLAUDE.md` contains stable engineering rules and architectural principles.

---

# 31. STATE FILE MAINTENANCE

After meaningful implementation changes, update:

```text
PROJECT_STATE.md
```

Do not rewrite the entire state file unnecessarily.

Only update changed sections.

Keep it concise.

The purpose of `PROJECT_STATE.md` is to prevent future agents from rediscovering the project's current state.