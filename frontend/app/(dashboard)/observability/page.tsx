"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight } from "lucide-react";
import { api, Project } from "@/lib/api";
import { obsApi, ObservabilityOverview, TimeRange } from "@/lib/observability-api";
import { useEventStore } from "@/lib/stores/useEventStore";
import { ObsShell, MetricValue } from "@/components/observability/ObsShell";
import { Skeleton } from "@/components/ui/skeleton";

export default function ObservabilityOverviewPage() {
  const [timeRange, setTimeRange] = useState<TimeRange>("24h");
  const [projectId, setProjectId] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [data, setData] = useState<ObservabilityOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const subscribe = useEventStore((s) => s.subscribe);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const ov = await obsApi.getOverview({ time_range: timeRange, project_id: projectId || undefined });
      setData(ov);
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
    const u1 = subscribe("harness.*", () => loadData());
    const u2 = subscribe("workflow.*", () => loadData());
    const u3 = subscribe("alert.*", () => loadData());
    return () => { u1(); u2(); u3(); };
  }, [subscribe, loadData]);

  return (
    <ObsShell
      title="Operational Intelligence Overview"
      subtitle={`Aggregated telemetry across Agent Harness, Grounding Registry, and Evaluation Engine (${timeRange.toUpperCase()})`}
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
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-44 w-full" />)}
        </div>
      ) : data ? (
        <div className="space-y-5">
          {/* Row 1: Workflow & Agent KPIs */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <section className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-3">
              <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
                <h2 className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">Workflow KPIs ({timeRange})</h2>
                <Link href="/observability/traces" className="text-[0.65rem] font-mono text-orange-400 hover:underline flex items-center gap-1">
                  Trace Explorer <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
              <div className="grid grid-cols-3 sm:grid-cols-4 gap-3">
                <div><div className="text-[0.65rem] text-white/40 font-mono">TOTAL</div><div className="text-lg font-semibold mt-0.5"><MetricValue value={data.workflows.total} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">RUNNING</div><div className="text-lg font-semibold text-orange-400 mt-0.5"><MetricValue value={data.workflows.running} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">SUCCEEDED</div><div className="text-lg font-semibold text-emerald-400 mt-0.5"><MetricValue value={data.workflows.successful} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">FAILED</div><div className="text-lg font-semibold text-red-400 mt-0.5"><MetricValue value={data.workflows.failed} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">CANCELLED</div><div className="text-lg font-semibold text-white/70 mt-0.5"><MetricValue value={data.workflows.cancelled} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">SUCCESS RATE</div><div className="text-lg font-semibold mt-0.5"><MetricValue value={data.workflows.success_rate} format="percent" /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">AVG DURATION</div><div className="text-lg font-semibold mt-0.5"><MetricValue value={data.workflows.avg_duration_seconds} format="seconds" /></div></div>
                <div>
                  <div className="text-[0.65rem] text-white/40 font-mono">P95 DURATION</div>
                  <div className="text-lg font-semibold mt-0.5">
                    <MetricValue value={data.workflows.p95_duration_seconds} format="seconds" unavailableLabel="Sample < 5" />
                  </div>
                </div>
              </div>
            </section>

            <section className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-3">
              <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
                <h2 className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">Agent Execution KPIs ({timeRange})</h2>
                <Link href="/observability/agents" className="text-[0.65rem] font-mono text-orange-400 hover:underline flex items-center gap-1">
                  Agent Analytics <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div><div className="text-[0.65rem] text-white/40 font-mono">EXECUTIONS</div><div className="text-lg font-semibold mt-0.5"><MetricValue value={data.agents.total_executions} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">SUCCEEDED</div><div className="text-lg font-semibold text-emerald-400 mt-0.5"><MetricValue value={data.agents.successful_executions} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">FAILED</div><div className="text-lg font-semibold text-red-400 mt-0.5"><MetricValue value={data.agents.failed_executions} /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">RETRY RATE</div><div className="text-lg font-semibold mt-0.5"><MetricValue value={data.agents.retry_rate} format="percent" /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">AVG LATENCY</div><div className="text-lg font-semibold mt-0.5"><MetricValue value={data.agents.avg_latency_seconds} format="seconds" /></div></div>
                <div><div className="text-[0.65rem] text-white/40 font-mono">P95 LATENCY</div><div className="text-lg font-semibold mt-0.5"><MetricValue value={data.agents.p95_latency_seconds} format="seconds" unavailableLabel="Sample < 5" /></div></div>
              </div>
              {data.agents.recurring_failure_agents.length > 0 && (
                <div className="pt-2 border-t border-white/[0.06] flex flex-wrap items-center gap-2 text-xs font-mono">
                  <span className="text-red-400">Recurring Failures:</span>
                  {data.agents.recurring_failure_agents.map((a) => (
                    <span key={a.agent_id} className="px-2 py-0.5 rounded bg-red-500/10 border border-red-500/25 text-red-300">
                      {a.agent_id} ({a.failure_count})
                    </span>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Row 2: Reliability, Grounding & Quality, LLM & Resources */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <section className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-3">
              <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
                <h2 className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">System Reliability</h2>
                <Link href="/observability/self-healing" className="text-[0.65rem] font-mono text-orange-400 hover:underline">
                  Self-Healing
                </Link>
              </div>
              <div className="space-y-2 text-xs font-mono">
                <div className="flex justify-between"><span className="text-white/55">Workflow Failure Rate</span><MetricValue value={data.reliability.workflow_failure_rate} format="percent" /></div>
                <div className="flex justify-between"><span className="text-white/55">Agent Failure Rate</span><MetricValue value={data.reliability.agent_failure_rate} format="percent" /></div>
                <div className="flex justify-between"><span className="text-white/55">Timeout Rate</span><MetricValue value={data.reliability.timeout_rate} format="percent" /></div>
                <div className="flex justify-between"><span className="text-white/55">Tool Failure Rate</span><MetricValue value={data.reliability.tool_failure_rate} format="percent" /></div>
                <div className="flex justify-between"><span className="text-white/55">Recovery Verified Rate</span><MetricValue value={data.reliability.recovery_success_rate} format="percent" /></div>
                <div className="flex justify-between"><span className="text-white/55">Escalation Rate</span><MetricValue value={data.reliability.escalation_rate} format="percent" /></div>
                <div className="flex justify-between border-t border-white/5 pt-1.5"><span className="text-white/70">Critical Policy Violations</span><MetricValue value={data.reliability.critical_policy_violations} className={data.reliability.critical_policy_violations > 0 ? "text-red-400" : "text-emerald-400"} /></div>
              </div>
            </section>

            <section className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-3">
              <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
                <h2 className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">Grounding & Eval Quality</h2>
                <Link href="/observability/grounding" className="text-[0.65rem] font-mono text-orange-400 hover:underline">
                  Inspect Claims
                </Link>
              </div>
              <div className="space-y-2 text-xs font-mono">
                <div className="flex justify-between"><span className="text-white/55">Verified Claims</span><MetricValue value={data.grounding_and_quality.verified_claims} className="text-emerald-400" /></div>
                <div className="flex justify-between"><span className="text-white/55">Unverified Claims</span><MetricValue value={data.grounding_and_quality.unverified_claims} className="text-amber-400" /></div>
                <div className="flex justify-between"><span className="text-white/55">Contradicted Claims</span><MetricValue value={data.grounding_and_quality.contradicted_claims} className={data.grounding_and_quality.contradicted_claims > 0 ? "text-red-400" : ""} /></div>
                <div className="flex justify-between"><span className="text-white/55">Evidence Validation Failures</span><MetricValue value={data.grounding_and_quality.evidence_validation_failures} /></div>
                <div className="flex justify-between border-t border-white/5 pt-1.5"><span className="text-white/55">Evaluation Pass Rate</span><MetricValue value={data.grounding_and_quality.evaluation_pass_rate} format="percent" /></div>
                <div className="flex justify-between"><span className="text-white/55">Regression Alerts (Open)</span><MetricValue value={data.grounding_and_quality.regression_alerts} /></div>
                <div className="flex justify-between"><span className="text-white/55">Quality Gate Failures</span><MetricValue value={data.grounding_and_quality.quality_gate_failures} className={data.grounding_and_quality.quality_gate_failures > 0 ? "text-red-400" : ""} /></div>
              </div>
            </section>

            <section className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-3">
              <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
                <h2 className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">LLM & Resource Usage</h2>
                <Link href="/observability/costs" className="text-[0.65rem] font-mono text-orange-400 hover:underline">
                  Cost Breakdown
                </Link>
              </div>
              <div className="space-y-2 text-xs font-mono">
                <div className="flex justify-between"><span className="text-white/55">LLM Requests</span><MetricValue value={data.llm_and_resources.llm_requests} /></div>
                <div className="flex justify-between"><span className="text-white/55">Total Tokens</span><MetricValue value={data.llm_and_resources.total_tokens} /></div>
                <div className="flex justify-between">
                  <span className="text-white/55">Estimated Cost ({data.llm_and_resources.cost_status})</span>
                  <MetricValue value={data.llm_and_resources.estimated_cost_usd} format="usd" unavailableLabel="Unpriced" />
                </div>
                <div className="flex justify-between"><span className="text-white/55">Tool Execution Volume</span><MetricValue value={data.llm_and_resources.tool_execution_volume} /></div>
                <div className="flex justify-between"><span className="text-white/55">Open Operational Incidents</span><MetricValue value={data.llm_and_resources.open_incidents} className={data.llm_and_resources.open_incidents > 0 ? "text-red-400" : ""} /></div>
                <div className="pt-2 border-t border-white/5">
                  <div className="text-[0.6rem] text-white/40 uppercase mb-1">Provider Distribution</div>
                  {Object.keys(data.llm_and_resources.provider_distribution).length === 0 ? (
                    <span className="text-white/35">No LLM calls recorded in window</span>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(data.llm_and_resources.provider_distribution).map(([p, cnt]) => (
                        <span key={p} className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[0.65rem]">
                          {p}: {cnt}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </section>
          </div>
        </div>
      ) : null}
    </ObsShell>
  );
}
