"use client";

import { useEffect, useState } from "react";
import { Activity, Plus, Trash2, Bell, AlertTriangle, TrendingDown, Loader2 } from "lucide-react";
import { api, AlertRule } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";

export default function MonitoringPage() {
  const [projectId, setProjectId] = useState("");
  const [drift, setDrift] = useState<{
    drift_detected: boolean; drift_score: number; drift_threshold: number;
    feature_drifts: Record<string, number>; retrain_recommended: boolean;
    retrain_reason?: string; generated_at: string;
  } | null>(null);
  const [alertRules, setAlertRules] = useState<AlertRule[]>([]);
  const [loadingDrift, setLoadingDrift] = useState(false);
  const [showAddRule, setShowAddRule] = useState(false);
  const [newRule, setNewRule] = useState({ name: "", metric_name: "drift_score", threshold: "0.2", direction: "above" });

  const loadDrift = async () => {
    if (!projectId) return;
    setLoadingDrift(true);
    try {
      const r = await api.getDriftReport(projectId);
      setDrift(r);
      const rules = await api.listAlertRules(projectId);
      setAlertRules(rules);
    } catch (e) { console.error(e); }
    finally { setLoadingDrift(false); }
  };

  useEffect(() => {
    if (!projectId) return;
    const unsubDrift = useEventStore.getState().subscribe("drift.detected", (e) => {
      if (e.project_id === projectId) {
        loadDrift();
      }
    });
    return () => unsubDrift();
  }, [projectId]);

  const addRule = async () => {
    await api.createAlertRule({
      project_id: projectId,
      name: newRule.name,
      metric_name: newRule.metric_name,
      threshold: parseFloat(newRule.threshold),
      direction: newRule.direction,
      channels: { in_app: true },
    });
    setShowAddRule(false);
    loadDrift();
  };

  const deleteRule = async (id: string) => {
    await api.deleteAlertRule(id);
    loadDrift();
  };

  return (
    <div className="p-6 space-y-6 max-w-6xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Activity className="w-6 h-6 text-blue-400" /> Monitoring
        </h1>
        <p className="text-[var(--text-muted)] text-sm mt-1">Drift detection, performance tracking, and alert rules</p>
      </div>

      {/* Project selector */}
      <div className="flex gap-2">
        <input
          placeholder="Enter Project ID to inspect..."
          value={projectId}
          onChange={e => setProjectId(e.target.value)}
          className="flex-1 max-w-sm px-4 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
          style={{ borderColor: "var(--border)" }}
        />
        <button
          onClick={loadDrift}
          disabled={!projectId || loadingDrift}
          className="px-4 py-2 rounded-lg text-sm font-semibold flex items-center gap-2 disabled:opacity-50"
          style={{ background: "var(--gradient-accent)" }}
        >
          {loadingDrift ? <Loader2 className="w-4 h-4 animate-spin" /> : <Activity className="w-4 h-4" />}
          Load Report
        </button>
      </div>

      {drift && (
        <>
          {/* Drift summary cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {[
              { label: "Drift Detected", value: drift.drift_detected ? "YES" : "NO", color: drift.drift_detected ? "text-red-400" : "text-green-400" },
              { label: "Drift Score", value: drift.drift_score.toFixed(4), color: drift.drift_score > drift.drift_threshold ? "text-red-400" : "text-green-400" },
              { label: "Threshold", value: drift.drift_threshold.toFixed(2), color: "text-white" },
              { label: "Retrain", value: drift.retrain_recommended ? "Recommended" : "Not needed", color: drift.retrain_recommended ? "text-amber-400" : "text-green-400" },
            ].map(c => (
              <div key={c.label} className="glass-card p-4">
                <div className="text-xs text-[var(--text-muted)] mb-1">{c.label}</div>
                <div className={`text-xl font-bold ${c.color}`}>{c.value}</div>
              </div>
            ))}
          </div>

          {/* Feature drifts */}
          {Object.keys(drift.feature_drifts).length > 0 && (
            <div className="glass-card p-5">
              <h2 className="text-sm font-semibold text-white mb-4">Feature Drift Scores</h2>
              <div className="space-y-3">
                {Object.entries(drift.feature_drifts)
                  .sort(([, a], [, b]) => (b as number) - (a as number))
                  .slice(0, 10)
                  .map(([feat, score]) => (
                    <div key={feat} className="flex items-center gap-3">
                      <div className="w-32 text-xs text-[var(--text-muted)] truncate">{feat}</div>
                      <div className="flex-1 h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.06)" }}>
                        <div
                          className="h-full rounded-full transition-all"
                          style={{
                            width: `${Math.min((score as number) * 100, 100)}%`,
                            background: (score as number) > drift.drift_threshold ? "#f87171" : "#4ade80",
                          }}
                        />
                      </div>
                      <div className="text-xs font-mono text-white w-14 text-right">{(score as number).toFixed(4)}</div>
                    </div>
                  ))}
              </div>
            </div>
          )}

          {/* Alert rules */}
          <div className="glass-card p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <Bell className="w-4 h-4 text-blue-400" /> Alert Rules
              </h2>
              <button
                onClick={() => setShowAddRule(v => !v)}
                className="flex items-center gap-1 text-xs text-blue-400 hover:text-blue-300 transition-colors"
              >
                <Plus className="w-3.5 h-3.5" /> Add Rule
              </button>
            </div>

            {showAddRule && (
              <div className="mb-4 p-4 rounded-lg border space-y-3" style={{ borderColor: "var(--border)", background: "rgba(255,255,255,0.02)" }}>
                <div className="grid grid-cols-2 gap-3">
                  <input placeholder="Rule name" value={newRule.name} onChange={e => setNewRule(r => ({ ...r, name: e.target.value }))}
                    className="px-3 py-2 rounded-lg border text-sm bg-transparent text-white outline-none" style={{ borderColor: "var(--border)" }} />
                  <select value={newRule.metric_name} onChange={e => setNewRule(r => ({ ...r, metric_name: e.target.value }))}
                    className="px-3 py-2 rounded-lg border text-sm bg-transparent text-[var(--text-secondary)] outline-none" style={{ borderColor: "var(--border)" }}>
                    <option value="drift_score">Drift Score</option>
                    <option value="accuracy">Accuracy</option>
                    <option value="performance_drop">Performance Drop</option>
                  </select>
                  <input placeholder="Threshold (e.g. 0.2)" value={newRule.threshold} onChange={e => setNewRule(r => ({ ...r, threshold: e.target.value }))}
                    className="px-3 py-2 rounded-lg border text-sm bg-transparent text-white outline-none" style={{ borderColor: "var(--border)" }} />
                  <select value={newRule.direction} onChange={e => setNewRule(r => ({ ...r, direction: e.target.value }))}
                    className="px-3 py-2 rounded-lg border text-sm bg-transparent text-[var(--text-secondary)] outline-none" style={{ borderColor: "var(--border)" }}>
                    <option value="above">Above threshold</option>
                    <option value="below">Below threshold</option>
                  </select>
                </div>
                <button onClick={addRule} className="px-4 py-2 rounded-lg text-sm font-semibold" style={{ background: "var(--gradient-accent)" }}>
                  Create Rule
                </button>
              </div>
            )}

            <div className="space-y-2">
              {alertRules.length === 0 && <p className="text-sm text-[var(--text-muted)]">No alert rules configured for this project.</p>}
              {alertRules.map(r => (
                <div key={r.id} className="flex items-center justify-between p-3 rounded-lg border" style={{ borderColor: "var(--border)" }}>
                  <div>
                    <div className="text-sm text-white">{r.name}</div>
                    <div className="text-xs text-[var(--text-muted)]">
                      Alert when <span className="text-blue-400">{r.metric_name}</span> is{" "}
                      <span className="text-white">{r.direction}</span>{" "}
                      <span className="text-amber-400">{r.threshold}</span>
                    </div>
                  </div>
                  <button onClick={() => deleteRule(r.id)} className="p-1.5 rounded hover:bg-red-500/10 text-[var(--text-muted)] hover:text-red-400 transition-colors">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
