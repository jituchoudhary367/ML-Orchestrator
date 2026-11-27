"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { BellRing, Plus, Play, Check, CheckCircle2, Trash2, AlertTriangle } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { obsApi, ObsAlertRule, ObsIncident } from "@/lib/observability-api";
import { useEventStore } from "@/lib/stores/useEventStore";
import { ObsShell, StatusPill } from "@/components/observability/ObsShell";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

export default function AlertsIncidentsPage() {
  const { isTeamLead } = useAuth();
  const subscribe = useEventStore((s) => s.subscribe);

  const [rules, setRules] = useState<ObsAlertRule[]>([]);
  const [incidents, setIncidents] = useState<ObsIncident[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);
  const [showNewRule, setShowNewRule] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [newRule, setNewRule] = useState({
    name: "",
    rule_type: "agent_failure_spike",
    severity: "high",
    metric_name: "agent_failure_rate",
    operator: ">",
    threshold: "0.25",
    window_minutes: "60",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rRes, iRes] = await Promise.all([
        obsApi.listAlertRules(),
        obsApi.listIncidents({ status: statusFilter !== "all" ? statusFilter : undefined }),
      ]);
      setRules(rRes);
      setIncidents(iRes.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const unsub = subscribe("alert.*", () => loadData());
    return () => unsub();
  }, [subscribe, loadData]);

  const handleEvaluate = async () => {
    setEvaluating(true);
    try {
      await obsApi.evaluateAlerts();
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setEvaluating(false);
    }
  };

  const handleCreateRule = async () => {
    if (!newRule.name.trim()) return;
    try {
      await obsApi.createAlertRule({
        name: newRule.name,
        rule_type: newRule.rule_type,
        severity: newRule.severity,
        metric_name: newRule.metric_name,
        operator: newRule.operator,
        threshold: parseFloat(newRule.threshold),
        window_minutes: parseInt(newRule.window_minutes, 10) || 60,
      });
      setShowNewRule(false);
      setNewRule({ ...newRule, name: "" });
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const handleAck = async (id: string) => {
    await obsApi.acknowledgeIncident(id);
    await loadData();
  };

  const handleResolve = async (id: string) => {
    await obsApi.resolveIncident(id, "Resolved via Observability Console");
    await loadData();
  };

  return (
    <ObsShell
      title="Operational Alerts & Incidents"
      subtitle="Deduplicated incident tracking, severity triage, and configurable rule evaluation across harness & quality metrics"
      onRefresh={loadData}
      refreshing={loading}
      actions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleEvaluate} disabled={evaluating}>
            <Play className="w-3.5 h-3.5 mr-1.5" />
            {evaluating ? "Evaluating..." : "Evaluate Rules Now"}
          </Button>
          {isTeamLead && (
            <Button size="sm" onClick={() => setShowNewRule((v) => !v)}>
              <Plus className="w-3.5 h-3.5 mr-1.5" /> New Alert Rule
            </Button>
          )}
        </div>
      }
    >
      {error && (
        <div className="p-3 rounded border border-red-500/30 bg-red-500/10 text-xs font-mono text-red-400 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" /> {error}
        </div>
      )}

      {showNewRule && isTeamLead && (
        <div className="p-4 rounded-md border border-orange-500/30 bg-[#141416] space-y-3 text-xs font-mono">
          <div className="text-orange-400 uppercase tracking-widest text-[0.65rem]">Create Operational Alert Rule</div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
            <input
              placeholder="Rule Name"
              value={newRule.name}
              onChange={(e) => setNewRule({ ...newRule, name: e.target.value })}
              className="h-8 px-2.5 rounded border border-white/10 bg-[#0e0e0f] text-white outline-none"
            />
            <select
              value={newRule.metric_name}
              onChange={(e) => setNewRule({ ...newRule, metric_name: e.target.value })}
              className="h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-white"
            >
              <option value="agent_failure_rate">agent_failure_rate</option>
              <option value="workflow_failure_rate">workflow_failure_rate</option>
              <option value="retry_rate">retry_rate</option>
              <option value="avg_latency_seconds">avg_latency_seconds</option>
              <option value="contradicted_claims_count">contradicted_claims_count</option>
              <option value="failed_quality_gates_count">failed_quality_gates_count</option>
              <option value="failed_recovery_count">failed_recovery_count</option>
              <option value="infrastructure_down_count">infrastructure_down_count</option>
              <option value="total_cost_usd">total_cost_usd</option>
            </select>
            <div className="flex gap-2">
              <select
                value={newRule.severity}
                onChange={(e) => setNewRule({ ...newRule, severity: e.target.value })}
                className="h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-white"
              >
                <option value="critical">critical</option>
                <option value="high">high</option>
                <option value="medium">medium</option>
                <option value="low">low</option>
              </select>
              <select
                value={newRule.operator}
                onChange={(e) => setNewRule({ ...newRule, operator: e.target.value })}
                className="h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-white"
              >
                <option value=">">&gt;</option>
                <option value=">=">&gt;=</option>
                <option value="<">&lt;</option>
              </select>
              <input
                type="number"
                step="0.01"
                value={newRule.threshold}
                onChange={(e) => setNewRule({ ...newRule, threshold: e.target.value })}
                className="w-24 h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-white"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setShowNewRule(false)}>Cancel</Button>
            <Button size="sm" onClick={handleCreateRule}>Save Rule</Button>
          </div>
        </div>
      )}

      {loading && rules.length === 0 ? (
        <Skeleton className="h-72 w-full" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          {/* Incidents Column (2 cols) */}
          <div className="lg:col-span-2 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">
                Incidents ({incidents.length})
              </h2>
              <div className="flex items-center gap-1.5 font-mono text-[0.65rem]">
                {["all", "open", "acknowledged", "resolved"].map((st) => (
                  <button
                    key={st}
                    onClick={() => setStatusFilter(st)}
                    className={`px-2 py-0.5 rounded border uppercase ${
                      statusFilter === st ? "border-orange-500/40 bg-orange-500/15 text-orange-400" : "border-white/10 bg-[#141416] text-white/50"
                    }`}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            {incidents.length === 0 ? (
              <EmptyState
                icon={BellRing}
                title="No Incidents Found"
                description="Click 'Evaluate Rules Now' to scan current operational metrics, or adjust the status filter."
              />
            ) : (
              <div className="space-y-2.5">
                {incidents.map((inc) => (
                  <div key={inc.id} className="p-4 rounded-md border border-white/10 bg-[#141416] space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <StatusPill status={inc.severity} />
                          <span className="font-semibold text-sm text-white">{inc.title}</span>
                          <span className="font-mono text-[0.65rem] text-white/40">×{inc.occurrence_count}</span>
                        </div>
                        <p className="text-xs font-mono text-white/65 mt-1">{inc.summary}</p>
                      </div>
                      <StatusPill status={inc.status} />
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/[0.06] font-mono text-[0.65rem] text-white/45">
                      <div className="flex flex-wrap gap-3">
                        <span>Last seen: {inc.last_seen_at ? new Date(inc.last_seen_at).toLocaleString() : "—"}</span>
                        {inc.workflow_id && (
                          <Link href={`/observability/traces/${encodeURIComponent(inc.workflow_id)}`} className="text-orange-400 hover:underline">
                            Trace: {inc.workflow_id}
                          </Link>
                        )}
                        {inc.agent_id && <span>Agent: {inc.agent_id}</span>}
                      </div>

                      {isTeamLead && inc.status !== "resolved" && (
                        <div className="flex items-center gap-2">
                          {inc.status === "open" && (
                            <Button variant="outline" size="sm" className="h-6 px-2 text-[0.65rem]" onClick={() => handleAck(inc.id)}>
                              <Check className="w-3 h-3 mr-1" /> Acknowledge
                            </Button>
                          )}
                          <Button variant="outline" size="sm" className="h-6 px-2 text-[0.65rem] text-emerald-400 border-emerald-500/30" onClick={() => handleResolve(inc.id)}>
                            <CheckCircle2 className="w-3 h-3 mr-1" /> Resolve
                          </Button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Rules Column */}
          <div className="space-y-3">
            <h2 className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">
              Configured Rules ({rules.length})
            </h2>
            <div className="space-y-2">
              {rules.map((r) => (
                <div key={r.id} className="p-3 rounded-md border border-white/10 bg-[#141416] space-y-1.5 text-xs font-mono">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-white font-semibold truncate">{r.name}</span>
                    <StatusPill status={r.severity} />
                  </div>
                  <div className="text-[0.65rem] text-white/55">
                    {r.metric_name} {r.operator} {r.threshold} (window: {r.window_minutes}m)
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <span className={r.enabled ? "text-emerald-400 text-[0.6rem]" : "text-white/35 text-[0.6rem]"}>
                      {r.enabled ? "ENABLED" : "DISABLED"}
                    </span>
                    {isTeamLead && (
                      <div className="flex items-center gap-2">
                        <button
                          onClick={async () => { await obsApi.toggleAlertRule(r.id, !r.enabled); loadData(); }}
                          className="text-[0.6rem] text-white/60 hover:text-white underline"
                        >
                          {r.enabled ? "Disable" : "Enable"}
                        </button>
                        <button
                          onClick={async () => { await obsApi.deleteAlertRule(r.id); loadData(); }}
                          className="text-red-400 hover:text-red-300"
                          title="Delete Rule"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </ObsShell>
  );
}
