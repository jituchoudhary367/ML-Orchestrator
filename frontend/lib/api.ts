/**
 * API client for ML Orchestrator backend — Phase 2.
 */

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_URL = `${BASE_URL}/api/v1`;

// ── Types ─────────────────────────────────────────────────────────────────

export interface Project {
  id: string;
  name: string;
  objective: string;
  status: "pending" | "running" | "completed" | "failed" | "retraining" | "blocked";
  current_stage?: string;
  problem_type?: string;
  error?: string;
  owner_id?: string;
  team_id?: string;
  archived?: boolean;
  created_at: string;
  updated_at?: string;
}

export interface Dataset {
  id: string;
  project_id: string;
  filename: string;
  file_path: string;
  file_size?: number;
  row_count?: number;
  column_count?: number;
  version: number;
  content_hash?: string;
  parent_id?: string;
  file_type: string;
  created_at: string;
}

export interface StageStatus {
  agent_name: string;
  display_name: string;
  status: "pending" | "running" | "done" | "failed" | "skipped" | "blocked" | "healing";
  output?: Record<string, unknown>;
  logs?: string;
  error?: string;
  started_at?: string;
  completed_at?: string;
  duration_seconds?: number;
  reviewer_decision?: string;
  reviewer_reason?: string;
}

export interface PipelineStatus {
  project_id: string;
  overall_status: string;
  current_stage?: string;
  stages: StageStatus[];
  started_at?: string;
  completed_at?: string;
}

export interface MLModel {
  id: string;
  project_id: string;
  model_name: string;
  version: number;
  deployment_version: number;
  stage: "development" | "staging" | "production" | "archived";
  status: string;
  primary_metric_name?: string;
  primary_metric_value?: number;
  deploy_url?: string;
  docker_image?: string;
  promoted_at?: string;
  created_at: string;
}

export interface Experiment {
  id: string;
  project_id: string;
  name: string;
  status: string;
  mlflow_experiment_id?: string;
  created_at: string;
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  message: string;
  link?: string;
  read: boolean;
  created_at: string;
}

export interface AlertRule {
  id: string;
  name: string;
  metric_name: string;
  threshold: string;
  direction: string;
  channels: Record<string, boolean>;
  enabled: boolean;
  created_at: string;
}

export interface MonitoringReport {
  project_id: string;
  drift_detected: boolean;
  drift_score: number;
  drift_threshold: number;
  feature_drifts: Record<string, number>;
  performance_baseline?: number;
  performance_current?: number;
  performance_drop?: number;
  retrain_recommended: boolean;
  retrain_reason?: string;
  generated_at: string;
}

export interface SimilarRun {
  project_id: string;
  objective: string;
  best_model_name?: string;
  best_model_score?: number;
  similarity_score: number;
}

// ── Helpers ───────────────────────────────────────────────────────────────

function getToken(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem("ml_token") || sessionStorage.getItem("ml_token") || "";
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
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
    throw new Error(`API ${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

// ── API ───────────────────────────────────────────────────────────────────

export interface LLMModelPricing {
  prompt_per_1m?: number | null;
  completion_per_1m?: number | null;
  currency: string;
  display?: string | null;
}

export interface LLMModelMetadata {
  id: string;
  name: string;
  provider: string;
  category: "recommended" | "free" | "paid" | "production" | "preview" | "other";
  categories: string[];
  is_free: boolean;
  is_preview: boolean;
  is_deprecated: boolean;
  is_recommended: boolean;
  pricing?: LLMModelPricing | null;
  context_length?: number | null;
  modalities: string[];
  capabilities: string[];
  description?: string | null;
  owned_by?: string | null;
}

export interface LLMModelsCatalogResponse {
  provider: string;
  models: string[];
  catalog: LLMModelMetadata[];
  cached: boolean;
  source?: string;
  fetched_at: string;
  warnings: string[];
}

export interface LLMSettingsResponse {
  llm_provider?: string | null;
  llm_model?: string | null;
  has_key: boolean;
}

export const api = {
  // ── Auth ────────────────────────────────────────────────────────────────
  login: (email: string, password: string) =>
    request<{ access_token: string; user: Record<string, unknown> }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  register: (email: string, name: string, password: string) =>
    request<{ access_token: string; user: Record<string, unknown> }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, name, password }),
    }),

  forgotPassword: (email: string) =>
    request<{ message: string }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  getMe: () => request<Record<string, unknown>>("/auth/me"),

  updateMe: (data: Record<string, unknown>) =>
    request<Record<string, unknown>>("/auth/me", { method: "PUT", body: JSON.stringify(data) }),

  generateApiKey: () =>
    request<{ api_key: string; note: string }>("/auth/api-keys", { method: "POST" }),

  listUsers: () => request<Record<string, unknown>[]>("/auth/users"),

  listTeams: () => request<{ id: string; name: string; description: string }[]>("/auth/teams"),

  // LLM / BYOK Settings
  getLLMSettings: async () => request<LLMSettingsResponse>("/auth/me/llm-settings"),

  updateLLMSettings: async (
    llm_provider: string,
    llm_model?: string,
    llm_api_key?: string,
    allow_custom_model = false
  ) =>
    request<any>("/auth/me/llm-settings", {
      method: "PUT",
      body: JSON.stringify({ llm_provider, llm_model, llm_api_key, allow_custom_model }),
    }),

  listLLMModels: async (provider: string, api_key?: string, refresh = false) =>
    request<LLMModelsCatalogResponse>("/auth/me/llm-models", {
      method: "POST",
      body: JSON.stringify({ provider, api_key: api_key || undefined, refresh }),
    }),

  // ── Projects ─────────────────────────────────────────────────────────────
  createProject: (name: string, objective: string) =>
    request<Project>("/projects", { method: "POST", body: JSON.stringify({ name, objective }) }),

  listProjects: (params?: { archived?: boolean; skip?: number; limit?: number }) => {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return request<{ projects: Project[]; total: number }>(`/projects${qs ? `?${qs}` : ""}`);
  },

  getProject: (id: string) => request<Project>(`/projects/${id}`),

  deleteProject: (id: string) =>
    fetch(`${API_URL}/projects/${id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${getToken()}` },
    }),

  // ── Datasets ─────────────────────────────────────────────────────────────
  uploadDataset: async (projectId: string, file: File) => {
    const form = new FormData();
    form.append("project_id", projectId);
    form.append("file", file);
    const res = await fetch(`${API_URL}/datasets/upload`, {
      method: "POST",
      headers: { Authorization: `Bearer ${getToken()}` },
      body: form,
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  },

  listDatasets: (projectId?: string) => {
    const qs = projectId ? `?project_id=${projectId}` : "";
    return request<{ datasets: Dataset[]; total: number }>(`/datasets${qs}`);
  },

  getDatasetAnalysis: (datasetId: string) =>
    request<Record<string, unknown>>(`/datasets/${datasetId}/analysis`),

  // ── Workflows ────────────────────────────────────────────────────────────
  startPipeline: (projectId: string, retrainFromStage?: string) =>
    request<{ project_id: string; status: string; message: string }>("/agents/start", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, retrain_from_stage: retrainFromStage }),
    }),

  getPipelineStatus: (projectId: string) =>
    request<PipelineStatus>(`/agents/status/${projectId}`),

  overrideReviewer: (projectId: string, justification: string) =>
    request<Record<string, unknown>>(`/overrides/${projectId}`, {
      method: "POST",
      body: JSON.stringify({ justification }),
    }),

  // ── Models & Experiments ─────────────────────────────────────────────────
  listExperiments: (params?: { limit?: number; project_id?: string }) => {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return request<{ experiments: Experiment[]; total: number }>(`/experiments?${qs}`);
  },

  getLeaderboard: (projectId: string) =>
    request<{ leaderboard: { rank: number; model_name: string; primary_metric: number; is_winner: boolean }[] }>(`/models/${projectId}`),

  listModels: (params?: { skip?: number; limit?: number }) => {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return request<{ models: MLModel[]; total: number }>(`/models?${qs}`);
  },

  getBestModel: (projectId: string) =>
    request<MLModel>(`/models/${projectId}/best`),

  findSimilarRuns: (objective: string) =>
    request<{ similar_runs: SimilarRun[] }>(`/models/similar-runs?objective=${encodeURIComponent(objective)}`),

  semanticSearchProjects: (query: string, limit: number = 5) =>
    request<{ results: { project_id: string; objective: string; best_model_name?: string; best_model_score?: number; similarity_score: number }[] }>(`/projects/search?q=${encodeURIComponent(query)}&limit=${limit}`),

  // ── Deployments ──────────────────────────────────────────────────────────
  listDeployments: (params?: { environment?: string; project_id?: string; skip?: number; limit?: number }) => {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return request<{ deployments: MLModel[]; total: number }>(`/deployments?${qs}`);
  },

  rollbackDeployment: (modelId: string, targetVersionId: string) =>
    request<Record<string, unknown>>(`/deployments/${modelId}/rollback?target_version_id=${targetVersionId}`, { method: "POST" }),

  promoteDeployment: (modelId: string, targetStage: string) =>
    request<Record<string, unknown>>(`/deployments/${modelId}/promote?target_stage=${targetStage}`, { method: "POST" }),

  // ── Monitoring ───────────────────────────────────────────────────────────
  getDriftReport: (projectId: string) =>
    request<MonitoringReport>(`/monitoring/drift/${projectId}`),

  getPerformanceMetrics: (projectId: string) =>
    request<Record<string, unknown>>(`/monitoring/performance/${projectId}`),

  triggerRetrain: (projectId: string) =>
    request<{ project_id: string; status: string; message: string }>(
      `/monitoring/retrain/${projectId}`,
      { method: "POST" }
    ),

  // ── Alert Rules ──────────────────────────────────────────────────────────
  listAlertRules: (projectId: string) =>
    request<AlertRule[]>(`/alerts/${projectId}`),

  createAlertRule: (data: {
    project_id: string; name: string; metric_name: string;
    threshold: number; direction: string; channels: Record<string, boolean>;
  }) => request<{ id: string }>("/alerts", { method: "POST", body: JSON.stringify(data) }),

  deleteAlertRule: (ruleId: string) =>
    request<{ status: string }>(`/alerts/${ruleId}`, { method: "DELETE" }),

  // ── Notifications ────────────────────────────────────────────────────────
  getUnreadCount: () =>
    request<{ count: number }>("/notifications/unread-count"),

  listNotifications: (params?: { unread_only?: boolean; limit?: number }) => {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return request<{ notifications: Notification[]; total: number }>(`/notifications?${qs}`);
  },

  markRead: (id: string) =>
    request<{ status: string }>(`/notifications/${id}/read`, { method: "PUT" }),

  markAllRead: () =>
    request<{ status: string }>("/notifications/read-all", { method: "PUT" }),

  // ── Reports ──────────────────────────────────────────────────────────────
  listReports: (params?: { project_id?: string; limit?: number }) => {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return request<{ reports: { id: string; project_id: string; filename: string; generated_at: string; size_bytes: number }[]; total: number }>(`/reports${qs ? `?${qs}` : ""}`);
  },

  generateReport: (projectId: string) =>
    request<{ status: string }>(`/reports/generate/${projectId}`, { method: "POST" }),

  getReportDownloadUrl: (filename: string) =>
    `${API_URL}/reports/download/${filename}`,
};
