"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import { AlertTriangle } from "lucide-react";
import { api, Project } from "@/lib/api";
import { CostAnalyticsResponse, obsApi, TimeRange } from "@/lib/observability-api";
import { ObsShell, MetricValue } from "@/components/observability/ObsShell";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export default function CostsObservabilityPage() {
  const [timeRange, setTimeRange] = useState<TimeRange>("7d");
  const [projectId, setProjectId] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [providerFilter, setProviderFilter] = useState("all");
  const [data, setData] = useState<CostAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await obsApi.getCosts({
        time_range: timeRange,
        project_id: projectId || undefined,
        provider: providerFilter !== "all" ? providerFilter : undefined,
      });
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [timeRange, projectId, providerFilter]);

  useEffect(() => {
    api.listProjects({ limit: 100 }).then((r) => setProjects(r.projects || [])).catch(() => {});
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <ObsShell
      title="Costs & Resource Observability"
      subtitle="Token consumption, configured provider pricing estimates (never fabricated for unpriced models), and operational resource usage"
      timeRange={timeRange}
      onTimeRangeChange={setTimeRange}
      projectId={projectId}
      onProjectChange={setProjectId}
      projects={projects}
      onRefresh={loadData}
      refreshing={loading}
      actions={
        <select
          value={providerFilter}
          onChange={(e) => setProviderFilter(e.target.value)}
          className="h-8 px-2.5 rounded border border-white/10 bg-[#0e0e0f] text-xs font-mono text-white/80 outline-none"
        >
          <option value="all">All Providers</option>
          <option value="openai">OpenAI</option>
          <option value="groq">Groq</option>
          <option value="openrouter">OpenRouter</option>
          <option value="ollama">Ollama</option>
        </select>
      }
    >
      {error && (
        <div className="p-3 rounded border border-red-500/30 bg-red-500/10 text-xs font-mono text-red-400 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" /> {error}
        </div>
      )}

      {loading && !data ? (
        <Skeleton className="h-80 w-full" />
      ) : data ? (
        <div className="space-y-5">
          <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">LLM Requests</div>
              <div className="text-lg font-semibold mt-1"><MetricValue value={data.llm_usage.requests} /></div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Total Tokens</div>
              <div className="text-lg font-semibold mt-1"><MetricValue value={data.llm_usage.total_tokens} /></div>
              <div className="font-mono text-[0.6rem] text-white/35">
                {data.llm_usage.prompt_tokens.toLocaleString()} in / {data.llm_usage.completion_tokens.toLocaleString()} out
              </div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Estimated Cost</div>
              <div className="text-lg font-semibold text-orange-400 mt-1">
                <MetricValue value={data.llm_usage.estimated_cost_usd} format="usd" unavailableLabel="Unpriced" />
              </div>
              <div className="font-mono text-[0.58rem] text-white/40">{data.llm_usage.cost_basis}</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Tool Executions</div>
              <div className="text-lg font-semibold mt-1"><MetricValue value={data.operational_usage.tool_executions} /></div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Compute Time</div>
              <div className="text-lg font-semibold mt-1"><MetricValue value={data.operational_usage.total_duration_seconds} format="seconds" /></div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Total Retries</div>
              <div className="text-lg font-semibold mt-1"><MetricValue value={data.operational_usage.retries} /></div>
            </div>
          </div>

          {data.daily_trend.length > 0 && (
            <div className="rounded-md border border-white/10 bg-[#141416] p-4">
              <div className="font-mono text-[0.65rem] uppercase tracking-widest text-white/55 mb-3">
                Daily Token Consumption ({timeRange})
              </div>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.daily_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                    <XAxis dataKey="key" tick={{ fill: "#9ca3af", fontSize: 10 }} />
                    <YAxis tick={{ fill: "#9ca3af", fontSize: 10 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0e0e0f", borderColor: "rgba(255,255,255,0.12)", fontSize: 12 }} />
                    <Bar dataKey="prompt_tokens" stackId="t" name="Prompt Tokens" fill="#f97316" />
                    <Bar dataKey="completion_tokens" stackId="t" name="Completion Tokens" fill="#22c55e" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Breakdown tables */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="rounded-md border border-white/10 bg-[#141416] overflow-hidden">
              <div className="px-4 py-2.5 border-b border-white/10 font-mono text-[0.65rem] uppercase tracking-widest text-white/55">
                Cost & Usage by Provider / Model
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Model</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Reqs</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Tokens</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Est. Cost</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.by_model.length === 0 ? (
                    <TableRow><TableCell colSpan={4} className="text-center font-mono text-xs text-white/35">No model usage recorded</TableCell></TableRow>
                  ) : data.by_model.map((m) => (
                    <TableRow key={m.key} className="text-xs font-mono">
                      <TableCell className="text-white">{m.key}</TableCell>
                      <TableCell>{m.requests}</TableCell>
                      <TableCell>{m.total_tokens.toLocaleString()}</TableCell>
                      <TableCell><MetricValue value={m.cost_usd} format="usd" unavailableLabel="Unpriced" /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>

            <div className="rounded-md border border-white/10 bg-[#141416] overflow-hidden">
              <div className="px-4 py-2.5 border-b border-white/10 font-mono text-[0.65rem] uppercase tracking-widest text-white/55">
                Cost & Usage by Agent / Workflow
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Workflow / Agent</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Reqs</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Tokens</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Est. Cost</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.by_workflow.length === 0 ? (
                    <TableRow><TableCell colSpan={4} className="text-center font-mono text-xs text-white/35">No workflow LLM usage recorded</TableCell></TableRow>
                  ) : data.by_workflow.map((w) => (
                    <TableRow key={w.key} className="text-xs font-mono">
                      <TableCell>
                        <Link href={`/observability/traces/${encodeURIComponent(w.key)}`} className="text-orange-400 hover:underline">
                          {w.key}
                        </Link>
                      </TableCell>
                      <TableCell>{w.requests}</TableCell>
                      <TableCell>{w.total_tokens.toLocaleString()}</TableCell>
                      <TableCell><MetricValue value={w.cost_usd} format="usd" unavailableLabel="Unpriced" /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>

          {/* Pricing Catalog Transparency */}
          <div className="rounded-md border border-white/10 bg-[#141416] p-4 text-xs font-mono">
            <div className="text-[0.65rem] uppercase tracking-widest text-white/55 mb-2">
              Configured Pricing Catalog (Version {data.pricing_catalog.version} · {data.pricing_catalog.currency})
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
              {data.pricing_catalog.models.map((pm, idx) => (
                <div key={idx} className="p-2 rounded border border-white/5 bg-[#0e0e0f]">
                  <div className="text-white/85">{pm.provider} / {pm.model_pattern}</div>
                  <div className="text-[0.6rem] text-white/45 mt-0.5">
                    {pm.tier === "paid" ? `$${pm.input_per_1m_usd}/1M in · $${pm.output_per_1m_usd}/1M out` : pm.tier.toUpperCase()}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </ObsShell>
  );
}
