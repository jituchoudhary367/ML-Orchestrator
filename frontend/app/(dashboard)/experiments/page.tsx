"use client";

import { useEffect, useState } from "react";
import { FlaskConical, Search, Loader2, Star, TrendingUp, BarChart3, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";

interface Experiment {
  id: string;
  project_id: string;
  name: string;
  status: string;
  primary_metric_name?: string;
  primary_metric_value?: number;
  model_name?: string;
  created_at: string;
}

export default function ExperimentsPage() {
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [objective, setObjective] = useState("");
  const [similarRuns, setSimilarRuns] = useState<{
    project_id: string; objective: string; best_model_name?: string;
    best_model_score?: number; similarity_score: number;
  }[]>([]);
  const [searching, setSearching] = useState(false);

  const load = () => {
    setLoading(true);
    // Fetch experiments by fetching models from all projects
    api.listModels({ limit: 50 })
      .then(r => {
        const exps: Experiment[] = (r.models || []).map((m: { id: string; project_id: string; model_name: string; status: string; primary_metric_name?: string; primary_metric_value?: number; created_at: string }) => ({
          id: m.id,
          project_id: m.project_id,
          name: m.model_name,
          status: m.status,
          primary_metric_name: m.primary_metric_name,
          primary_metric_value: m.primary_metric_value,
          model_name: m.model_name,
          created_at: m.created_at,
        }));
        setExperiments(exps);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  useEffect(() => {
    const unsubExp = useEventStore.getState().subscribe("experiment.completed", () => load());
    const unsubModel = useEventStore.getState().subscribe("model.registered", () => load());
    
    return () => {
      unsubExp();
      unsubModel();
    };
  }, []);

  const findSimilar = async () => {
    if (!objective.trim()) return;
    setSearching(true);
    try {
      const r = await api.findSimilarRuns(objective);
      setSimilarRuns(r.similar_runs || []);
    } catch (e) {
      console.error(e);
    } finally {
      setSearching(false);
    }
  };

  const filtered = experiments.filter(e =>
    e.name.toLowerCase().includes(search.toLowerCase()) ||
    e.project_id.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="p-6 space-y-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <FlaskConical className="w-6 h-6 text-blue-400" /> Experiments
          </h1>
          <p className="text-[var(--text-muted)] text-sm mt-1">{experiments.length} model experiments across all projects</p>
        </div>
      </div>

      {/* RAG similar runs */}
      <div className="glass-card p-5">
        <div className="flex items-center gap-2 mb-3">
          <Zap className="w-4 h-4 text-blue-400" />
          <h2 className="text-sm font-semibold text-white">Find Similar Past Runs</h2>
          <span className="text-xs text-[var(--text-muted)] ml-1">RAG-powered</span>
        </div>
        <div className="flex gap-2">
          <input
            placeholder="Describe your ML objective (e.g. 'predict customer churn')"
            value={objective}
            onChange={e => setObjective(e.target.value)}
            onKeyDown={e => e.key === "Enter" && findSimilar()}
            className="flex-1 px-4 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
            style={{ borderColor: "var(--border)" }}
          />
          <button
            onClick={findSimilar}
            disabled={searching || !objective.trim()}
            className="px-4 py-2 rounded-lg text-sm font-semibold flex items-center gap-2 disabled:opacity-50"
            style={{ background: "var(--gradient-accent)" }}
          >
            {searching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
            Search
          </button>
        </div>

        {similarRuns.length > 0 && (
          <div className="mt-4 space-y-2">
            <p className="text-xs text-[var(--text-muted)]">Top {similarRuns.length} similar past runs:</p>
            {similarRuns.map((r, i) => (
              <div key={i} className="flex items-center gap-3 p-3 rounded-lg border" style={{ borderColor: "var(--border)", background: "rgba(255,255,255,0.02)" }}>
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-white truncate">{r.objective}</p>
                  <p className="text-xs text-[var(--text-muted)]">
                    Best model: <span className="text-blue-400">{r.best_model_name ?? "—"}</span>
                    {r.best_model_score != null && ` · Score: ${r.best_model_score.toFixed(4)}`}
                  </p>
                </div>
                <div className="text-xs font-mono text-green-400">
                  {(r.similarity_score * 100).toFixed(0)}% match
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Experiments table */}
      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--text-muted)]" />
        <input
          placeholder="Search experiments..."
          value={search}
          onChange={e => setSearch(e.target.value)}
          className="w-full max-w-sm pl-9 pr-4 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
          style={{ borderColor: "var(--border)" }}
        />
      </div>

      {loading ? (
        <div className="flex justify-center py-16"><Loader2 className="w-8 h-8 animate-spin text-blue-400" /></div>
      ) : (
        <div className="glass-card overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                {["Model", "Project", "Metric", "Score", "Status", "Date"].map(h => (
                  <th key={h} className="text-left px-4 py-3 text-xs text-[var(--text-muted)] uppercase font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y" style={{ borderColor: "var(--border)" }}>
              {filtered.map(e => (
                <tr key={e.id} className="hover:bg-white/3 transition-colors">
                  <td className="px-4 py-3 text-white font-medium">{e.name}</td>
                  <td className="px-4 py-3 text-[var(--text-muted)] font-mono text-xs">{e.project_id.slice(0, 8)}…</td>
                  <td className="px-4 py-3 text-[var(--text-muted)]">{e.primary_metric_name ?? "—"}</td>
                  <td className="px-4 py-3">
                    {e.primary_metric_value != null ? (
                      <span className="text-green-400 font-semibold">{e.primary_metric_value.toFixed(4)}</span>
                    ) : "—"}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`text-xs px-2 py-0.5 rounded-full border font-medium ${
                      e.status === "trained" || e.status === "deployed"
                        ? "text-green-400 border-green-500/30 bg-green-500/10"
                        : "text-[var(--text-muted)] border-[var(--border)]"
                    }`}>
                      {e.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[var(--text-muted)] text-xs">{new Date(e.created_at).toLocaleDateString()}</td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr><td colSpan={6} className="text-center py-12 text-[var(--text-muted)]">No experiments yet. Run a pipeline to generate experiments.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
