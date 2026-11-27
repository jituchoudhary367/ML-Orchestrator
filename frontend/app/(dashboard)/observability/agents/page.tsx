"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import { Cpu, AlertTriangle } from "lucide-react";
import { api, Project } from "@/lib/api";
import { AgentPerformanceMetric, obsApi, TimeRange } from "@/lib/observability-api";
import { ObsShell, MetricValue, StatusPill } from "@/components/observability/ObsShell";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export default function AgentPerformancePage() {
  const [timeRange, setTimeRange] = useState<TimeRange>("7d");
  const [projectId, setProjectId] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [agents, setAgents] = useState<AgentPerformanceMetric[]>([]);
  const [selectedAgent, setSelectedAgent] = useState<AgentPerformanceMetric | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await obsApi.getAgentPerformance({ time_range: timeRange, project_id: projectId || undefined });
      setAgents(res.agents);
      if (res.agents.length > 0 && !selectedAgent) {
        setSelectedAgent(res.agents.find((a) => a.execution_volume > 0) || res.agents[0]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [timeRange, projectId, selectedAgent]);

  useEffect(() => {
    api.listProjects({ limit: 100 }).then((r) => setProjects(r.projects || [])).catch(() => {});
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const activeAgents = agents.filter((a) => a.execution_volume > 0);

  return (
    <ObsShell
      title="Agent Performance Analytics"
      subtitle={`Multi-metric telemetry across all 11 specialized agents + reviewer gates (${timeRange.toUpperCase()})`}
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

      {loading && agents.length === 0 ? (
        <Skeleton className="h-96 w-full" />
      ) : (
        <div className="space-y-5">
          {/* Comparison chart only when active telemetry exists */}
          {activeAgents.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-md border border-white/10 bg-[#141416] p-4">
                <div className="font-mono text-[0.65rem] uppercase tracking-widest text-white/55 mb-3">
                  Mean Latency by Agent (Seconds · {timeRange})
                </div>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={activeAgents}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                      <XAxis dataKey="agent_id" tick={{ fill: "#9ca3af", fontSize: 10 }} />
                      <YAxis tick={{ fill: "#9ca3af", fontSize: 10 }} unit="s" />
                      <Tooltip contentStyle={{ backgroundColor: "#0e0e0f", borderColor: "rgba(255,255,255,0.12)", fontSize: 12 }} />
                      <Bar dataKey="avg_duration_seconds" name="Avg Duration (s)" fill="#f97316" radius={[2, 2, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-md border border-white/10 bg-[#141416] p-4">
                <div className="font-mono text-[0.65rem] uppercase tracking-widest text-white/55 mb-3">
                  Execution Outcomes by Agent (Count · {timeRange})
                </div>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={activeAgents}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                      <XAxis dataKey="agent_id" tick={{ fill: "#9ca3af", fontSize: 10 }} />
                      <YAxis tick={{ fill: "#9ca3af", fontSize: 10 }} />
                      <Tooltip contentStyle={{ backgroundColor: "#0e0e0f", borderColor: "rgba(255,255,255,0.12)", fontSize: 12 }} />
                      <Bar dataKey="successful_executions" stackId="a" name="Succeeded" fill="#22c55e" />
                      <Bar dataKey="failed_executions" stackId="a" name="Failed" fill="#ef4444" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* Full per-agent table */}
          <div className="rounded-md border border-white/10 bg-[#141416] overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow className="bg-white/[0.02]">
                  <TableHead className="font-mono text-[0.65rem] uppercase">Agent</TableHead>
                  <TableHead className="font-mono text-[0.65rem] uppercase">Volume</TableHead>
                  <TableHead className="font-mono text-[0.65rem] uppercase">Success / Fail</TableHead>
                  <TableHead className="font-mono text-[0.65rem] uppercase">Avg / P95 Lat</TableHead>
                  <TableHead className="font-mono text-[0.65rem] uppercase">Retries / Escal</TableHead>
                  <TableHead className="font-mono text-[0.65rem] uppercase">Tools / LLM</TableHead>
                  <TableHead className="font-mono text-[0.65rem] uppercase">Violations</TableHead>
                  <TableHead className="font-mono text-[0.65rem] uppercase">Grounding</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {agents.map((a) => (
                  <TableRow
                    key={a.agent_id}
                    onClick={() => setSelectedAgent(a)}
                    className={`cursor-pointer text-xs ${selectedAgent?.agent_id === a.agent_id ? "bg-orange-500/[0.08]" : ""}`}
                  >
                    <TableCell>
                      <div className="flex items-center gap-2 font-mono font-semibold text-white">
                        <Cpu className="w-3.5 h-3.5 text-orange-400" />
                        {a.agent_id}
                      </div>
                      <div className="font-mono text-[0.6rem] text-white/35">
                        {a.contract_version ? `contract v${a.contract_version}` : "alias"}
                      </div>
                    </TableCell>
                    <TableCell className="font-mono">{a.execution_volume}</TableCell>
                    <TableCell className="font-mono">
                      <div><MetricValue value={a.success_rate} format="percent" unavailableLabel="—" /></div>
                      <div className="text-[0.65rem] text-white/45">{a.successful_executions} ok / {a.failed_executions} err</div>
                    </TableCell>
                    <TableCell className="font-mono">
                      <div><MetricValue value={a.avg_duration_seconds} format="seconds" unavailableLabel="—" /></div>
                      <div className="text-[0.65rem] text-white/45">
                        P95: <MetricValue value={a.p95_duration_seconds} format="seconds" unavailableLabel="<5 runs" />
                      </div>
                    </TableCell>
                    <TableCell className="font-mono">
                      <div>R: <MetricValue value={a.retry_frequency} format="percent" unavailableLabel="—" /></div>
                      <div className="text-[0.65rem] text-white/45">E: <MetricValue value={a.escalation_frequency} format="percent" unavailableLabel="—" /></div>
                    </TableCell>
                    <TableCell className="font-mono">
                      <div>{a.tool_usage_count}T · {a.llm_calls_count}L</div>
                      <div className="text-[0.65rem] text-white/45">{a.total_tokens.toLocaleString()} tok</div>
                    </TableCell>
                    <TableCell className="font-mono">
                      <span className={a.contract_violations > 0 ? "text-red-400" : "text-white/60"}>
                        {a.contract_violations}
                      </span>
                    </TableCell>
                    <TableCell className="font-mono">
                      <MetricValue value={a.grounding_rate} format="percent" unavailableLabel="No claims" />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          {/* Selected Agent Drill-Down */}
          {selectedAgent && (
            <div className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-3">
              <div className="flex items-center justify-between border-b border-white/10 pb-2">
                <span className="font-mono text-xs font-semibold uppercase text-white">
                  Drill-Down: {selectedAgent.agent_id}
                </span>
                <span className="font-mono text-xs text-white/50">
                  Cost: <MetricValue value={selectedAgent.estimated_cost_usd} format="usd" unavailableLabel="Unpriced" />
                </span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono">
                <div>
                  <div className="text-[0.65rem] text-white/45 uppercase mb-1.5">Recurring Failure Categories</div>
                  {Object.keys(selectedAgent.failure_categories).length === 0 ? (
                    <div className="text-white/35">No failures recorded in window.</div>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(selectedAgent.failure_categories).map(([cat, count]) => (
                        <span key={cat} className="px-2 py-1 rounded bg-red-500/10 border border-red-500/25 text-red-300">
                          {cat}: {count}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div>
                  <div className="text-[0.65rem] text-white/45 uppercase mb-1.5">Recent Executions</div>
                  {selectedAgent.recent_executions.length === 0 ? (
                    <div className="text-white/35">No executions recorded yet.</div>
                  ) : (
                    <div className="space-y-1.5">
                      {selectedAgent.recent_executions.map((rx) => (
                        <Link
                          key={rx.execution_id}
                          href={`/observability/traces/${encodeURIComponent(rx.workflow_id)}`}
                          className="flex items-center justify-between p-2 rounded border border-white/5 bg-[#0e0e0f] hover:border-orange-500/40"
                        >
                          <span className="text-orange-400">{rx.execution_id}</span>
                          <div className="flex items-center gap-2">
                            <MetricValue value={rx.duration_seconds} format="seconds" />
                            <StatusPill status={rx.status} />
                          </div>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </ObsShell>
  );
}
