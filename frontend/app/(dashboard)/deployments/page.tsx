"use client";

import { useEffect, useState } from "react";
import { Rocket, RotateCcw, CheckCircle2, XCircle, Loader2, ExternalLink } from "lucide-react";
import { api, MLModel } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { useEventStore } from "@/lib/stores/useEventStore";

const STAGE_COLOR: Record<string, string> = {
  staging: "text-amber-400 border-amber-500/30 bg-amber-500/10",
  production: "text-green-400 border-green-500/30 bg-green-500/10",
  archived: "text-[var(--text-muted)] border-[var(--border)]",
};

export default function DeploymentsPage() {
  const { isTeamLead } = useAuth();
  const [deployments, setDeployments] = useState<MLModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [envFilter, setEnvFilter] = useState<"all" | "staging" | "production">("all");
  const [rolling, setRolling] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    api.listDeployments({ limit: 50 })
      .then(r => setDeployments(r.deployments || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  useEffect(() => {
    const unsubPromote = useEventStore.getState().subscribe("model.promoted", () => load());
    const unsubRollback = useEventStore.getState().subscribe("deployment.rollback", () => load());
    
    return () => {
      unsubPromote();
      unsubRollback();
    };
  }, []);

  const handleRollback = async (model: MLModel) => {
    const targetId = prompt("Enter the Model ID to roll back to:");
    if (!targetId) return;
    setRolling(model.id);
    try {
      await api.rollbackDeployment(model.id, targetId);
      load();
    } catch (e) { alert(String(e)); }
    finally { setRolling(null); }
  };

  const filtered = deployments.filter(d =>
    envFilter === "all" || d.stage === envFilter
  );

  return (
    <div className="p-6 space-y-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Rocket className="w-6 h-6 text-blue-400" /> Deployments
          </h1>
          <p className="text-[var(--text-muted)] text-sm mt-1">
            {deployments.filter(d => d.stage === "production").length} in production ·{" "}
            {deployments.filter(d => d.stage === "staging").length} in staging
          </p>
        </div>
      </div>

      {/* Environment filter */}
      <div className="flex gap-2">
        {(["all", "production", "staging"] as const).map(env => (
          <button
            key={env}
            onClick={() => setEnvFilter(env)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition-colors border ${
              envFilter === env
                ? "border-blue-500 text-blue-400 bg-blue-500/10"
                : "border-[var(--border)] text-[var(--text-muted)] hover:bg-white/5"
            }`}
          >
            {env === "all" ? "All environments" : env}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex justify-center py-16"><Loader2 className="w-8 h-8 animate-spin text-blue-400" /></div>
      ) : (
        <div className="space-y-4">
          {filtered.map(d => (
            <div key={d.id} className="glass-card p-5">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-3">
                    <span className="font-semibold text-white">{d.model_name}</span>
                    <span className="text-xs text-[var(--text-muted)]">v{d.version} · deploy #{d.deployment_version}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full border font-medium capitalize ${STAGE_COLOR[d.stage] ?? ""}`}>
                      {d.stage}
                    </span>
                    <span className={`flex items-center gap-1 text-xs ${d.status === "deployed" ? "text-green-400" : "text-red-400"}`}>
                      {d.status === "deployed"
                        ? <CheckCircle2 className="w-3 h-3" />
                        : <XCircle className="w-3 h-3" />
                      }
                      {d.status}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
                    <div>
                      <div className="text-xs text-[var(--text-muted)]">{d.primary_metric_name ?? "Score"}</div>
                      <div className="font-semibold text-green-400">
                        {d.primary_metric_value != null ? d.primary_metric_value.toFixed(4) : "—"}
                      </div>
                    </div>
                    <div>
                      <div className="text-xs text-[var(--text-muted)]">Promoted</div>
                      <div className="text-white">{d.promoted_at ? new Date(d.promoted_at).toLocaleDateString() : "—"}</div>
                    </div>
                    <div className="col-span-2">
                      <div className="text-xs text-[var(--text-muted)]">Docker Image</div>
                      <div className="text-white font-mono text-xs truncate">{d.docker_image ?? "Local build"}</div>
                    </div>
                  </div>

                  {d.deploy_url && (
                    <a href={d.deploy_url} target="_blank" rel="noopener noreferrer"
                      className="flex items-center gap-1 text-xs text-blue-400 mt-2 hover:underline">
                      <ExternalLink className="w-3 h-3" />
                      {d.deploy_url}
                    </a>
                  )}
                </div>

                {isTeamLead && (
                  <button
                    onClick={() => handleRollback(d)}
                    disabled={rolling === d.id}
                    className="flex items-center gap-2 px-3 py-2 rounded-lg border text-sm transition-colors hover:bg-white/5 shrink-0"
                    style={{ borderColor: "var(--border)", color: "var(--text-secondary)" }}
                  >
                    {rolling === d.id
                      ? <Loader2 className="w-4 h-4 animate-spin" />
                      : <RotateCcw className="w-4 h-4" />
                    }
                    Rollback
                  </button>
                )}
              </div>
            </div>
          ))}

          {filtered.length === 0 && (
            <div className="glass-card p-12 text-center">
              <Rocket className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-3" />
              <p className="text-[var(--text-secondary)]">No deployments yet. Complete a pipeline to deploy a model.</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
