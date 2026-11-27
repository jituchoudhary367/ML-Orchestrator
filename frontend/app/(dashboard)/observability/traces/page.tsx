"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Search, Workflow, ArrowUpRight, AlertTriangle, RefreshCw } from "lucide-react";
import { api, Project } from "@/lib/api";
import { obsApi, TimeRange, TraceSummary } from "@/lib/observability-api";
import { useEventStore } from "@/lib/stores/useEventStore";
import { ObsShell, StatusPill, MetricValue } from "@/components/observability/ObsShell";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const PAGE_SIZE = 20;

export default function WorkflowTracesPage() {
  const [timeRange, setTimeRange] = useState<TimeRange>("all");
  const [projectId, setProjectId] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [agentFilter, setAgentFilter] = useState("all");
  const [providerFilter, setProviderFilter] = useState("all");
  const [failureFilter, setFailureFilter] = useState("all");
  const [evalFilter, setEvalFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);

  const [items, setItems] = useState<TraceSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const subscribe = useEventStore((s) => s.subscribe);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await obsApi.listTraces({
        time_range: timeRange,
        project_id: projectId || undefined,
        status: statusFilter !== "all" ? statusFilter : undefined,
        agent_id: agentFilter !== "all" ? agentFilter : undefined,
        provider: providerFilter !== "all" ? providerFilter : undefined,
        failure_category: failureFilter !== "all" ? failureFilter : undefined,
        eval_outcome: evalFilter !== "all" ? evalFilter : undefined,
        search: search.trim() || undefined,
        limit: PAGE_SIZE,
        offset,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [timeRange, projectId, statusFilter, agentFilter, providerFilter, failureFilter, evalFilter, search, offset]);

  useEffect(() => {
    api.listProjects({ limit: 100 }).then((r) => setProjects(r.projects || [])).catch(() => {});
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const u1 = subscribe("workflow.*", () => loadData());
    const u2 = subscribe("harness.*", () => loadData());
    return () => {
      u1();
      u2();
    };
  }, [subscribe, loadData]);

  return (
    <ObsShell
      title="Workflow Trace Explorer"
      subtitle="Searchable trace history across workflow runs, parent-child executions, retries, providers, and failures"
      timeRange={timeRange}
      onTimeRangeChange={(tr) => { setTimeRange(tr); setOffset(0); }}
      projectId={projectId}
      onProjectChange={(pid) => { setProjectId(pid); setOffset(0); }}
      projects={projects}
      onRefresh={loadData}
      refreshing={loading}
    >
      {/* Filter toolbar */}
      <div className="p-3 rounded-md border border-white/10 bg-[#141416] grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <div className="relative lg:col-span-2">
          <Search className="w-3.5 h-3.5 text-white/35 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => { setSearch(e.target.value); setOffset(0); }}
            placeholder="Search trace ID, workflow ID, project, agent..."
            className="w-full h-8 pl-8 pr-3 rounded border border-white/10 bg-[#0e0e0f] text-xs font-mono text-white outline-none focus:border-orange-500/60"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setOffset(0); }}
          className="h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-xs font-mono text-white/80 outline-none"
        >
          <option value="all">Status: All</option>
          <option value="completed">Completed</option>
          <option value="running">Running</option>
          <option value="failed">Failed</option>
          <option value="blocked">Blocked</option>
          <option value="cancelled">Cancelled</option>
        </select>

        <select
          value={agentFilter}
          onChange={(e) => { setAgentFilter(e.target.value); setOffset(0); }}
          className="h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-xs font-mono text-white/80 outline-none"
        >
          <option value="all">Agent: All</option>
          {["planner", "analyst", "cleaner", "feature_engineer", "model_selector", "trainer", "evaluator", "reviewer_pre", "deployer", "reviewer_post", "monitor", "self_healer"].map((a) => (
            <option key={a} value={a}>{a}</option>
          ))}
        </select>

        <select
          value={providerFilter}
          onChange={(e) => { setProviderFilter(e.target.value); setOffset(0); }}
          className="h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-xs font-mono text-white/80 outline-none"
        >
          <option value="all">Provider: All</option>
          <option value="openai">OpenAI</option>
          <option value="groq">Groq</option>
          <option value="openrouter">OpenRouter</option>
          <option value="ollama">Ollama</option>
        </select>

        <select
          value={failureFilter}
          onChange={(e) => { setFailureFilter(e.target.value); setOffset(0); }}
          className="h-8 px-2 rounded border border-white/10 bg-[#0e0e0f] text-xs font-mono text-white/80 outline-none"
        >
          <option value="all">Failure: Any</option>
          <option value="tool_failure">Tool Failure</option>
          <option value="llm_failure">LLM Failure</option>
          <option value="timeout">Timeout</option>
          <option value="resource_exhaustion">Resource Exhaustion</option>
          <option value="output_validation_failure">Output Validation</option>
          <option value="policy_violation">Policy Violation</option>
        </select>
      </div>

      {/* Eval quick filter row */}
      <div className="flex items-center justify-between text-xs font-mono text-white/50">
        <div className="flex items-center gap-2">
          <span>Eval Outcome:</span>
          {["all", "passed", "failed", "unknown"].map((ev) => (
            <button
              key={ev}
              onClick={() => { setEvalFilter(ev); setOffset(0); }}
              className={`px-2 py-0.5 rounded border text-[0.65rem] uppercase ${
                evalFilter === ev
                  ? "border-orange-500/40 bg-orange-500/15 text-orange-400"
                  : "border-white/10 bg-[#141416] text-white/50 hover:text-white"
              }`}
            >
              {ev}
            </button>
          ))}
        </div>
        <span>Showing {items.length} of {total} traces</span>
      </div>

      {error && (
        <div className="p-3 rounded border border-red-500/30 bg-red-500/10 text-xs font-mono text-red-400 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={Workflow}
          title="No Workflow Traces Found"
          description="No recorded harness traces match the active filters. Execute a pipeline or widen the time range."
        />
      ) : (
        <div className="rounded-md border border-white/10 bg-[#141416] overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow className="bg-white/[0.02]">
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider">Workflow / Trace ID</TableHead>
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider">Project</TableHead>
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider">Status</TableHead>
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider">Duration</TableHead>
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider">Stages / Retries</TableHead>
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider">LLM / Tools</TableHead>
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider">Grounding</TableHead>
                <TableHead className="font-mono text-[0.65rem] uppercase tracking-wider text-right">Inspect</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((t) => (
                <TableRow key={t.workflow_id} className="text-xs">
                  <TableCell>
                    <Link href={`/observability/traces/${encodeURIComponent(t.workflow_id)}`} className="font-mono text-orange-400 hover:underline block">
                      {t.workflow_id}
                    </Link>
                    <span className="font-mono text-[0.65rem] text-white/40">{t.trace_id}</span>
                  </TableCell>
                  <TableCell>
                    <div className="font-medium text-white/90">{t.project_name}</div>
                    <div className="font-mono text-[0.6rem] text-white/40">
                      {t.started_at ? new Date(t.started_at).toLocaleString() : "—"}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-col gap-1 items-start">
                      <StatusPill status={t.status} />
                      {t.self_healed && (
                        <span className="inline-flex items-center gap-1 font-mono text-[0.6rem] text-amber-400">
                          <RefreshCw className="w-2.5 h-2.5" /> Self-Healed
                        </span>
                      )}
                    </div>
                  </TableCell>
                  <TableCell>
                    <MetricValue value={t.duration_seconds} format="seconds" className="text-xs" />
                  </TableCell>
                  <TableCell>
                    <div className="font-mono text-xs">{t.execution_count} execs</div>
                    <div className="font-mono text-[0.65rem] text-white/45">
                      {t.retry_count} retries · {t.agents.length} agents
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="font-mono text-xs">
                      {t.llm_calls_count} LLM · {t.tool_calls_count} tools
                    </div>
                    <div className="font-mono text-[0.65rem] text-white/45">
                      {t.total_tokens.toLocaleString()} tok {t.providers.length > 0 ? `· ${t.providers.join(",")}` : ""}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="font-mono text-[0.65rem] space-x-2">
                      <span className="text-emerald-400">{t.claims_summary.verified || 0}V</span>
                      <span className="text-amber-400">{t.claims_summary.unverified || 0}U</span>
                      <span className="text-red-400">{t.claims_summary.contradicted || 0}C</span>
                    </div>
                  </TableCell>
                  <TableCell className="text-right">
                    <Link href={`/observability/traces/${encodeURIComponent(t.workflow_id)}`}>
                      <Button variant="outline" size="sm" className="h-7 px-2.5 text-xs font-mono">
                        Waterfall <ArrowUpRight className="w-3 h-3 ml-1" />
                      </Button>
                    </Link>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {/* Pagination */}
      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between pt-2">
          <Button
            variant="outline"
            size="sm"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Previous
          </Button>
          <span className="font-mono text-xs text-white/50">
            Page {Math.floor(offset / PAGE_SIZE) + 1} of {Math.ceil(total / PAGE_SIZE)}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </Button>
        </div>
      )}
    </ObsShell>
  );
}
