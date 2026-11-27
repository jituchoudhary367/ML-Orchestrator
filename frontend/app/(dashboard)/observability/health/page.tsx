"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Server, AlertTriangle } from "lucide-react";
import { obsApi, SystemHealthResponse } from "@/lib/observability-api";
import { ObsShell, StatusPill, MetricValue } from "@/components/observability/ObsShell";
import { Skeleton } from "@/components/ui/skeleton";

export default function SystemHealthPage() {
  const [data, setData] = useState<SystemHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await obsApi.getSystemHealth();
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <ObsShell
      title="System Health & Telemetry Infrastructure"
      subtitle="Live dependency probes for Database, Redis Streams, Qdrant, MLflow, Celery Workers, Storage, and Prometheus"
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
          <div className="p-4 rounded-md border border-white/10 bg-[#141416] flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <Server className="w-5 h-5 text-orange-400" />
              <div>
                <div className="font-mono text-xs uppercase tracking-widest text-white/50">Overall Platform Status</div>
                <div className="font-mono text-xs text-white/40 mt-0.5">
                  Checked: {new Date(data.checked_at).toLocaleString()}
                </div>
              </div>
            </div>
            <StatusPill status={data.overall_status} />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {data.dependencies.map((dep) => (
              <div key={dep.name} className="p-4 rounded-md border border-white/10 bg-[#141416] space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sm font-semibold text-white">{dep.name}</span>
                  <StatusPill status={dep.status} />
                </div>
                <div className="font-mono text-xs text-white/55">{dep.detail}</div>
                <div className="pt-1 font-mono text-[0.65rem] text-white/40 flex justify-between">
                  <span>Component: {dep.component}</span>
                  <span>Latency: <MetricValue value={dep.latency_ms} format="ms" unavailableLabel="—" /></span>
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {/* Event Outbox */}
            <div className="p-4 rounded-md border border-white/10 bg-[#141416] space-y-2 font-mono text-xs">
              <div className="text-[0.65rem] uppercase tracking-widest text-white/50 border-b border-white/10 pb-2">
                Transactional Outbox & Event Log
              </div>
              <div className="flex justify-between"><span className="text-white/50">Pending</span><MetricValue value={data.event_outbox.pending} /></div>
              <div className="flex justify-between"><span className="text-white/50">Published</span><MetricValue value={data.event_outbox.published} className="text-emerald-400" /></div>
              <div className="flex justify-between"><span className="text-white/50">Failed</span><MetricValue value={data.event_outbox.failed} className="text-amber-400" /></div>
              <div className="flex justify-between"><span className="text-white/50">Dead Letter</span><MetricValue value={data.event_outbox.dead_letter} className="text-red-400" /></div>
              <div className="flex justify-between"><span className="text-white/50">Durable Event Log</span><MetricValue value={data.event_outbox.event_log_total} /></div>
            </div>

            {/* Prometheus Telemetry */}
            <div className="p-4 rounded-md border border-white/10 bg-[#141416] space-y-2 font-mono text-xs">
              <div className="text-[0.65rem] uppercase tracking-widest text-white/50 border-b border-white/10 pb-2">
                Prometheus In-Process Counters
              </div>
              <div className="flex justify-between"><span className="text-white/50">HTTP Requests</span><MetricValue value={data.prometheus.http_requests_total} /></div>
              <div className="flex justify-between"><span className="text-white/50">HTTP 5xx Error Rate</span><MetricValue value={data.prometheus.http_error_rate} format="percent" /></div>
              <div className="flex justify-between"><span className="text-white/50">Harness Executions</span><MetricValue value={data.prometheus.harness_executions_total} /></div>
              <div className="flex justify-between"><span className="text-white/50">Tool Gateway Calls</span><MetricValue value={data.prometheus.tool_calls_total} /></div>
              <div className="flex justify-between"><span className="text-white/50">Validation Failures</span><MetricValue value={data.prometheus.validation_failures_total} /></div>
              <div className="flex justify-between"><span className="text-white/50">Active Pipelines</span><MetricValue value={data.prometheus.pipelines_active} /></div>
            </div>

            {/* LLM Configuration */}
            <div className="p-4 rounded-md border border-white/10 bg-[#141416] space-y-2 font-mono text-xs">
              <div className="text-[0.65rem] uppercase tracking-widest text-white/50 border-b border-white/10 pb-2">
                Default LLM Provider Configuration
              </div>
              <div className="flex justify-between"><span className="text-white/50">Mode</span><StatusPill status={data.llm_provider.configured ? "up" : "degraded"} /></div>
              <div className="flex justify-between"><span className="text-white/50">Execution Mode</span><span className="text-white/80">{data.llm_provider.mode}</span></div>
              <div className="flex justify-between"><span className="text-white/50">Default Model</span><span className="text-white/80 truncate max-w-[180px]">{data.llm_provider.default_model}</span></div>
              <div className="flex justify-between"><span className="text-white/50">Base URL</span><span className="text-white/60 truncate max-w-[180px]">{data.llm_provider.base_url}</span></div>
            </div>
          </div>
        </div>
      ) : null}
    </ObsShell>
  );
}
