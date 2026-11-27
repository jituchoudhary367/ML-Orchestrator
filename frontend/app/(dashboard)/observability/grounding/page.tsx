"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ShieldCheck, AlertTriangle } from "lucide-react";
import { api, Project } from "@/lib/api";
import { GroundingAnalyticsResponse, obsApi, TimeRange } from "@/lib/observability-api";
import { ObsShell, MetricValue, StatusPill } from "@/components/observability/ObsShell";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export default function GroundingObservabilityPage() {
  const [timeRange, setTimeRange] = useState<TimeRange>("7d");
  const [projectId, setProjectId] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [data, setData] = useState<GroundingAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await obsApi.getGrounding({
        time_range: timeRange,
        project_id: projectId || undefined,
        verification_status: statusFilter !== "all" ? statusFilter : undefined,
      });
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [timeRange, projectId, statusFilter]);

  useEffect(() => {
    api.listProjects({ limit: 100 }).then((r) => setProjects(r.projects || [])).catch(() => {});
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <ObsShell
      title="Grounding & Faithfulness Observability"
      subtitle="Distinguishes citation coverage from deterministic claim verification and provenance integrity"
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
          {/* Summary KPI Strip */}
          <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Evidence Coverage</div>
              <div className="text-lg font-semibold mt-1"><MetricValue value={data.summary.evidence_coverage_rate} format="percent" /></div>
              <div className="font-mono text-[0.6rem] text-white/35">Has citation refs (not proof)</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Claim Faithfulness</div>
              <div className="text-lg font-semibold text-emerald-400 mt-1"><MetricValue value={data.summary.claim_verification_rate} format="percent" /></div>
              <div className="font-mono text-[0.6rem] text-white/35">Deterministically verified</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Verified / Total</div>
              <div className="font-mono text-lg font-semibold mt-1">{data.summary.verified_claims} / {data.summary.total_claims}</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Unverified</div>
              <div className="font-mono text-lg font-semibold text-amber-400 mt-1">{data.summary.unverified_claims}</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Contradicted</div>
              <div className="font-mono text-lg font-semibold text-red-400 mt-1">{data.summary.contradicted_claims}</div>
            </div>
            <div className="p-3 rounded border border-white/10 bg-[#141416]">
              <div className="font-mono text-[0.6rem] uppercase text-white/40">Provenance Edges</div>
              <div className="font-mono text-lg font-semibold mt-1">{data.summary.provenance_edges_count}</div>
              <div className="font-mono text-[0.6rem] text-white/35">{data.summary.total_evidence_records} evidence records</div>
            </div>
          </div>

          {/* Agent Breakdown */}
          {data.agent_breakdown.length > 0 && (
            <div className="rounded-md border border-white/10 bg-[#141416] overflow-hidden">
              <div className="px-4 py-2.5 border-b border-white/10 font-mono text-[0.65rem] uppercase tracking-widest text-white/55">
                Agent-Wise Grounding Breakdown
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Agent</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Total Claims</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Coverage Rate</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Verification Rate</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Unverified</TableHead>
                    <TableHead className="font-mono text-[0.65rem] uppercase">Contradicted</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.agent_breakdown.map((ab) => (
                    <TableRow key={ab.agent_id} className="text-xs font-mono">
                      <TableCell className="text-white font-semibold">{ab.agent_id}</TableCell>
                      <TableCell>{ab.total}</TableCell>
                      <TableCell><MetricValue value={ab.coverage_rate} format="percent" /></TableCell>
                      <TableCell><MetricValue value={ab.verification_rate} format="percent" className="text-emerald-400" /></TableCell>
                      <TableCell className="text-amber-400">{ab.unverified}</TableCell>
                      <TableCell className={ab.contradicted > 0 ? "text-red-400 font-semibold" : ""}>{ab.contradicted}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          {/* Claims Inspector */}
          <div className="flex items-center gap-2 text-xs font-mono">
            <span className="text-white/50">Filter Claim Status:</span>
            {["all", "verified", "partially_verified", "unverified", "contradicted"].map((st) => (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`px-2 py-0.5 rounded border text-[0.65rem] uppercase ${
                  statusFilter === st ? "border-orange-500/40 bg-orange-500/15 text-orange-400" : "border-white/10 bg-[#141416] text-white/50"
                }`}
              >
                {st.replace(/_/g, " ")}
              </button>
            ))}
          </div>

          {data.claims.items.length === 0 ? (
            <EmptyState
              icon={ShieldCheck}
              title="No Claims Recorded"
              description="Claims registered via the Evidence & Provenance system appear here for inspection."
            />
          ) : (
            <div className="space-y-2.5">
              {data.claims.items.map((cl) => (
                <div key={cl.claim_id} className="p-3.5 rounded-md border border-white/10 bg-[#141416] space-y-2">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-sm text-white/90">{cl.statement}</div>
                      <div className="font-mono text-[0.65rem] text-white/45 mt-1 flex flex-wrap gap-3">
                        <span>Agent: {cl.agent_id}</span>
                        <span>Type: {cl.claim_type}</span>
                        <Link href={`/observability/traces/${encodeURIComponent(cl.workflow_id)}`} className="text-orange-400 hover:underline">
                          Trace: {cl.workflow_id}
                        </Link>
                      </div>
                    </div>
                    <StatusPill status={cl.verification_status} />
                  </div>

                  {cl.resolved_evidence.length > 0 && (
                    <div className="pt-2 border-t border-white/[0.06] flex flex-wrap gap-2 font-mono text-[0.65rem]">
                      {cl.resolved_evidence.map((ev) => (
                        <span key={ev.evidence_id} className="px-2 py-0.5 rounded bg-[#0e0e0f] border border-white/10 text-white/70">
                          {ev.evidence_type}: {ev.source_identifier}
                          {ev.sha256_hash ? ` · sha256:${ev.sha256_hash.slice(0, 8)}` : ""}
                        </span>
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
