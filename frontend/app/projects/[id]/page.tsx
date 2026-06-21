"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, PipelineStatus, StageStatus } from "@/lib/api";
import {
  Brain,
  ChevronLeft,
  CheckCircle2,
  XCircle,
  Loader2,
  Clock,
  RefreshCw,
  ChevronDown,
  ChevronRight,
  BarChart3,
  Eye,
  AlertTriangle,
} from "lucide-react";
import { formatDuration } from "@/lib/utils";

const STATUS_CONFIG: Record<string, { icon: React.ReactNode; color: string; label: string }> = {
  pending:   { icon: <Clock className="w-4 h-4" />,              color: "text-gray-400",  label: "Pending" },
  running:   { icon: <Loader2 className="w-4 h-4 animate-spin" />, color: "text-blue-400",  label: "Running" },
  done:      { icon: <CheckCircle2 className="w-4 h-4" />,       color: "text-green-400", label: "Done" },
  failed:    { icon: <XCircle className="w-4 h-4" />,            color: "text-red-400",   label: "Failed" },
  retrying:  { icon: <RefreshCw className="w-4 h-4 animate-spin" />, color: "text-amber-400", label: "Retrying" },
};

function JsonViewer({ data }: { data: unknown }) {
  if (!data) return null;
  return (
    <pre className="text-xs bg-[var(--bg-base)] rounded-lg p-4 overflow-auto max-h-64 text-green-300 border border-[var(--border)]">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

function StageCard({ stage, index, isLast }: { stage: StageStatus; index: number; isLast: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const cfg = STATUS_CONFIG[stage.status] ?? STATUS_CONFIG.pending;

  return (
    <div className="relative">
      {/* Connector line */}
      {!isLast && (
        <div
          className={`stage-connector absolute left-[22px] top-[52px] ${
            stage.status === "done" ? "done" : stage.status === "running" ? "running" : ""
          }`}
          style={{ height: "24px", zIndex: 0 }}
        />
      )}

      <div className={`glass-card p-4 transition-all ${stage.status === "running" ? "glow-blue" : ""}`}>
        <div
          className="flex items-center gap-3 cursor-pointer select-none"
          onClick={() => stage.output && setExpanded(!expanded)}
        >
          {/* Status circle */}
          <div
            className={`flex-shrink-0 w-9 h-9 rounded-full flex items-center justify-center border-2 transition-all ${
              stage.status === "done" ? "border-green-500 bg-green-500/10" :
              stage.status === "running" ? "border-blue-500 bg-blue-500/10" :
              stage.status === "failed" ? "border-red-500 bg-red-500/10" :
              "border-[var(--border)] bg-[var(--bg-surface)]"
            }`}
          >
            <span className={cfg.color}>{cfg.icon}</span>
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-white">{stage.display_name}</span>
              <span className={`text-xs ${cfg.color}`}>{cfg.label}</span>
              {stage.duration_seconds && (
                <span className="text-xs text-[var(--text-muted)]">
                  {formatDuration(stage.duration_seconds)}
                </span>
              )}
            </div>
            {stage.status === "running" && (
              <div className="h-1 mt-2 rounded-full bg-[var(--border)] overflow-hidden">
                <div className="h-full bg-blue-500 rounded-full animate-pulse" style={{ width: "60%" }} />
              </div>
            )}
            {stage.error && (
              <p className="text-xs text-red-400 mt-1 truncate">{stage.error}</p>
            )}
          </div>

          {stage.output && (
            <div className="text-[var(--text-muted)]">
              {expanded ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
            </div>
          )}
        </div>

        {/* Expanded output */}
        {expanded && stage.output && (
          <div className="mt-4 pt-4 border-t border-[var(--border)] space-y-2">
            <p className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">Agent Output</p>
            <JsonViewer data={stage.output} />
          </div>
        )}
      </div>
    </div>
  );
}

export default function ProjectDashboard() {
  const params = useParams();
  const projectId = params.id as string;

  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchStatus = useCallback(async () => {
    try {
      const s = await api.getPipelineStatus(projectId);
      setStatus(s);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load status");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    fetchStatus();
    // Poll every 3 seconds while running
    const interval = setInterval(() => {
      if (status?.overall_status === "running" || status?.overall_status === "retraining" || !status) {
        fetchStatus();
      }
    }, 3000);
    return () => clearInterval(interval);
  }, [fetchStatus, status?.overall_status]);

  const isTerminal = status?.overall_status === "completed" || status?.overall_status === "failed";
  const doneCount = status?.stages.filter((s) => s.status === "done").length ?? 0;
  const totalCount = status?.stages.length ?? 9;
  const progressPct = Math.round((doneCount / totalCount) * 100);

  return (
    <div className="min-h-screen">
      {/* Header */}
      <header className="border-b border-[var(--border)] px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Link href="/" className="flex items-center gap-2 text-[var(--text-secondary)] hover:text-white transition-colors">
            <ChevronLeft className="w-4 h-4" />
            Projects
          </Link>
          <div className="flex items-center gap-3">
            <Brain className="w-5 h-5 text-blue-400" />
            <span className="font-semibold text-white">Pipeline Dashboard</span>
          </div>
        </div>
        {/* Action links */}
        <div className="flex items-center gap-2">
          {isTerminal && (
            <>
              <Link
                href={`/projects/${projectId}/results`}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium bg-green-500/10 text-green-400 border border-green-700 hover:bg-green-500/20 transition-all"
              >
                <BarChart3 className="w-4 h-4" />
                Results
              </Link>
              <Link
                href={`/projects/${projectId}/monitoring`}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium bg-purple-500/10 text-purple-400 border border-purple-700 hover:bg-purple-500/20 transition-all"
              >
                <Eye className="w-4 h-4" />
                Monitoring
              </Link>
            </>
          )}
          <button
            onClick={fetchStatus}
            className="p-2 rounded-lg bg-[var(--bg-surface)] border border-[var(--border)] text-[var(--text-secondary)] hover:text-white transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-6 py-8">
        {/* Overall status + progress */}
        {status && (
          <div className="glass-card p-6 mb-6">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-lg font-bold text-white">
                  Pipeline {status.overall_status === "completed" ? "Complete ✓" :
                            status.overall_status === "failed" ? "Failed ✗" :
                            "Running..."}
                </h2>
                {status.current_stage && (
                  <p className="text-sm text-blue-400 mt-0.5">
                    Currently: {status.current_stage.replace(/_/g, " ")}
                  </p>
                )}
              </div>
              <span className={`text-sm font-bold px-3 py-1 rounded-full border ${
                status.overall_status === "completed" ? "badge-done" :
                status.overall_status === "failed" ? "badge-failed" :
                "badge-running"
              }`}>
                {doneCount}/{totalCount} stages
              </span>
            </div>

            {/* Progress bar */}
            <div className="h-2 rounded-full bg-[var(--bg-surface)] overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-700"
                style={{
                  width: `${progressPct}%`,
                  background: status.overall_status === "failed" ? "var(--accent-red)" : "var(--gradient-accent)",
                }}
              />
            </div>
            <p className="text-right text-xs text-[var(--text-muted)] mt-1">{progressPct}%</p>
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="flex items-center gap-3 p-4 rounded-xl bg-red-500/10 border border-red-700 text-red-400 mb-6">
            <AlertTriangle className="w-5 h-5 flex-shrink-0" />
            <p className="text-sm">{error}</p>
          </div>
        )}

        {/* Loading */}
        {loading && (
          <div className="flex justify-center py-16">
            <Loader2 className="w-10 h-10 animate-spin text-blue-400" />
          </div>
        )}

        {/* Stages */}
        {status && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-[var(--text-secondary)] uppercase tracking-wider mb-4">
              Pipeline Stages
            </h3>
            {status.stages.map((stage, i) => (
              <StageCard
                key={stage.agent_name}
                stage={stage}
                index={i}
                isLast={i === status.stages.length - 1}
              />
            ))}
          </div>
        )}

        {/* CTA on completion */}
        {status?.overall_status === "completed" && (
          <div className="mt-6 glass-card p-6 text-center border-green-700 glow-green">
            <CheckCircle2 className="w-10 h-10 text-green-400 mx-auto mb-3" />
            <h3 className="text-xl font-bold text-white mb-2">Pipeline Complete!</h3>
            <p className="text-[var(--text-secondary)] mb-4">
              Your model has been trained, evaluated, and deployed.
            </p>
            <Link
              href={`/projects/${projectId}/results`}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-semibold"
              style={{ background: "var(--gradient-accent)", boxShadow: "0 0 24px var(--accent-primary-glow)" }}
            >
              <BarChart3 className="w-5 h-5" />
              View Results & Endpoints
            </Link>
          </div>
        )}
      </main>
    </div>
  );
}
