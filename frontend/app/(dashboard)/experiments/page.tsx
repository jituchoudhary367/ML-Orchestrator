"use client";

import { useEffect, useState } from "react";
import { FlaskConical, Search, Loader2, Star, TrendingUp } from "lucide-react";
import { api } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";

interface Experiment {
  id: string; project_id: string; name: string; status: string;
  primary_metric_name?: string; primary_metric_value?: number;
  model_name?: string; created_at: string;
}

const EXP_STATUS_STYLE: Record<string, { color: string; border: string; bg: string }> = {
  running:   { color: "var(--accent)",        border: "rgba(249,115,22,0.30)",   bg: "rgba(249,115,22,0.08)" },
  completed: { color: "var(--status-done)",   border: "rgba(34,197,94,0.30)",    bg: "rgba(34,197,94,0.08)" },
  failed:    { color: "var(--status-failed)", border: "rgba(239,68,68,0.30)",    bg: "rgba(239,68,68,0.08)" },
  pending:   { color: "var(--text-muted)",    border: "var(--border)",           bg: "transparent" },
};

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
    api.listExperiments({ limit: 50 })
      .then(r => setExperiments(r.experiments || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);
  useEffect(() => {
    const unsub = useEventStore.getState().subscribe("experiment.created", () => load());
    return unsub;
  }, []);

  const semanticSearch = async () => {
    if (!objective.trim()) return;
    setSearching(true);
    try {
      const r = await api.semanticSearchProjects(objective, 5);
      setSimilarRuns(r.results || []);
    } catch { /* ignore */ }
    finally { setSearching(false); }
  };

  const filtered = experiments.filter(e =>
    !search || e.name.toLowerCase().includes(search.toLowerCase()) || e.model_name?.toLowerCase().includes(search.toLowerCase())
  );
  const best = [...filtered].sort((a, b) => (b.primary_metric_value ?? 0) - (a.primary_metric_value ?? 0))[0];

  return (
    <div className="flex flex-col h-full">
      <div className="px-8 py-5 shrink-0" style={{ borderBottom: "1px solid var(--border)" }}>
        <h1 className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>Experiments</h1>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
          {experiments.length} runs · MLflow-tracked
        </p>
      </div>

      <div className="px-8 py-3 flex items-center gap-3" style={{ borderBottom: "1px solid var(--border)" }}>
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5" style={{ color: "var(--text-faint)" }} />
          <input
            placeholder="Filter experiments..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="pl-8 pr-3 py-1.5 text-xs rounded outline-none w-52"
            style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
          />
        </div>
        <div className="flex gap-2 flex-1">
          <input
            placeholder="Semantic search — describe objective..."
            value={objective}
            onChange={e => setObjective(e.target.value)}
            onKeyDown={e => e.key === "Enter" && semanticSearch()}
            className="flex-1 px-3 py-1.5 text-xs rounded outline-none"
            style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
          />
          <button
            onClick={semanticSearch}
            disabled={searching || !objective.trim()}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium disabled:opacity-50 transition-all hover:opacity-90"
            style={{ background: "var(--accent-dim)", color: "var(--accent)", border: "1px solid var(--border-strong)" }}
          >
            {searching ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <TrendingUp className="w-3.5 h-3.5" />}
            Find Similar
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6 space-y-6">
        {/* Similar runs */}
        {similarRuns.length > 0 && (
          <section>
            <h2 className="text-[0.6rem] font-mono uppercase tracking-widest mb-3" style={{ color: "var(--text-faint)", letterSpacing: "0.12em" }}>
              Similar Experiments
            </h2>
            <div className="rounded border overflow-hidden" style={{ borderColor: "rgba(249,115,22,0.20)", background: "var(--bg-surface)" }}>
              {similarRuns.map((r, i) => (
                <div
                  key={r.project_id}
                  className="flex items-center gap-4 px-4 py-2.5"
                  style={{ borderBottom: i < similarRuns.length - 1 ? "1px solid var(--border-subtle)" : "none" }}
                >
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-medium truncate" style={{ color: "var(--text-primary)" }}>{r.objective}</div>
                    <div className="font-mono text-[0.6rem] mt-0.5" style={{ color: "var(--text-faint)" }}>{r.project_id.slice(0, 12)}…</div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-xs" style={{ color: "var(--status-done)" }}>
                      {r.best_model_score != null ? r.best_model_score.toFixed(4) : "—"}
                    </div>
                    <div className="font-mono text-[0.6rem]" style={{ color: "var(--text-faint)" }}>
                      sim: {(r.similarity_score * 100).toFixed(0)}%
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Experiments table */}
        {loading ? (
          <div className="space-y-2">{[...Array(5)].map((_, i) => <div key={i} className="skeleton h-12 rounded" />)}</div>
        ) : filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 text-center">
            <FlaskConical className="w-8 h-8 mb-3" style={{ color: "var(--text-faint)" }} />
            <p className="text-base font-light" style={{ color: "var(--text-secondary)" }}>No experiments yet.</p>
            <p className="text-sm mt-1" style={{ color: "var(--text-muted)" }}>Run a pipeline to create experiments automatically.</p>
          </div>
        ) : (
          <div className="rounded border overflow-hidden" style={{ borderColor: "var(--border)", background: "var(--bg-surface)" }}>
            <div
              className="grid grid-cols-[1fr_auto_auto_auto_auto] gap-4 px-4 py-2 text-[0.6rem] font-mono uppercase tracking-widest"
              style={{ color: "var(--text-faint)", borderBottom: "1px solid var(--border)", background: "var(--bg-base)", letterSpacing: "0.10em" }}
            >
              <span>Name</span>
              <span>Status</span>
              <span>Model</span>
              <span>Metric</span>
              <span>Date</span>
            </div>
            {filtered.map((exp, i) => {
              const ss = EXP_STATUS_STYLE[exp.status] ?? EXP_STATUS_STYLE.pending;
              const isBest = best?.id === exp.id;
              return (
                <div
                  key={exp.id}
                  className="grid grid-cols-[1fr_auto_auto_auto_auto] gap-4 items-center px-4 py-3 hover:bg-white/3 transition-colors"
                  style={{ borderBottom: i < filtered.length - 1 ? "1px solid var(--border-subtle)" : "none" }}
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium truncate flex items-center gap-1.5" style={{ color: "var(--text-primary)" }}>
                      {exp.name}
                      {isBest && <Star className="w-3 h-3 shrink-0" style={{ color: "var(--status-done)" }} />}
                    </div>
                    <div className="font-mono text-[0.6rem] mt-0.5" style={{ color: "var(--text-faint)" }}>{exp.project_id.slice(0, 12)}…</div>
                  </div>
                  <span
                    className="font-mono text-[0.6rem] uppercase px-1.5 py-0.5 rounded border"
                    style={{ color: ss.color, borderColor: ss.border, background: ss.bg }}
                  >
                    {exp.status}
                  </span>
                  <span className="font-mono text-xs" style={{ color: "var(--text-secondary)" }}>
                    {exp.model_name ?? "—"}
                  </span>
                  <span className="font-mono text-xs" style={{ color: isBest ? "var(--status-done)" : "var(--text-secondary)" }}>
                    {exp.primary_metric_value != null ? exp.primary_metric_value.toFixed(4) : "—"}
                  </span>
                  <span className="font-mono text-[0.65rem]" style={{ color: "var(--text-faint)" }}>
                    {new Date(exp.created_at).toLocaleDateString()}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
