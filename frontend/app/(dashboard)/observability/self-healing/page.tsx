"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, AlertTriangle } from "lucide-react";
import { api, Project } from "@/lib/api";
import { obsApi, SelfHealingAnalyticsResponse, TimeRange } from "@/lib/observability-api";
import { useEventStore } from "@/lib/stores/useEventStore";
import { ObsShell, MetricValue, StatusPill } from "@/components/observability/ObsShell";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

export default function SelfHealingObservabilityPage() {
  const [timeRange, setTimeRange] = useState<TimeRange>("7d");
  const [projectId, setProjectId] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [data, setData] = useState<SelfHealingAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const subscribe = useEventStore((s) => s.subscribe);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await obsApi.getSelfHealing({ time_range: timeRange, project_id: projectId || undefined });
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [timeRange, projectId]);

  useEffect(() => {
    api.listProjects({ limit: 100 }).then((r) => setProjects(r.projects || [])).catch(() => {});
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const unsub = subscribe("harness.recovery_attempted", () => loadData());
    return () => unsub();
  }, [subscribe, loadData]);

  return (
    <ObsShell
      title="Self-Healing & Recovery Observability"
      subtitle="Tracks failure detection, proposed repairs, validation acceptance/rejection, and verified recovery outcomes"
      timeRange={timeRange}
      onTimeRangeChange={setTimeRange}
      projectId={projectId}
      onProjectChange={setProjectId}
      projects={projects}
      onRefresh={loadData}
      refreshing={loading}
    >
      {error && (
        <div className="p-3 rounded border border-red-500/30 bg-red-500/10 text-xs font-mono text-red-400 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" /> {error}
        </div>
      )}

      {loading && !data ? (
        <Skeleton className="h-72 w-full" />
      ) : data ? (
        <div className="space-y-5">
          {/* Lifecycle breakdown */}
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-2.5">
            {[
              { label: "Failure Events", val: data.summary.failure_events, cls: "text-white" },
              { label: "Repair Attempted", val: data.summary.recovery_attempts, cls: "text-amber-400" },
              { label: "Repair Accepted", val: data.summary.repair_accepted, cls: "text-emerald-300" },
              { label: "Repair Rejected", val: data.summary.repair_rejected, cls: "text-red-400" },
              { label: "Recovery Verified", val: data.summary.recovery_verified, cls: "text-emerald-400" },
              { label: "Recovery Failed", val: data.summary.recovery_failed, cls: "text-red-400" },
              { label: "Escalated", val: data.summary.escalations, cls: "text-orange-400" },
            ].map((k) => (
              <div key={k.label} className="p-3 rounded border border-white/10 bg-[#141416]">
                <div className="font-mono text-[0.58rem] uppercase text-white/40">{k.label}</div>
                <div className={`font-mono text-lg font-semibold mt-1 ${k.cls}`}>{k.val}</div>
              </div>
            ))}
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.58rem] uppercase text-white/40">Recovery Latency</div>
              <div className="text-lg font-semibold mt-1">
                <MetricValue value={data.summary.avg_recovery_latency_seconds} format="seconds" />
              </div>
            </div>
          </div>

          {data.events.items.length === 0 ? (
            <EmptyState
              icon={RefreshCw}
              title="No Failure or Self-Healing Events"
              description="Failures, SelfHealer repair diagnoses, and verified post-repair retries appear here."
            />
          ) : (
            <div className="space-y-3">
              {data.events.items.map((ev) => (
                <div key={ev.execution_id} className="p-4 rounded-md border border-white/10 bg-[#141416] space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5 font-mono text-xs">
                      <span className="text-white font-semibold">{ev.agent_id}</span>
                      <span className="text-white/40">attempt #{ev.attempt}</span>
                      <span className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-white/70">
                        {ev.failure_category}
                      </span>
                      {ev.applied_repair && (
                        <span className="px-2 py-0.5 rounded bg-amber-500/10 border border-amber-500/25 text-amber-300">
                          fix: {ev.applied_repair} ({ev.repair_source || "rule"})
                        </span>
                      )}
                    </div>
                    <StatusPill status={ev.lifecycle_stage} />
                  </div>

                  {ev.original_failure && (
                    <div className="p-2.5 rounded bg-[#0e0e0f] border border-white/5 font-mono text-[0.7rem] text-red-300/90">
                      {ev.original_failure}
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[0.65rem] font-mono text-white/50">
                    <div className="flex flex-wrap gap-3">
                      <span>Project: {ev.project_name}</span>
                      <span>Post-Repair Validation: {ev.validation_after_repair || "N/A"}</span>
                      <span>Workflow Outcome: {ev.workflow_outcome}</span>
                    </div>
                    <Link href={`/observability/traces/${encodeURIComponent(ev.workflow_id)}`} className="text-orange-400 hover:underline">
                      Inspect Trace: {ev.workflow_id}
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </ObsShell>
  );
}
