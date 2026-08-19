"use client";

import { useEffect, useState } from "react";
import {
  GitBranch, Play, RefreshCw, AlertTriangle, CheckCircle2,
  Loader2, XCircle, Cpu, Zap, Activity
} from "lucide-react";
import { api, PipelineStatus } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { useEventStore } from "@/lib/stores/useEventStore";
import React from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { cn } from "@/lib/utils";

const STAGE_LABEL: Record<string, string> = {
  planner:         "Planner",
  analyst:         "Analyst",
  cleaner:         "Cleaner",
  feature_engineer:"Feature Engineer",
  model_selector:  "Model Selector",
  trainer:         "Trainer",
  evaluator:       "Evaluator",
  reviewer_pre:    "Reviewer (Pre)",
  deployer:        "Deployer",
  reviewer_post:   "Reviewer (Post)",
  monitor:         "Monitor",
};

const STATUS_COLOR: Record<string, { color: string; border: string; bg: string }> = {
  pending:  { color: "text-white/40",    border: "border-white/10",      bg: "bg-transparent" },
  running:  { color: "text-orange-500",  border: "border-orange-500/30", bg: "bg-orange-500/10" },
  done:     { color: "text-emerald-500", border: "border-emerald-500/30",bg: "bg-emerald-500/10" },
  failed:   { color: "text-red-500",     border: "border-red-500/30",    bg: "bg-red-500/10" },
  healing:  { color: "text-purple-500",  border: "border-purple-500/30", bg: "bg-purple-500/10" },
  blocked:  { color: "text-amber-500",   border: "border-amber-500/30",  bg: "bg-amber-500/10" },
  skipped:  { color: "text-white/20",    border: "border-white/5",       bg: "bg-transparent" },
};

function StatusIcon({ status }: { status: string }) {
  if (status === "running")  return <Loader2  className="w-3.5 h-3.5 animate-spin text-orange-500" />;
  if (status === "done")     return <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />;
  if (status === "failed")   return <XCircle  className="w-3.5 h-3.5 text-red-500" />;
  if (status === "healing")  return <RefreshCw className="w-3.5 h-3.5 animate-spin text-purple-500" />;
  if (status === "blocked")  return <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />;
  return <div className="w-1.5 h-1.5 rounded-full bg-white/20" />;
}

export default function WorkflowsPage() {
  const { isTeamLead } = useAuth();
  const { subscribe } = useEventStore();
  const [projectId, setProjectId] = useState("");
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [overriding, setOverriding] = useState(false);
  const [overrideJustification, setOverrideJustification] = useState("");
  const [expandedStage, setExpandedStage] = useState<string | null>(null);
  const [dataEngineCtx, setDataEngineCtx] = useState<{
    engine?: string; mode?: string;
    estimated_memory_mb?: number; partition_count?: number;
    reason?: string; sampling_required?: boolean;
  } | null>(null);
  const [memoryWarning, setMemoryWarning] = useState(false);

  const loadStatus = async () => {
    if (!projectId) return;
    setLoading(true);
    try {
      const s = await api.getPipelineStatus(projectId);
      setStatus(s);
    } catch { /* ignore */ }
    finally { setLoading(false); }
  };

  const startPipeline = async () => {
    if (!projectId) return;
    setStarting(true);
    try {
      await api.startPipeline(projectId);
      setTimeout(loadStatus, 1000);
    } catch (e) { alert(String(e)); }
    finally { setStarting(false); }
  };

  const overrideBlock = async () => {
    if (!overrideJustification.trim()) return;
    setOverriding(true);
    try {
      await api.overrideReviewer(projectId, overrideJustification);
      setOverrideJustification("");
      setTimeout(loadStatus, 1500);
    } catch (e) { alert(String(e)); }
    finally { setOverriding(false); }
  };

  useEffect(() => {
    if (!status) return;
    const isRunning = ["running", "retraining"].includes(status.overall_status);
    if (!isRunning) return;
    const interval = setInterval(loadStatus, 3000);
    return () => clearInterval(interval);
  }, [status, projectId]);

  useEffect(() => {
    const unsubEngine = subscribe("data_engine.selected", (ev) => {
      const p = ev.payload as Record<string, unknown>;
      if (!projectId || p.project_id === projectId || ev.project_id === projectId) {
        setDataEngineCtx({
          engine: p.engine as string, mode: p.mode as string,
          estimated_memory_mb: p.estimated_memory_mb as number,
          partition_count: p.partition_count as number,
          reason: p.reason as string, sampling_required: p.sampling_required as boolean,
        });
      }
    });
    const unsubMemWarn = subscribe("data_engine.memory_warning", (ev) => {
      if (!projectId || ev.project_id === projectId) setMemoryWarning(true);
    });
    const unsubSwitch = subscribe("data_engine.switched", (ev) => {
      const p = ev.payload as Record<string, unknown>;
      if (!projectId || ev.project_id === projectId) {
        setDataEngineCtx(prev => ({ ...prev, engine: p.engine as string, mode: p.mode as string, reason: p.reason as string }));
      }
    });
    return () => { unsubEngine(); unsubMemWarn(); unsubSwitch(); };
  }, [subscribe, projectId]);

  useEffect(() => {
    const unsub = subscribe("workflow.started", (ev) => {
      if (!projectId || ev.project_id === projectId) {
        setDataEngineCtx(null);
        setMemoryWarning(false);
      }
    });
    return unsub;
  }, [subscribe, projectId]);

  const completedCount = status?.stages.filter(s => s.status === "done").length ?? 0;
  const total = status?.stages.length ?? 0;
  const progress = total ? (completedCount / total) * 100 : 0;

  return (
    <div className="flex flex-col h-full">
      {/* Page header */}
      <div className="px-8 py-5 flex items-start justify-between shrink-0 border-b border-white/10">
        <div>
          <h1 className="text-xl font-semibold text-white/90">Workflows</h1>
          <p className="text-xs mt-0.5 text-white/50">Run and monitor the ML Orchestration pipeline</p>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6 space-y-6 max-w-7xl w-full">
        {/* Controls */}
        <Card>
          <CardContent className="p-4 flex flex-col sm:flex-row gap-3 items-center bg-white/[0.02]">
            <input
              placeholder="Enter Project ID..."
              value={projectId}
              onChange={e => setProjectId(e.target.value)}
              className="flex-1 min-w-[200px] w-full px-3 py-2 rounded-md text-sm outline-none bg-[#0e0e0f] border border-white/10 text-white focus:border-orange-500/50 transition-colors"
            />
            <div className="flex gap-2 w-full sm:w-auto">
              <Button
                variant="outline"
                onClick={loadStatus}
                disabled={!projectId || loading}
                className="w-full sm:w-auto"
              >
                {loading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <RefreshCw className="w-4 h-4 mr-2" />}
                Refresh
              </Button>
              <Button
                onClick={startPipeline}
                disabled={!projectId || starting}
                className="w-full sm:w-auto"
              >
                {starting ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Play className="w-4 h-4 mr-2" />}
                Start Pipeline
              </Button>
            </div>
          </CardContent>
        </Card>

        {status && (
          <>
            {/* Status bar */}
            <Card className={cn(
              "border-t-2",
              status.overall_status === "completed" ? "border-t-emerald-500" :
              status.overall_status === "failed" ? "border-t-red-500" : "border-t-orange-500"
            )}>
              <CardContent className="p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    {(status.overall_status === "running" || status.overall_status === "retraining") && (
                      <div className="w-2 h-2 rounded-full bg-orange-500 pulse-dot" />
                    )}
                    <span className="text-sm font-semibold capitalize text-white/90">
                      {status.overall_status}
                    </span>
                    {status.current_stage && (
                      <span className="text-xs font-mono text-white/50 flex items-center gap-1.5">
                        <Activity className="w-3 h-3 text-orange-400" />
                        {STAGE_LABEL[status.current_stage] ?? status.current_stage}
                      </span>
                    )}
                  </div>
                  <Badge variant="outline" className="font-mono">
                    {completedCount} / {total}
                  </Badge>
                </div>

                <div className="h-1.5 rounded-full overflow-hidden bg-white/10">
                  <div
                    className={cn(
                      "h-full rounded-full transition-all duration-500",
                      status.overall_status === "failed" ? "bg-red-500" :
                      status.overall_status === "completed" ? "bg-emerald-500" : "bg-orange-500"
                    )}
                    style={{ width: `${progress}%` }}
                  />
                </div>

                {/* Data engine context */}
                {dataEngineCtx?.engine && (
                  <div className="flex flex-wrap items-center gap-2 pt-2">
                    <Badge variant="outline" className="text-orange-500 border-orange-500/20 bg-orange-500/10">
                      <Cpu className="w-3 h-3 mr-1.5" />
                      {dataEngineCtx.engine} · {dataEngineCtx.mode}
                    </Badge>
                    {dataEngineCtx.estimated_memory_mb != null && (
                      <Badge variant="secondary" className="font-mono font-normal">
                        ~{dataEngineCtx.estimated_memory_mb.toFixed(0)} MB
                      </Badge>
                    )}
                    {dataEngineCtx.partition_count != null && (
                      <Badge variant="secondary" className="font-mono font-normal">
                        {dataEngineCtx.partition_count} partitions
                      </Badge>
                    )}
                    {dataEngineCtx.sampling_required && (
                      <Badge variant="outline" className="text-amber-500 border-amber-500/30 bg-amber-500/10">
                        Sampling active
                      </Badge>
                    )}
                    {memoryWarning && (
                      <Badge variant="outline" className="text-red-500 border-red-500/30 bg-red-500/10">
                        <AlertTriangle className="w-3 h-3 mr-1" /> Memory warning
                      </Badge>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Override panel */}
            {status.overall_status === "blocked" && isTeamLead && (
              <Card className="border-amber-500/30 bg-amber-500/5">
                <CardContent className="p-5 space-y-4">
                  <div className="flex items-center gap-2">
                    <AlertTriangle className="w-5 h-5 text-amber-500" />
                    <h3 className="text-sm font-semibold text-amber-500">
                      Pipeline Blocked by Reviewer Agent
                    </h3>
                  </div>
                  {status.stages.find(s => s.status === "blocked") && (
                    <p className="text-sm text-white/70">
                      Reason: {status.stages.find(s => s.status === "blocked")?.reviewer_reason}
                    </p>
                  )}
                  <div className="flex gap-3">
                    <input
                      placeholder="Override justification (required)..."
                      value={overrideJustification}
                      onChange={e => setOverrideJustification(e.target.value)}
                      className="flex-1 px-3 py-2 rounded-md text-sm outline-none bg-black/50 border border-amber-500/30 text-white focus:border-amber-500 transition-colors"
                    />
                    <Button
                      onClick={overrideBlock}
                      disabled={overriding || !overrideJustification.trim()}
                      className="bg-amber-500/20 text-amber-500 hover:bg-amber-500/30 border border-amber-500/50"
                    >
                      {overriding ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Zap className="w-4 h-4 mr-2" />}
                      Override
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Stage tracker */}
            <Card>
              <CardHeader className="py-3 px-4 border-b border-white/10 bg-white/[0.02]">
                <CardTitle className="text-[0.65rem] font-mono uppercase tracking-widest text-white/50 flex items-center gap-2">
                  <GitBranch className="w-3.5 h-3.5" /> Stage Activity Log
                </CardTitle>
              </CardHeader>
              <div className="divide-y divide-white/5">
                {status.stages.map((stage, i) => {
                  const sc = STATUS_COLOR[stage.status] ?? STATUS_COLOR.pending;
                  const isExpanded = expandedStage === stage.agent_name;
                  const hasDetails = stage.output || stage.error || stage.logs || stage.reviewer_reason;
                  
                  return (
                    <div
                      key={stage.agent_name}
                      className={cn("group transition-colors", hasDetails && "cursor-pointer")}
                      onClick={() => hasDetails && setExpandedStage(isExpanded ? null : stage.agent_name)}
                    >
                      <div className="flex items-center gap-4 px-4 py-3 hover:bg-white/[0.02]">
                        <span className="font-mono text-[0.65rem] w-6 text-center text-white/30 shrink-0">
                          {String(i + 1).padStart(2, "0")}
                        </span>

                        <div className="shrink-0 flex items-center justify-center w-6">
                          <StatusIcon status={stage.status} />
                        </div>

                        <span className={cn(
                          "font-mono text-xs flex-1",
                          stage.status === "pending" ? "text-white/30" : "text-white/70 group-hover:text-white/90 transition-colors"
                        )}>
                          {STAGE_LABEL[stage.agent_name] ?? stage.agent_name}
                        </span>

                        <span className={cn("font-mono text-[0.65rem] uppercase px-2 py-0.5 rounded border", sc.color, sc.border, sc.bg)}>
                          {stage.status}
                        </span>

                        {stage.duration_seconds != null && (
                          <span className="font-mono text-[0.65rem] text-white/40 shrink-0 min-w-[3rem] text-right">
                            {stage.duration_seconds.toFixed(1)}s
                          </span>
                        )}
                      </div>

                      {isExpanded && hasDetails && (
                        <div className="px-14 pb-4 pt-1 space-y-3 bg-black/20 border-t border-white/5">
                          {stage.error && (
                            <div className="p-3 rounded-md text-[0.65rem] font-mono whitespace-pre-wrap bg-red-500/10 border border-red-500/20 text-red-400">
                              {stage.error}
                            </div>
                          )}
                          {stage.reviewer_reason && (
                            <div className="p-3 rounded-md text-[0.65rem] font-mono bg-amber-500/10 border border-amber-500/20 text-amber-500">
                              Reviewer Note: {stage.reviewer_reason}
                            </div>
                          )}
                          {stage.output && Object.keys(stage.output).length > 0 && (
                            <pre className="text-[0.65rem] font-mono whitespace-pre-wrap overflow-auto max-h-64 p-3 rounded-md bg-[#0e0e0f] border border-white/10 text-emerald-500/80">
                              {JSON.stringify(stage.output, null, 2)}
                            </pre>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </Card>
          </>
        )}

        {!status && !loading && projectId && (
          <EmptyState
            icon={GitBranch}
            title="Ready to track workflow"
            description="Enter a Project ID and click Refresh to view pipeline status."
          />
        )}
        
        {!projectId && (
           <EmptyState
             icon={Activity}
             title="Workflow Monitoring"
             description="Enter a Project ID above to monitor pipeline execution or trigger a run."
           />
        )}
      </div>
    </div>
  );
}
