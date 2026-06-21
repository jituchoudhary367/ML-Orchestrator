"use client";

import { useEffect, useState } from "react";
import { GitBranch, Play, StopCircle, RefreshCw, AlertTriangle, CheckCircle2, Loader2, XCircle, Zap } from "lucide-react";
import { api, PipelineStatus, StageStatus } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";

const STAGE_DISPLAY: Record<string, string> = {
  planner: "📋 Planner",
  analyst: "🔍 Data Analyst",
  cleaner: "🧹 Data Cleaner",
  feature_engineer: "⚙️ Feature Engineer",
  model_selector: "🎯 Model Selector",
  trainer: "🏋️ Trainer",
  evaluator: "📊 Evaluator",
  reviewer_pre: "🔒 Reviewer (Pre-Deploy)",
  deployer: "🚀 Deployer",
  reviewer_post: "🔒 Reviewer (Post-Deploy)",
  monitor: "👁️ Monitor",
};

const STATUS_STYLE: Record<string, { bg: string; text: string; border: string }> = {
  pending: { bg: "bg-gray-500/10", text: "text-gray-400", border: "border-gray-500/30" },
  running: { bg: "bg-blue-500/10", text: "text-blue-400", border: "border-blue-500/30" },
  done: { bg: "bg-green-500/10", text: "text-green-400", border: "border-green-500/30" },
  failed: { bg: "bg-red-500/10", text: "text-red-400", border: "border-red-500/30" },
  healing: { bg: "bg-purple-500/10", text: "text-purple-400", border: "border-purple-500/30" },
  blocked: { bg: "bg-amber-500/10", text: "text-amber-400", border: "border-amber-500/30" },
  skipped: { bg: "bg-gray-500/5", text: "text-gray-500", border: "border-gray-600/20" },
};

const STATUS_ICON: Record<string, React.ReactNode> = {
  pending: <div className="w-2.5 h-2.5 rounded-full bg-gray-400" />,
  running: <Loader2 className="w-3.5 h-3.5 animate-spin" />,
  done: <CheckCircle2 className="w-3.5 h-3.5" />,
  failed: <XCircle className="w-3.5 h-3.5" />,
  healing: <RefreshCw className="w-3.5 h-3.5 animate-spin" />,
  blocked: <AlertTriangle className="w-3.5 h-3.5" />,
  skipped: <div className="w-2.5 h-2.5 rounded-full bg-gray-600" />,
};

export default function WorkflowsPage() {
  const { isTeamLead } = useAuth();
  const [projectId, setProjectId] = useState("");
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [overriding, setOverriding] = useState(false);
  const [overrideJustification, setOverrideJustification] = useState("");
  const [expandedStage, setExpandedStage] = useState<string | null>(null);

  const loadStatus = async () => {
    if (!projectId) return;
    setLoading(true);
    try {
      const s = await api.getPipelineStatus(projectId);
      setStatus(s);
    } catch { /* ignore */ }
    finally { setLoading(false); }
  };

  const startPipeline = async () => {
    if (!projectId) return;
    setStarting(true);
    try {
      await api.startPipeline(projectId);
      setTimeout(loadStatus, 1000);
    } catch (e) { alert(String(e)); }
    finally { setStarting(false); }
  };

  const overrideBlock = async () => {
    if (!overrideJustification.trim()) return;
    setOverriding(true);
    try {
      await api.overrideReviewer(projectId, overrideJustification);
      setOverrideJustification("");
      setTimeout(loadStatus, 1500);
    } catch (e) { alert(String(e)); }
    finally { setOverriding(false); }
  };

  // Auto-refresh while running
  useEffect(() => {
    if (!status) return;
    const isRunning = ["running", "retraining"].includes(status.overall_status);
    if (!isRunning) return;
    const interval = setInterval(loadStatus, 3000);
    return () => clearInterval(interval);
  }, [status, projectId]);

  const completed = status?.stages.filter(s => s.status === "done").length ?? 0;
  const total = status?.stages.length ?? 0;
  const progress = total ? (completed / total) * 100 : 0;

  return (
    <div className="p-6 space-y-6 max-w-4xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <GitBranch className="w-6 h-6 text-blue-400" /> Workflows
        </h1>
        <p className="text-[var(--text-muted)] text-sm mt-1">Run and monitor your 9-stage ML pipeline</p>
      </div>

      {/* Project input + controls */}
      <div className="glass-card p-5 space-y-3">
        <div className="flex gap-2 flex-wrap">
          <input
            placeholder="Enter Project ID..."
            value={projectId}
            onChange={e => setProjectId(e.target.value)}
            className="flex-1 min-w-48 px-4 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
            style={{ borderColor: "var(--border)" }}
          />
          <button
            onClick={loadStatus}
            disabled={!projectId || loading}
            className="flex items-center gap-2 px-4 py-2 rounded-lg border text-sm transition-colors hover:bg-white/5 disabled:opacity-40"
            style={{ borderColor: "var(--border)", color: "var(--text-secondary)" }}
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            Refresh
          </button>
          <button
            onClick={startPipeline}
            disabled={!projectId || starting}
            className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold disabled:opacity-50"
            style={{ background: "var(--gradient-accent)" }}
          >
            {starting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            Start Pipeline
          </button>
        </div>
      </div>

      {status && (
        <>
          {/* Overall status bar */}
          <div className="glass-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold text-white capitalize">{status.overall_status}</span>
                {status.current_stage && (
                  <span className="text-xs text-[var(--text-muted)]">
                    · {STAGE_DISPLAY[status.current_stage] ?? status.current_stage}
                  </span>
                )}
              </div>
              <span className="text-xs text-[var(--text-muted)]">{completed}/{total} stages</span>
            </div>
            <div className="h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.06)" }}>
              <div
                className="h-full rounded-full transition-all duration-500"
                style={{ width: `${progress}%`, background: "var(--gradient-accent)" }}
              />
            </div>
          </div>

          {/* Reviewer override (blocked only) */}
          {status.overall_status === "blocked" && isTeamLead && (
            <div className="glass-card p-5 border-amber-500/30" style={{ borderColor: "rgba(251,191,36,0.3)", background: "rgba(251,191,36,0.04)" }}>
              <div className="flex items-center gap-2 mb-3">
                <AlertTriangle className="w-5 h-5 text-amber-400" />
                <h2 className="text-sm font-semibold text-amber-300">Pipeline Blocked by Reviewer Agent</h2>
              </div>
              {status.stages.find(s => s.status === "blocked") && (
                <p className="text-sm text-[var(--text-muted)] mb-3">
                  Reason: {status.stages.find(s => s.status === "blocked")?.reviewer_reason}
                </p>
              )}
              <div className="flex gap-2">
                <input
                  placeholder="Override justification (required)..."
                  value={overrideJustification}
                  onChange={e => setOverrideJustification(e.target.value)}
                  className="flex-1 px-3 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
                  style={{ borderColor: "rgba(251,191,36,0.3)" }}
                />
                <button
                  onClick={overrideBlock}
                  disabled={overriding || !overrideJustification.trim()}
                  className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/30 hover:bg-amber-500/30 transition-colors disabled:opacity-50"
                >
                  {overriding ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}
                  Override
                </button>
              </div>
            </div>
          )}

          {/* Stage tracker */}
          <div className="space-y-2">
            {status.stages.map((stage, i) => {
              const style = STATUS_STYLE[stage.status] ?? STATUS_STYLE.pending;
              const isExpanded = expandedStage === stage.agent_name;
              const hasDetails = stage.output || stage.error || stage.logs || stage.reviewer_reason;

              return (
                <div
                  key={stage.agent_name}
                  className={`glass-card overflow-hidden transition-all ${hasDetails ? "cursor-pointer" : ""}`}
                  onClick={() => hasDetails && setExpandedStage(isExpanded ? null : stage.agent_name)}
                >
                  <div className="p-4 flex items-center gap-3">
                    {/* Step number */}
                    <div className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold shrink-0"
                      style={{ background: "rgba(255,255,255,0.06)", color: "var(--text-muted)" }}>
                      {i + 1}
                    </div>

                    {/* Status dot */}
                    <div className={`shrink-0 ${style.text}`}>
                      {STATUS_ICON[stage.status] ?? STATUS_ICON.pending}
                    </div>

                    {/* Name */}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-white">
                          {STAGE_DISPLAY[stage.agent_name] ?? stage.agent_name}
                        </span>
                        <span className={`text-xs px-1.5 py-0.5 rounded border font-medium ${style.bg} ${style.text} ${style.border}`}>
                          {stage.status}
                        </span>
                        {stage.reviewer_decision && (
                          <span className={`text-xs px-1.5 py-0.5 rounded border font-medium ${
                            stage.reviewer_decision === "approved" ? "bg-green-500/10 text-green-400 border-green-500/30" :
                            stage.reviewer_decision === "blocked" ? "bg-red-500/10 text-red-400 border-red-500/30" :
                            "bg-amber-500/10 text-amber-400 border-amber-500/30"
                          }`}>
                            {stage.reviewer_decision}
                          </span>
                        )}
                      </div>
                      {stage.duration_seconds != null && (
                        <div className="text-xs text-[var(--text-muted)] mt-0.5">{stage.duration_seconds.toFixed(1)}s</div>
                      )}
                    </div>
                  </div>

                  {/* Expanded details */}
                  {isExpanded && hasDetails && (
                    <div className="px-4 pb-4 pt-0 space-y-2 border-t" style={{ borderColor: "var(--border)" }}>
                      {stage.error && (
                        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300 font-mono whitespace-pre-wrap">
                          {stage.error}
                        </div>
                      )}
                      {stage.reviewer_reason && (
                        <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 text-xs text-amber-300">
                          Reviewer: {stage.reviewer_reason}
                        </div>
                      )}
                      {stage.output && Object.keys(stage.output).length > 0 && (
                        <pre className="text-xs text-[var(--text-muted)] font-mono whitespace-pre-wrap overflow-auto max-h-48">
                          {JSON.stringify(stage.output, null, 2)}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}

      {!status && !loading && projectId && (
        <div className="glass-card p-12 text-center">
          <GitBranch className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-3" />
          <p className="text-[var(--text-secondary)]">Enter a Project ID and click "Refresh" to see pipeline status.</p>
        </div>
      )}
    </div>
  );
}
