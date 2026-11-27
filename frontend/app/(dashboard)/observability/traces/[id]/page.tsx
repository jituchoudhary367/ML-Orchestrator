"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, AlertTriangle, Eye, EyeOff, Lock, ShieldCheck, Wrench, Cpu, Layers, FileCode } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { ExecutionDetail, obsApi, TraceDetailResponse, WaterfallSpan } from "@/lib/observability-api";
import { ObsShell, StatusPill, MetricValue } from "@/components/observability/ObsShell";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

type InspectorTab = "execution" | "llm" | "tools" | "validation" | "state" | "evidence" | "artifacts";

const SPAN_BAR_COLOR: Record<string, string> = {
  workflow: "bg-white/25",
  agent: "bg-orange-500/80",
  retry: "bg-amber-500/85",
  llm: "bg-sky-500/80",
  tool: "bg-emerald-500/80",
  validation: "bg-teal-400/80",
  recovery: "bg-amber-400/90",
};

export default function TraceDetailPage() {
  const params = useParams();
  const traceIdParam = String(params?.id || "");
  const { isTeamLead } = useAuth();

  const [trace, setTrace] = useState<TraceDetailResponse | null>(null);
  const [selectedExecId, setSelectedExecId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<InspectorTab>("execution");
  const [includePrompts, setIncludePrompts] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadTrace = useCallback(async () => {
    if (!traceIdParam) return;
    setLoading(true);
    setError(null);
    try {
      const data = await obsApi.getTraceDetail(traceIdParam, includePrompts);
      setTrace(data);
      if (!selectedExecId && data.executions.length > 0) {
        setSelectedExecId(data.executions[0].execution_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [traceIdParam, includePrompts, selectedExecId]);

  useEffect(() => {
    loadTrace();
  }, [loadTrace]);

  const selectedExec: ExecutionDetail | undefined = trace?.executions.find(
    (e) => e.execution_id === selectedExecId
  );

  const totalDurMs = Math.max(trace?.duration_ms || 1, 1);

  const spanDepth = (sp: WaterfallSpan): number => {
    if (!sp.parent_span_id) return 0;
    if (sp.span_type === "agent" || sp.span_type === "retry") return 1;
    return 2;
  };

  return (
    <ObsShell
      title={`Trace Waterfall · ${trace?.workflow_id || traceIdParam}`}
      subtitle={trace ? `Project: ${trace.project_name} · Trace ID: ${trace.trace_id} · Provenance Edges: ${trace.provenance_edges_count}` : "Loading execution trace..."}
      onRefresh={loadTrace}
      refreshing={loading}
      actions={
        <div className="flex items-center gap-2">
          {isTeamLead && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIncludePrompts((v) => !v)}
              title="Secrets are always redacted on the server"
            >
              {includePrompts ? <EyeOff className="w-3.5 h-3.5 mr-1.5" /> : <Eye className="w-3.5 h-3.5 mr-1.5" />}
              {includePrompts ? "Hide Prompt Previews" : "Inspect Redacted Prompts"}
            </Button>
          )}
          <Link href="/observability/traces">
            <Button variant="outline" size="sm">
              <ArrowLeft className="w-3.5 h-3.5 mr-1.5" /> All Traces
            </Button>
          </Link>
        </div>
      }
    >
      {error && (
        <div className="p-3 rounded border border-red-500/30 bg-red-500/10 text-xs font-mono text-red-400 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" /> {error}
        </div>
      )}

      {loading && !trace ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-72 w-full" />
        </div>
      ) : trace ? (
        <>
          {/* Summary strip */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase tracking-widest text-white/40">Workflow Status</div>
              <div className="mt-1.5"><StatusPill status={trace.status} /></div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase tracking-widest text-white/40">Total Duration</div>
              <div className="mt-1 text-base font-semibold"><MetricValue value={trace.duration_ms} format="ms" /></div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase tracking-widest text-white/40">Agent Executions</div>
              <div className="mt-1 font-mono text-base font-semibold">{trace.executions.length}</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase tracking-widest text-white/40">Spans Captured</div>
              <div className="mt-1 font-mono text-base font-semibold">{trace.spans.length}</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase tracking-widest text-white/40">Prompt Inspection</div>
              <div className="mt-1 font-mono text-xs text-white/70 flex items-center gap-1">
                <Lock className="w-3 h-3 text-white/40" />
                {trace.prompts_included ? "Redacted Preview Active" : "Hidden by Default"}
              </div>
            </div>
          </div>

          {/* Interactive Waterfall Timeline */}
          <div className="rounded-md border border-white/10 bg-[#141416] overflow-hidden">
            <div className="px-4 py-2.5 border-b border-white/10 bg-white/[0.02] flex items-center justify-between">
              <span className="font-mono text-[0.65rem] uppercase tracking-widest text-white/60">
                Execution Waterfall Timeline (Scale: 0ms → {trace.duration_ms.toFixed(1)}ms)
              </span>
              <span className="font-mono text-[0.6rem] text-white/40">
                Click any agent/retry row to inspect details below
              </span>
            </div>

            <div className="divide-y divide-white/[0.05] max-h-[380px] overflow-y-auto">
              {trace.spans.map((sp) => {
                const depth = spanDepth(sp);
                const leftPct = Math.min(98, Math.max(0, (sp.start_offset_ms / totalDurMs) * 100));
                const widthPct = Math.max(1.2, Math.min(100 - leftPct, (sp.duration_ms / totalDurMs) * 100));
                const isAgentSelect = sp.span_type === "agent" || sp.span_type === "retry";
                const targetExecId = isAgentSelect ? sp.span_id : sp.parent_span_id;
                const isSelected = targetExecId && targetExecId === selectedExecId && isAgentSelect;

                return (
                  <div
                    key={sp.span_id}
                    onClick={() => targetExecId && sp.span_type !== "workflow" && setSelectedExecId(targetExecId)}
                    className={cn(
                      "grid grid-cols-12 items-center px-4 py-2 text-xs transition-colors",
                      sp.span_type !== "workflow" && "cursor-pointer hover:bg-white/[0.03]",
                      isSelected && "bg-orange-500/[0.08] border-l-2 border-l-orange-500"
                    )}
                  >
                    <div className="col-span-5 flex items-center gap-2 pr-3 truncate" style={{ paddingLeft: `${depth * 18}px` }}>
                      <span className="font-mono text-[0.6rem] uppercase px-1.5 py-0.5 rounded bg-white/5 text-white/50 shrink-0">
                        {sp.span_type}
                      </span>
                      <span className="font-mono truncate text-white/85" title={sp.name}>{sp.name}</span>
                      {sp.is_parallel && (
                        <span className="font-mono text-[0.55rem] px-1 rounded border border-sky-500/30 text-sky-400 shrink-0">
                          PARALLEL
                        </span>
                      )}
                    </div>

                    <div className="col-span-5 relative h-5 bg-black/35 rounded border border-white/[0.05] overflow-hidden">
                      <div
                        className={cn(
                          "absolute top-1 bottom-1 rounded-sm",
                          sp.status === "failed" || sp.status === "rejected"
                            ? "bg-red-500/85"
                            : SPAN_BAR_COLOR[sp.span_type] || "bg-orange-500/80"
                        )}
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      />
                    </div>

                    <div className="col-span-2 flex items-center justify-end gap-2 pl-2">
                      <MetricValue value={sp.duration_ms} format="ms" className="text-[0.65rem] text-white/60" />
                      <StatusPill status={sp.status} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Selected Agent Execution Detail Inspector */}
          {selectedExec && (
            <div className="rounded-md border border-white/10 bg-[#141416] overflow-hidden">
              <div className="px-4 py-3 border-b border-white/10 bg-white/[0.02] flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <Cpu className="w-4 h-4 text-orange-400" />
                  <span className="font-mono text-sm font-semibold text-white">{selectedExec.agent_id}</span>
                  <span className="font-mono text-xs text-white/45">v{selectedExec.agent_version}</span>
                  <span className="font-mono text-xs text-white/45">attempt #{selectedExec.attempt}</span>
                  <StatusPill status={selectedExec.status} />
                </div>
                <span className="font-mono text-[0.65rem] text-white/40">exec: {selectedExec.execution_id}</span>
              </div>

              {/* Inspector Tabs */}
              <div className="px-4 border-b border-white/10 flex items-center gap-1 overflow-x-auto bg-[#0e0e0f]">
                {[
                  { id: "execution", label: "Execution & Budget" },
                  { id: "llm", label: `LLM Calls (${selectedExec.llm_calls.length})` },
                  { id: "tools", label: `Tool Calls (${selectedExec.tool_calls.length})` },
                  { id: "validation", label: "Validation" },
                  { id: "state", label: "State Changes" },
                  { id: "evidence", label: `Evidence & Claims (${selectedExec.claims.length})` },
                  { id: "artifacts", label: `Artifacts (${selectedExec.output_artifacts.length})` },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    onClick={() => setActiveTab(tab.id as InspectorTab)}
                    className={cn(
                      "px-3 py-2 text-xs font-mono border-b-2 transition-colors whitespace-nowrap",
                      activeTab === tab.id
                        ? "border-orange-500 text-orange-400"
                        : "border-transparent text-white/50 hover:text-white"
                    )}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>

              <div className="p-4 text-xs">
                {activeTab === "execution" && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 font-mono">
                      <div className="p-2.5 rounded border border-white/5 bg-[#0e0e0f]">
                        <div className="text-[0.6rem] text-white/40 uppercase">Parent Execution</div>
                        <div className="mt-1 text-white/80">{selectedExec.parent_execution_id || "Root"}</div>
                      </div>
                      <div className="p-2.5 rounded border border-white/5 bg-[#0e0e0f]">
                        <div className="text-[0.6rem] text-white/40 uppercase">Failure Category</div>
                        <div className="mt-1 text-white/80">{selectedExec.failure_category || "None"}</div>
                      </div>
                      <div className="p-2.5 rounded border border-white/5 bg-[#0e0e0f]">
                        <div className="text-[0.6rem] text-white/40 uppercase">Started / Completed</div>
                        <div className="mt-1 text-white/80">
                          {selectedExec.started_at ? new Date(selectedExec.started_at).toLocaleTimeString() : "—"}
                        </div>
                      </div>
                      <div className="p-2.5 rounded border border-white/5 bg-[#0e0e0f]">
                        <div className="text-[0.6rem] text-white/40 uppercase">Duration</div>
                        <div className="mt-1"><MetricValue value={selectedExec.duration_seconds} format="seconds" /></div>
                      </div>
                    </div>

                    {selectedExec.error_message && (
                      <div className="p-3 rounded border border-red-500/30 bg-red-500/10 font-mono text-red-300 whitespace-pre-wrap">
                        {selectedExec.error_message}
                      </div>
                    )}

                    {selectedExec.recovery_outcome && (
                      <div className="p-3 rounded border border-amber-500/30 bg-amber-500/10 font-mono text-amber-200">
                        <div className="text-[0.65rem] uppercase text-amber-400 mb-1">SelfHealer Recovery Telemetry</div>
                        <pre className="whitespace-pre-wrap text-[0.7rem]">{JSON.stringify(selectedExec.recovery_outcome, null, 2)}</pre>
                      </div>
                    )}

                    <div>
                      <div className="font-mono text-[0.65rem] uppercase text-white/45 mb-1.5">Budget Usage</div>
                      <pre className="p-3 rounded border border-white/10 bg-[#0e0e0f] font-mono text-[0.7rem] overflow-auto">
                        {JSON.stringify(selectedExec.budget_usage, null, 2)}
                      </pre>
                    </div>
                  </div>
                )}

                {activeTab === "llm" && (
                  selectedExec.llm_calls.length === 0 ? (
                    <div className="py-8 text-center font-mono text-white/40">No LLM calls recorded during this execution.</div>
                  ) : (
                    <div className="space-y-3">
                      {selectedExec.llm_calls.map((lc) => (
                        <div key={lc.call_id} className="p-3 rounded border border-white/10 bg-[#0e0e0f] space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                            <div className="flex items-center gap-2">
                              <span className="text-orange-400">{lc.provider || "unknown"}</span>
                              <span className="text-white/80">{lc.model || "unknown"}</span>
                              <span className="text-white/40">({lc.prompt_version || "v1"})</span>
                              <StatusPill status={lc.status} />
                            </div>
                            <div className="flex items-center gap-4 text-white/60">
                              <span>{lc.total_tokens || 0} tok ({lc.prompt_tokens || 0} in / {lc.completion_tokens || 0} out)</span>
                              <MetricValue value={lc.duration_ms} format="ms" />
                              <MetricValue value={lc.cost_usd} format="usd" />
                            </div>
                          </div>
                          {lc.error && <div className="font-mono text-red-400">{lc.error}</div>}
                          {lc.prompt_preview && (
                            <div className="p-2 rounded bg-black/50 border border-white/5 font-mono text-[0.65rem] text-white/70">
                              <div className="text-white/35 uppercase mb-0.5">Redacted Prompt Preview</div>
                              {lc.prompt_preview}
                            </div>
                          )}
                          {lc.response_preview && (
                            <div className="p-2 rounded bg-black/50 border border-white/5 font-mono text-[0.65rem] text-emerald-300/80">
                              <div className="text-white/35 uppercase mb-0.5">Redacted Response Preview</div>
                              {lc.response_preview}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )
                )}

                {activeTab === "tools" && (
                  selectedExec.tool_calls.length === 0 ? (
                    <div className="py-8 text-center font-mono text-white/40">No Tool Gateway invocations recorded.</div>
                  ) : (
                    <div className="space-y-2.5">
                      {selectedExec.tool_calls.map((tc) => (
                        <div key={tc.tool_call_id} className="p-3 rounded border border-white/10 bg-[#0e0e0f] space-y-1.5">
                          <div className="flex items-center justify-between font-mono">
                            <div className="flex items-center gap-2">
                              <Wrench className="w-3.5 h-3.5 text-emerald-400" />
                              <span className="text-white font-semibold">{tc.tool_name}</span>
                              <span className="text-white/35">{tc.tool_call_id}</span>
                            </div>
                            <div className="flex items-center gap-3">
                              <MetricValue value={tc.duration_ms} format="ms" />
                              <StatusPill status={tc.status} />
                            </div>
                          </div>
                          {tc.sanitized_args && (
                            <pre className="p-2 rounded bg-black/40 font-mono text-[0.65rem] text-white/65 overflow-auto">
                              Args (redacted): {JSON.stringify(tc.sanitized_args, null, 2)}
                            </pre>
                          )}
                          {tc.result_summary && <div className="font-mono text-[0.65rem] text-white/60">Result: {tc.result_summary}</div>}
                          {tc.error && <div className="font-mono text-[0.65rem] text-red-400">Error: {tc.error}</div>}
                        </div>
                      ))}
                    </div>
                  )
                )}

                {activeTab === "validation" && (
                  <pre className="p-3 rounded border border-white/10 bg-[#0e0e0f] font-mono text-[0.7rem] overflow-auto">
                    {JSON.stringify(selectedExec.validation_result || { message: "No validation details stored." }, null, 2)}
                  </pre>
                )}

                {activeTab === "state" && (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2 font-mono text-white/60">
                      <Layers className="w-3.5 h-3.5" /> State Transition Mutations
                    </div>
                    <pre className="p-3 rounded border border-white/10 bg-[#0e0e0f] font-mono text-[0.7rem] overflow-auto">
                      {JSON.stringify(selectedExec.state_mutations, null, 2)}
                    </pre>
                  </div>
                )}

                {activeTab === "evidence" && (
                  <div className="space-y-4">
                    <div>
                      <div className="font-mono text-[0.65rem] uppercase text-white/50 mb-2 flex items-center gap-1.5">
                        <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" /> Claims ({selectedExec.claims.length})
                      </div>
                      {selectedExec.claims.length === 0 ? (
                        <div className="font-mono text-white/40">No claims recorded for this execution.</div>
                      ) : (
                        <div className="space-y-2">
                          {selectedExec.claims.map((c) => (
                            <div key={c.claim_id} className="p-2.5 rounded border border-white/10 bg-[#0e0e0f] flex items-start justify-between gap-3">
                              <div>
                                <div className="text-white/90">{c.statement}</div>
                                <div className="font-mono text-[0.65rem] text-white/45 mt-1">
                                  Type: {c.claim_type} · Refs: {c.evidence_refs.join(", ") || "None"}
                                </div>
                              </div>
                              <StatusPill status={c.verification_status} />
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <div>
                      <div className="font-mono text-[0.65rem] uppercase text-white/50 mb-2">Evidence Records ({selectedExec.evidence.length})</div>
                      <div className="space-y-1.5">
                        {selectedExec.evidence.map((ev) => (
                          <div key={ev.evidence_id} className="p-2 rounded border border-white/5 bg-[#0e0e0f] font-mono text-[0.65rem] flex items-center justify-between">
                            <span>{ev.evidence_id} · {ev.evidence_type} ({ev.source_identifier})</span>
                            <StatusPill status={ev.verification_status} />
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {activeTab === "artifacts" && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <div className="font-mono text-[0.65rem] uppercase text-white/50 mb-2 flex items-center gap-1.5">
                        <FileCode className="w-3.5 h-3.5" /> Input Artifacts
                      </div>
                      <pre className="p-3 rounded border border-white/10 bg-[#0e0e0f] font-mono text-[0.7rem] overflow-auto">
                        {JSON.stringify(selectedExec.input_artifacts, null, 2)}
                      </pre>
                    </div>
                    <div>
                      <div className="font-mono text-[0.65rem] uppercase text-white/50 mb-2 flex items-center gap-1.5">
                        <FileCode className="w-3.5 h-3.5 text-orange-400" /> Output Artifacts
                      </div>
                      <pre className="p-3 rounded border border-white/10 bg-[#0e0e0f] font-mono text-[0.7rem] overflow-auto">
                        {JSON.stringify(selectedExec.output_artifacts, null, 2)}
                      </pre>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      ) : null}
    </ObsShell>
  );
}
