"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import { CheckSquare, Play, AlertTriangle, Loader2 } from "lucide-react";
import { EvaluationAnalyticsResponse, obsApi, TimeRange } from "@/lib/observability-api";
import { ObsShell, StatusPill } from "@/components/observability/ObsShell";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

export default function EvaluationsObservabilityPage() {
  const [timeRange, setTimeRange] = useState<TimeRange>("30d");
  const [data, setData] = useState<EvaluationAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [runningSuite, setRunningSuite] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await obsApi.getEvaluations({ time_range: timeRange });
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [timeRange]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRunCurated = async () => {
    setRunningSuite(true);
    try {
      await obsApi.runCuratedEvalSuite(`Curated Suite @ ${new Date().toLocaleTimeString()}`);
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunningSuite(false);
    }
  };

  return (
    <ObsShell
      title="Evaluation & Regression Observability"
      subtitle="Phase 3 Evaluation Engine runs, case-level results, baselines, regressions, and quality gate verdicts"
      timeRange={timeRange}
      onTimeRangeChange={setTimeRange}
      onRefresh={loadData}
      refreshing={loading}
      actions={
        <Button size="sm" onClick={handleRunCurated} disabled={runningSuite}>
          {runningSuite ? <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Play className="w-3.5 h-3.5 mr-1.5" />}
          Run Curated Suite
        </Button>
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
          {data.trend.length > 0 && (
            <div className="rounded-md border border-white/10 bg-[#141416] p-4">
              <div className="font-mono text-[0.65rem] uppercase tracking-widest text-white/55 mb-3">
                Evaluation Score Trend (0.0 - 1.0 · {timeRange})
              </div>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                    <XAxis dataKey="run_name" tick={{ fill: "#9ca3af", fontSize: 10 }} />
                    <YAxis domain={[0, 1]} tick={{ fill: "#9ca3af", fontSize: 10 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0e0e0f", borderColor: "rgba(255,255,255,0.12)", fontSize: 12 }} />
                    <Line type="monotone" dataKey="overall_score" name="Overall Score" stroke="#f97316" strokeWidth={2} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="pass_rate" name="Pass Rate" stroke="#22c55e" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Quality Gate Decisions */}
          {data.quality_gate_results.length > 0 && (
            <div className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-2">
              <div className="font-mono text-[0.65rem] uppercase tracking-widest text-white/55">Recent Quality Gate Verdicts</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {data.quality_gate_results.slice(0, 6).map((g) => (
                  <div key={g.id} className="p-3 rounded border border-white/10 bg-[#0e0e0f] flex items-start justify-between gap-3 text-xs font-mono">
                    <div>
                      <div className="text-white font-semibold">{g.gate_id}</div>
                      <div className="text-[0.65rem] text-white/45">Run: {g.run_id}</div>
                      {g.violations.length > 0 && (
                        <div className="text-red-400 text-[0.65rem] mt-1">{g.violations.join("; ")}</div>
                      )}
                    </div>
                    <StatusPill status={g.decision} />
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Evaluation Runs */}
          {data.runs.length === 0 ? (
            <EmptyState
              icon={CheckSquare}
              title="No Persisted Evaluation Runs"
              description="Click 'Run Curated Suite' above to execute and record the Phase 3 benchmark suite."
            />
          ) : (
            <div className="space-y-3">
              {data.runs.map((run) => (
                <div key={run.id} className="rounded-md border border-white/10 bg-[#141416] p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="font-mono text-sm font-semibold text-white">{run.run_name}</div>
                      <div className="font-mono text-[0.65rem] text-white/45">
                        {run.id} · {run.created_at ? new Date(run.created_at).toLocaleString() : ""}
                      </div>
                    </div>
                    <div className="flex items-center gap-3 font-mono text-xs">
                      <span>Score: <strong className="text-orange-400">{(run.overall_score * 100).toFixed(1)}%</strong></span>
                      <span className="text-emerald-400">{run.passed_cases} passed</span>
                      <span className="text-red-400">{run.failed_cases} failed</span>
                      <StatusPill status={run.status} />
                    </div>
                  </div>

                  {run.cases.length > 0 && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2 pt-2 border-t border-white/[0.06]">
                      {run.cases.map((cs) => (
                        <div key={cs.id} className="p-2.5 rounded border border-white/5 bg-[#0e0e0f] text-xs font-mono flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="text-white/90 truncate">{cs.case_id}</div>
                            {cs.failure_reason && (
                              <div className="text-[0.65rem] text-red-400 mt-0.5">{cs.failure_reason}</div>
                            )}
                            {cs.workflow_id && (
                              <Link href={`/observability/traces/${encodeURIComponent(cs.workflow_id)}`} className="text-[0.65rem] text-orange-400 hover:underline">
                                View Trace: {cs.workflow_id}
                              </Link>
                            )}
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <span className="text-white/50">{(cs.overall_score * 100).toFixed(0)}%</span>
                            <StatusPill status={cs.status} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </ObsShell>
  );
}
