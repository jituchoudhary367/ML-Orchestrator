"use client";

import { useEffect, useState } from "react";
import { Activity, Plus, Trash2, Bell, AlertTriangle, Loader2 } from "lucide-react";
import { api, AlertRule } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";
import React from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { cn } from "@/lib/utils";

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
      if (e.project_id === projectId) loadDrift();
    });
    return () => unsubDrift();
  }, [projectId]);

  const addRule = async () => {
    await api.createAlertRule({
      project_id: projectId, name: newRule.name,
      metric_name: newRule.metric_name, threshold: parseFloat(newRule.threshold),
      direction: newRule.direction, channels: { in_app: true },
    });
    setShowAddRule(false);
    loadDrift();
  };

  const deleteRule = async (id: string) => { await api.deleteAlertRule(id); loadDrift(); };

  return (
    <div className="flex flex-col h-full">
      <div className="px-8 py-5 shrink-0 border-b border-white/10">
        <h1 className="text-xl font-semibold text-white/90">Monitoring</h1>
        <p className="text-xs mt-0.5 text-white/50">Drift detection · Alert rules · Model health</p>
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6 space-y-6 max-w-7xl w-full">
        {/* Controls */}
        <Card>
          <CardContent className="p-4 flex flex-col sm:flex-row gap-3 items-center bg-white/[0.02]">
            <input
              placeholder="Enter Project ID..."
              value={projectId}
              onChange={e => setProjectId(e.target.value)}
              onKeyDown={e => e.key === "Enter" && loadDrift()}
              className="flex-1 w-full sm:max-w-sm px-3 py-2 rounded-md text-sm outline-none bg-[#0e0e0f] border border-white/10 text-white focus:border-orange-500/50 transition-colors"
            />
            <Button
              onClick={loadDrift}
              disabled={!projectId || loadingDrift}
              className="w-full sm:w-auto"
            >
              {loadingDrift ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Activity className="w-4 h-4 mr-2" />}
              Load Report
            </Button>
          </CardContent>
        </Card>

        {drift && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-6">
              {/* Drift summary */}
              <Card className={cn(
                "border-t-2",
                drift.drift_detected ? "border-t-red-500 bg-red-500/5" : "border-t-emerald-500 bg-emerald-500/5"
              )}>
                <CardContent className="p-5">
                  <div className="flex items-center gap-3 mb-6">
                    {drift.drift_detected
                      ? <AlertTriangle className="w-5 h-5 text-red-500" />
                      : <Activity className="w-5 h-5 text-emerald-500" />
                    }
                    <div>
                      <h2 className="text-sm font-semibold text-white/90">
                        {drift.drift_detected ? "Drift Detected" : "No Drift Detected"}
                      </h2>
                      <span className="font-mono text-[0.65rem] text-white/40">
                        Last Generated: {new Date(drift.generated_at).toLocaleTimeString()}
                      </span>
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-4 mb-4">
                    {[
                      { label: "Drift Score",  value: drift.drift_score.toFixed(4),   highlight: drift.drift_score > drift.drift_threshold },
                      { label: "Threshold",   value: drift.drift_threshold.toFixed(2), highlight: false },
                      { label: "Retrain",     value: drift.retrain_recommended ? "Recommended" : "Not needed", highlight: drift.retrain_recommended },
                    ].map(c => (
                      <div key={c.label}>
                        <div className="font-mono text-[0.65rem] uppercase tracking-widest text-white/40 mb-1">
                          {c.label}
                        </div>
                        <div
                          className={cn(
                            "font-mono text-lg font-semibold",
                            c.highlight ? "text-red-500" : "text-white/90"
                          )}
                        >
                          {c.value}
                        </div>
                      </div>
                    ))}
                  </div>

                  {drift.retrain_reason && (
                    <div className="px-4 py-3 mt-4 rounded-md text-xs bg-amber-500/10 border border-amber-500/20 text-amber-500">
                      {drift.retrain_reason}
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Feature drift bars */}
              {Object.keys(drift.feature_drifts).length > 0 && (
                <Card>
                  <CardHeader className="py-3 px-5 border-b border-white/10">
                    <CardTitle className="text-xs font-semibold text-white/70">Feature Drift Scores</CardTitle>
                  </CardHeader>
                  <CardContent className="p-5 space-y-4">
                    {Object.entries(drift.feature_drifts)
                      .sort(([, a], [, b]) => b - a)
                      .slice(0, 10)
                      .map(([feat, score]) => (
                        <div key={feat} className="flex items-center gap-4">
                          <div className="w-28 font-mono text-[0.65rem] text-white/50 truncate" title={feat}>
                            {feat}
                          </div>
                          <div className="flex-1 h-1.5 rounded-full overflow-hidden bg-white/10">
                            <div
                              className="h-full rounded-full transition-all duration-700"
                              style={{
                                width: `${Math.min(score * 100, 100)}%`,
                                backgroundColor: score > drift.drift_threshold ? "#ef4444" : "#10b981",
                              }}
                            />
                          </div>
                          <div className="font-mono text-[0.65rem] w-12 text-right text-white/70">
                            {score.toFixed(4)}
                          </div>
                        </div>
                      ))}
                  </CardContent>
                </Card>
              )}
            </div>

            <div className="space-y-6">
              {/* Alert rules */}
              <Card>
                <CardHeader className="py-3 px-5 border-b border-white/10 flex flex-row items-center justify-between">
                  <CardTitle className="text-xs font-semibold flex items-center gap-2 text-white/70">
                    <Bell className="w-4 h-4 text-orange-500" />
                    Alert Rules
                  </CardTitle>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setShowAddRule(v => !v)}
                    className="h-8 text-orange-500 hover:text-orange-400 hover:bg-orange-500/10"
                  >
                    <Plus className="w-3.5 h-3.5 mr-1" /> Add Rule
                  </Button>
                </CardHeader>
                <CardContent className="p-5">
                  {showAddRule && (
                    <div className="mb-6 p-4 rounded-md border border-white/10 bg-white/[0.02] space-y-4">
                      <div className="grid grid-cols-2 gap-3">
                        <input placeholder="Rule name" value={newRule.name}
                          onChange={e => setNewRule(r => ({ ...r, name: e.target.value }))}
                          className="px-3 py-2 rounded-md text-sm outline-none bg-[#0e0e0f] border border-white/10 text-white focus:border-orange-500/50" />
                        
                        <select value={newRule.metric_name}
                          onChange={e => setNewRule(r => ({ ...r, metric_name: e.target.value }))}
                          className="px-3 py-2 rounded-md text-sm outline-none bg-[#0e0e0f] border border-white/10 text-white focus:border-orange-500/50">
                          <option value="drift_score">Drift Score</option>
                          <option value="accuracy">Accuracy</option>
                          <option value="performance_drop">Performance Drop</option>
                        </select>
                        
                        <input placeholder="0.2" value={newRule.threshold}
                          onChange={e => setNewRule(r => ({ ...r, threshold: e.target.value }))}
                          className="px-3 py-2 rounded-md text-sm outline-none bg-[#0e0e0f] border border-white/10 text-white focus:border-orange-500/50" />
                        
                        <select value={newRule.direction}
                          onChange={e => setNewRule(r => ({ ...r, direction: e.target.value }))}
                          className="px-3 py-2 rounded-md text-sm outline-none bg-[#0e0e0f] border border-white/10 text-white focus:border-orange-500/50">
                          <option value="above">Above threshold</option>
                          <option value="below">Below threshold</option>
                        </select>
                      </div>
                      <Button onClick={addRule} className="w-full">
                        Create Rule
                      </Button>
                    </div>
                  )}

                  <div className="space-y-3">
                    {alertRules.length === 0 && !showAddRule && (
                      <p className="text-sm text-white/40 text-center py-4">No alert rules configured.</p>
                    )}
                    {alertRules.map(r => (
                      <div
                        key={r.id}
                        className="flex items-center justify-between px-4 py-3 rounded-md border border-white/10 bg-white/[0.02] hover:bg-white/[0.04] transition-colors"
                      >
                        <div>
                          <div className="text-sm font-medium text-white/90">{r.name}</div>
                          <div className="font-mono text-[0.65rem] mt-1 text-white/50">
                            {r.metric_name} is {r.direction} <span className="text-orange-400 font-semibold">{r.threshold}</span>
                          </div>
                        </div>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => deleteRule(r.id)}
                          className="h-8 w-8 text-white/40 hover:text-red-400 hover:bg-red-500/10"
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          </div>
        )}

        {!drift && !loadingDrift && (
          <EmptyState
            icon={Activity}
            title="Drift & Monitoring"
            description="Enter a Project ID above to load the drift report and configure alerts."
          />
        )}
      </div>
    </div>
  );
}
