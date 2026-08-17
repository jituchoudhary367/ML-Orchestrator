"use client";

import { useEffect, useState } from "react";
import { Brain, ArrowUpCircle, Archive, Loader2, Star } from "lucide-react";
import { api, MLModel } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { useEventStore } from "@/lib/stores/useEventStore";

const STAGE_COLOR: Record<string, string> = {
  development: "text-gray-400 border-gray-500/30 bg-gray-500/10",
  staging: "text-amber-400 border-amber-500/30 bg-amber-500/10",
  production: "text-green-400 border-green-500/30 bg-green-500/10",
  archived: "text-[var(--text-muted)] border-[var(--border)] bg-transparent",
};

export default function ModelsPage() {
  const { isTeamLead } = useAuth();
  const [models, setModels] = useState<MLModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [stageFilter, setStageFilter] = useState("all");
  const [promoting, setPromoting] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    api.listModels({ limit: 50 })
      .then(r => setModels(r.models || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  useEffect(() => {
    const unsubRegistered = useEventStore.getState().subscribe("model.registered", () => load());
    const unsubPromoted = useEventStore.getState().subscribe("model.promoted", () => load());
    const unsubStageChanged = useEventStore.getState().subscribe("model.stage_changed", () => load());
    
    return () => {
      unsubRegistered();
      unsubPromoted();
      unsubStageChanged();
    };
  }, []);

  const promote = async (model: MLModel) => {
    const next = model.stage === "development" ? "staging" : "production";
    if (!confirm(`Promote ${model.model_name} to ${next}?`)) return;
    setPromoting(model.id);
    try {
      await api.promoteDeployment(model.id, next);
      load();
    } catch (e) { alert(String(e)); }
    finally { setPromoting(null); }
  };

  const filtered = models.filter(m =>
    stageFilter === "all" || m.stage === stageFilter
  );

  return (
    <div className="p-6 space-y-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Brain className="w-6 h-6 text-blue-400" /> Model Registry
          </h1>
          <p className="text-[var(--text-muted)] text-sm mt-1">{models.length} model versions across all projects</p>
        </div>
      </div>

      {/* Stage filter tabs */}
      <div className="flex gap-2 flex-wrap">
        {["all", "development", "staging", "production", "archived"].map(s => (
          <button
            key={s}
            onClick={() => setStageFilter(s)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition-colors border ${
              stageFilter === s
                ? "border-blue-500 text-blue-400 bg-blue-500/10"
                : "border-[var(--border)] text-[var(--text-muted)] hover:bg-white/5"
            }`}
          >
            {s} {s !== "all" && `(${models.filter(m => m.stage === s).length})`}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex justify-center py-16"><Loader2 className="w-8 h-8 animate-spin text-blue-400" /></div>
      ) : (
        <div className="space-y-3">
          {filtered.map(m => (
            <div key={m.id} className="glass-card p-5">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-2">
                    <span className="font-semibold text-white">{m.model_name}</span>
                    <span className="text-xs text-[var(--text-muted)]">v{m.version}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full border font-medium capitalize ${STAGE_COLOR[m.stage]}`}>
                      {m.stage === "production" && <Star className="inline w-3 h-3 mr-0.5" />}
                      {m.stage}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div>
                      <div className="text-xs text-[var(--text-muted)]">{m.primary_metric_name ?? "Metric"}</div>
                      <div className="text-sm font-semibold text-green-400">
                        {m.primary_metric_value != null ? m.primary_metric_value.toFixed(4) : "—"}
                      </div>
                    </div>
                    <div>
                      <div className="text-xs text-[var(--text-muted)]">Deployment v</div>
                      <div className="text-sm text-white">#{m.deployment_version}</div>
                    </div>
                    <div>
                      <div className="text-xs text-[var(--text-muted)]">Status</div>
                      <div className="text-sm text-white capitalize">{m.status}</div>
                    </div>
                    <div>
                      <div className="text-xs text-[var(--text-muted)]">Created</div>
                      <div className="text-sm text-white">{new Date(m.created_at).toLocaleDateString()}</div>
                    </div>
                  </div>
                  {m.deploy_url && (
                    <a href={m.deploy_url} target="_blank" rel="noopener noreferrer"
                      className="text-xs text-blue-400 mt-2 inline-block hover:underline">
                      {m.deploy_url}
                    </a>
                  )}
                </div>

                {isTeamLead && m.stage !== "production" && m.stage !== "archived" && (
                  <button
                    onClick={() => promote(m)}
                    disabled={promoting === m.id}
                    className="flex items-center gap-2 px-3 py-2 rounded-lg border text-sm transition-colors hover:bg-white/5 shrink-0"
                    style={{ borderColor: "var(--border)", color: "var(--text-secondary)" }}
                  >
                    {promoting === m.id
                      ? <Loader2 className="w-4 h-4 animate-spin" />
                      : <ArrowUpCircle className="w-4 h-4" />
                    }
                    Promote
                  </button>
                )}
              </div>
            </div>
          ))}

          {filtered.length === 0 && (
            <div className="glass-card p-12 text-center">
              <Brain className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-3" />
              <p className="text-[var(--text-secondary)]">No models in this stage. Run a pipeline to train models.</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
