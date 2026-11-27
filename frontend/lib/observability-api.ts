/**
 * Phase 4 Observability & Operational Intelligence API Client.
 * Strictly typed against /api/v1/observability/* endpoints.
 */

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_URL = `${BASE_URL}/api/v1`;

function getToken(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem("ml_token") || sessionStorage.getItem("ml_token") || "";
}

async function obsRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
    ...options,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`Observability API ${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

// ── Types ────────────────────────────────────────────────────────────────────

export type TimeRange = "1h" | "6h" | "24h" | "7d" | "30d" | "all";

export interface ObservabilityOverview {
  time_range: string;
  generated_at: string;
  workflows: {
    total: number;
    running: number;
    successful: number;
    failed: number;
    cancelled: number;
    success_rate: number | null;
    avg_duration_seconds: number | null;
    p95_duration_seconds: number | null;
    p95_supported: boolean;
  };
  agents: {
    total_executions: number;
    successful_executions: number;
    failed_executions: number;
    retry_rate: number | null;
    avg_latency_seconds: number | null;
    p95_latency_seconds: number | null;
    recurring_failure_agents: { agent_id: string; failure_count: number }[];
  };
  reliability: {
    workflow_failure_rate: number | null;
    agent_failure_rate: number | null;
    timeout_rate: number | null;
    tool_failure_rate: number | null;
    recovery_success_rate: number | null;
    escalation_rate: number | null;
    critical_policy_violations: number;
  };
  grounding_and_quality: {
    total_claims: number;
    verified_claims: number;
    partially_verified_claims: number;
    unverified_claims: number;
    contradicted_claims: number;
    evidence_validation_failures: number;
    evaluation_pass_rate: number | null;
    evaluation_runs_count: number;
    regression_alerts: number;
    quality_gate_failures: number;
  };
  llm_and_resources: {
    llm_requests: number;
    total_tokens: number;
    estimated_cost_usd: number | null;
    cost_status: string;
    unpriced_llm_calls: number;
    provider_distribution: Record<string, number>;
    tool_execution_volume: number;
    open_incidents: number;
  };
}

export interface TraceSummary {
  workflow_id: string;
  trace_id: string;
  project_id: string;
  project_name: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  duration_seconds: number | null;
  execution_count: number;
  agents: string[];
  retry_count: number;
  llm_calls_count: number;
  tool_calls_count: number;
  total_tokens: number;
  providers: string[];
  models: string[];
  failure_categories: string[];
  self_healed: boolean;
  evaluation_outcome: string;
  claims_summary: Record<string, number>;
  has_errors: boolean;
}

export interface WaterfallSpan {
  span_id: string;
  parent_span_id: string | null;
  span_type: "workflow" | "agent" | "retry" | "llm" | "tool" | "validation" | "recovery";
  name: string;
  agent_id: string | null;
  attempt?: number;
  status: string;
  validation_status?: string | null;
  failure_category?: string | null;
  error_message?: string | null;
  provider?: string;
  model?: string;
  tokens?: number;
  tool_name?: string;
  start_offset_ms: number;
  duration_ms: number;
  started_at?: string | null;
  completed_at?: string | null;
  is_parallel?: boolean;
}

export interface ExecutionDetail {
  execution_id: string;
  parent_execution_id: string | null;
  workflow_id: string;
  trace_id: string;
  project_id: string;
  agent_id: string;
  agent_version: string;
  attempt: number;
  status: string;
  validation_status: string | null;
  failure_category: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_seconds: number | null;
  retry_count: number;
  error_message: string | null;
  budget_usage: Record<string, unknown>;
  llm_calls: Array<{
    call_id: string;
    provider?: string;
    model?: string;
    prompt_version?: string;
    prompt_tokens?: number;
    completion_tokens?: number;
    total_tokens?: number;
    cost_usd?: number | null;
    cost_source?: string;
    duration_ms?: number;
    status?: string;
    error?: string | null;
    prompt_preview?: string | null;
    response_preview?: string | null;
  }>;
  tool_calls: Array<{
    tool_call_id: string;
    tool_name: string;
    status: string;
    duration_ms: number;
    sanitized_args?: Record<string, unknown>;
    result_summary?: string | null;
    error?: string | null;
    failure_category?: string | null;
  }>;
  validation_result: Record<string, unknown> | null;
  state_mutations: Record<string, unknown>;
  recovery_outcome: Record<string, unknown> | null;
  input_artifacts: Array<Record<string, unknown>>;
  output_artifacts: Array<Record<string, unknown>>;
  claims: Array<{
    claim_id: string;
    statement: string;
    claim_type: string;
    verification_status: string;
    confidence: number;
    evidence_refs: string[];
    verification_details: Record<string, unknown>;
  }>;
  evidence: Array<{
    evidence_id: string;
    evidence_type: string;
    source_type: string;
    source_identifier: string;
    artifact_ref?: string | null;
    sha256_hash?: string | null;
    verification_status: string;
  }>;
}

export interface TraceDetailResponse {
  workflow_id: string;
  trace_id: string;
  project_id: string;
  project_name: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number;
  prompts_included: boolean;
  spans: WaterfallSpan[];
  executions: ExecutionDetail[];
  provenance_edges_count: number;
}

export interface AgentPerformanceMetric {
  agent_id: string;
  contract_version: string | null;
  execution_volume: number;
  successful_executions: number;
  failed_executions: number;
  success_rate: number | null;
  failure_rate: number | null;
  avg_duration_seconds: number | null;
  p50_duration_seconds: number | null;
  p95_duration_seconds: number | null;
  retry_frequency: number | null;
  escalation_frequency: number | null;
  tool_usage_count: number;
  llm_calls_count: number;
  total_tokens: number;
  estimated_cost_usd: number | null;
  contract_violations: number;
  claims_total: number;
  claims_verified: number;
  grounding_rate: number | null;
  failure_categories: Record<string, number>;
  recent_executions: Array<{
    execution_id: string;
    workflow_id: string;
    status: string;
    duration_seconds: number | null;
    started_at: string | null;
  }>;
}

export interface EvaluationAnalyticsResponse {
  total: number;
  runs: Array<{
    id: string;
    run_name: string;
    run_type: string;
    status: string;
    target_type: string;
    dataset_id: string | null;
    total_cases: number;
    passed_cases: number;
    failed_cases: number;
    error_cases: number;
    overall_score: number;
    aggregated_metrics: Record<string, unknown>;
    created_at: string | null;
    quality_gates: Array<{
      gate_id: string;
      decision: string;
      overall_passed: boolean;
      violations: string[];
      warnings: string[];
    }>;
    cases: Array<{
      id: string;
      case_id: string;
      status: string;
      overall_score: number;
      duration_ms: number;
      workflow_id: string | null;
      failure_reason: string | null;
      evaluators: Array<{
        evaluator_name: string;
        evaluator_type: string;
        passed: boolean;
        score: number;
        metrics: Record<string, unknown>;
        failure_message: string | null;
      }>;
    }>;
  }>;
  trend: Array<{
    run_id: string;
    run_name: string;
    overall_score: number;
    pass_rate: number;
    created_at: string | null;
  }>;
  baselines: Array<{
    id: string;
    name: string;
    version: string;
    run_id: string;
    baseline_metrics: Record<string, unknown>;
    created_at: string | null;
  }>;
  quality_gate_results: Array<{
    id: string;
    gate_id: string;
    run_id: string;
    baseline_id: string | null;
    decision: string;
    overall_passed: boolean;
    violations: string[];
    warnings: string[];
    created_at: string | null;
  }>;
}

export interface GroundingAnalyticsResponse {
  summary: {
    total_claims: number;
    verified_claims: number;
    partially_verified_claims: number;
    unverified_claims: number;
    contradicted_claims: number;
    total_evidence_records: number;
    invalid_evidence_count: number;
    provenance_edges_count: number;
    evidence_coverage_rate: number | null;
    claim_verification_rate: number | null;
  };
  agent_breakdown: Array<{
    agent_id: string;
    total: number;
    verified: number;
    partially_verified: number;
    unverified: number;
    contradicted: number;
    with_evidence_refs: number;
    coverage_rate: number | null;
    verification_rate: number | null;
  }>;
  claims: {
    total: number;
    items: Array<{
      claim_id: string;
      statement: string;
      claim_type: string;
      verification_status: string;
      confidence: number;
      agent_id: string;
      workflow_id: string;
      execution_id: string;
      project_id: string;
      project_name: string;
      evidence_refs: string[];
      resolved_evidence: Array<{
        evidence_id: string;
        evidence_type: string;
        source_identifier: string;
        artifact_ref?: string | null;
        sha256_hash?: string | null;
        verification_status: string;
      }>;
      verification_details: Record<string, unknown>;
      created_at: string | null;
    }>;
  };
}

export interface SelfHealingAnalyticsResponse {
  summary: {
    failure_events: number;
    recovery_attempts: number;
    repair_accepted: number;
    repair_rejected: number;
    recovery_verified: number;
    recovery_failed: number;
    escalations: number;
    avg_recovery_latency_seconds: number | null;
    failure_classifications: Record<string, number>;
  };
  events: {
    total: number;
    items: Array<{
      execution_id: string;
      workflow_id: string;
      trace_id: string;
      project_id: string;
      project_name: string;
      agent_id: string;
      attempt: number;
      failure_category: string;
      original_failure: string | null;
      applied_repair: string | null;
      repair_source: string | null;
      lifecycle_stage: string;
      repair_attempted: boolean;
      repair_accepted: boolean;
      repair_rejected: boolean;
      recovery_verified: boolean;
      escalated: boolean;
      validation_after_repair: string | null;
      workflow_outcome: string;
      timestamp: string | null;
    }>;
  };
}

export interface CostAnalyticsResponse {
  time_range: string;
  pricing_catalog: {
    version: string;
    currency: string;
    models: Array<{
      provider: string;
      model_pattern: string;
      input_per_1m_usd: number;
      output_per_1m_usd: number;
      tier: string;
    }>;
  };
  llm_usage: {
    requests: number;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    estimated_cost_usd: number | null;
    priced_calls: number;
    unpriced_calls: number;
    cost_basis: string;
  };
  operational_usage: {
    executions: number;
    tool_executions: number;
    total_duration_seconds: number;
    retries: number;
  };
  by_provider: CostBucket[];
  by_model: CostBucket[];
  by_agent: CostBucket[];
  by_workflow: CostBucket[];
  daily_trend: CostBucket[];
}

export interface CostBucket {
  key: string;
  requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number | null;
  has_known_cost: boolean;
  unpriced_calls: number;
  cost_basis: string;
}

export interface SystemHealthResponse {
  overall_status: string;
  checked_at: string;
  dependencies: Array<{
    name: string;
    component: string;
    status: "up" | "degraded" | "down" | "unknown";
    latency_ms: number | null;
    detail: string;
    workers?: string[];
    free_gb?: number;
    total_gb?: number;
    used_pct?: number;
  }>;
  llm_provider: {
    configured: boolean;
    default_model: string;
    base_url: string;
    mode: string;
  };
  event_outbox: {
    pending: number | null;
    published: number | null;
    failed: number | null;
    dead_letter: number | null;
    event_log_total: number | null;
  };
  prometheus: {
    available: boolean;
    http_requests_total?: number;
    http_5xx_total?: number;
    http_error_rate?: number;
    harness_executions_total?: number;
    tool_calls_total?: number;
    validation_failures_total?: number;
    budget_exhaustions_total?: number;
    pipelines_active?: number;
  };
}

export interface ObsAlertRule {
  id: string;
  name: string;
  description: string | null;
  rule_type: string;
  severity: "critical" | "high" | "medium" | "low";
  metric_name: string;
  operator: string;
  threshold: number;
  window_minutes: number;
  project_id: string | null;
  agent_id: string | null;
  enabled: boolean;
  created_at: string | null;
}

export interface ObsIncident {
  id: string;
  fingerprint: string;
  rule_id: string | null;
  rule_type: string;
  severity: string;
  status: "open" | "acknowledged" | "resolved";
  title: string;
  summary: string;
  metric_name: string | null;
  metric_value: number | null;
  threshold_value: number | null;
  project_id: string | null;
  workflow_id: string | null;
  trace_id: string | null;
  agent_id: string | null;
  evaluation_run_id: string | null;
  occurrence_count: number;
  first_seen_at: string | null;
  last_seen_at: string | null;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  resolution_note: string | null;
}

// ── Client Methods ───────────────────────────────────────────────────────────

function toQs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  });
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const obsApi = {
  getOverview: (params?: { time_range?: string; project_id?: string }) =>
    obsRequest<ObservabilityOverview>(`/observability/overview${toQs(params || {})}`),

  listTraces: (params?: {
    time_range?: string;
    project_id?: string;
    status?: string;
    agent_id?: string;
    model?: string;
    provider?: string;
    failure_category?: string;
    eval_outcome?: string;
    search?: string;
    limit?: number;
    offset?: number;
  }) =>
    obsRequest<{ total: number; limit: number; offset: number; items: TraceSummary[] }>(
      `/observability/traces${toQs(params || {})}`
    ),

  getTraceDetail: (traceOrWorkflowId: string, includePrompts = false) =>
    obsRequest<TraceDetailResponse>(
      `/observability/traces/${encodeURIComponent(traceOrWorkflowId)}${toQs({ include_prompts: includePrompts })}`
    ),

  getExecutionDetail: (executionId: string, includePrompts = false) =>
    obsRequest<ExecutionDetail>(
      `/observability/executions/${encodeURIComponent(executionId)}${toQs({ include_prompts: includePrompts })}`
    ),

  getAgentPerformance: (params?: { time_range?: string; project_id?: string }) =>
    obsRequest<{ time_range: string; agents: AgentPerformanceMetric[] }>(
      `/observability/agents/performance${toQs(params || {})}`
    ),

  getEvaluations: (params?: { time_range?: string; limit?: number; offset?: number }) =>
    obsRequest<EvaluationAnalyticsResponse>(`/observability/evaluations${toQs(params || {})}`),

  runCuratedEvalSuite: (runName: string) =>
    obsRequest<Record<string, unknown>>("/evaluation/runs", {
      method: "POST",
      body: JSON.stringify({ run_name: runName, run_type: "suite" }),
    }),

  getGrounding: (params?: {
    time_range?: string;
    project_id?: string;
    agent_id?: string;
    verification_status?: string;
    limit?: number;
    offset?: number;
  }) => obsRequest<GroundingAnalyticsResponse>(`/observability/grounding${toQs(params || {})}`),

  getSelfHealing: (params?: { time_range?: string; project_id?: string; limit?: number; offset?: number }) =>
    obsRequest<SelfHealingAnalyticsResponse>(`/observability/self-healing${toQs(params || {})}`),

  getCosts: (params?: {
    time_range?: string;
    project_id?: string;
    agent_id?: string;
    provider?: string;
    model?: string;
  }) => obsRequest<CostAnalyticsResponse>(`/observability/costs${toQs(params || {})}`),

  getSystemHealth: () => obsRequest<SystemHealthResponse>("/observability/system-health"),

  listAlertRules: (projectId?: string) =>
    obsRequest<ObsAlertRule[]>(`/observability/alerts/rules${toQs({ project_id: projectId })}`),

  createAlertRule: (payload: {
    name: string;
    description?: string;
    rule_type: string;
    severity: string;
    metric_name: string;
    operator: string;
    threshold: number;
    window_minutes: number;
    project_id?: string;
    agent_id?: string;
  }) =>
    obsRequest<ObsAlertRule>("/observability/alerts/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  toggleAlertRule: (ruleId: string, enabled: boolean) =>
    obsRequest<ObsAlertRule>(`/observability/alerts/rules/${ruleId}`, {
      method: "PUT",
      body: JSON.stringify({ enabled }),
    }),

  deleteAlertRule: (ruleId: string) =>
    obsRequest<{ status: string }>(`/observability/alerts/rules/${ruleId}`, {
      method: "DELETE",
    }),

  evaluateAlerts: (projectId?: string) =>
    obsRequest<{ rules_evaluated: number; incidents_triggered: number; evaluated_at: string }>(
      `/observability/alerts/evaluate${toQs({ project_id: projectId })}`,
      { method: "POST" }
    ),

  listIncidents: (params?: { status?: string; severity?: string; project_id?: string; limit?: number; offset?: number }) =>
    obsRequest<{ total: number; items: ObsIncident[] }>(`/observability/alerts/incidents${toQs(params || {})}`),

  acknowledgeIncident: (incidentId: string) =>
    obsRequest<ObsIncident>(`/observability/alerts/incidents/${incidentId}/acknowledge`, {
      method: "POST",
    }),

  resolveIncident: (incidentId: string, note?: string) =>
    obsRequest<ObsIncident>(`/observability/alerts/incidents/${incidentId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),
};
