"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, StageStatus } from "@/lib/api";
import { useWorkflowStore } from "@/lib/stores/useWorkflowStore";
import {
  ChevronLeft, CheckCircle2, XCircle, Loader2, Clock,
  RefreshCw, ChevronDown, ChevronRight, BarChart3, Eye, AlertTriangle,
  Play, Activity
} from "lucide-react";
import { formatDuration, cn } from "@/lib/utils";
import React from "react";

import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

const STATUS_CONFIG: Record<string, {
  icon: React.ReactNode;
  colorClass: string;
  borderClass: string;
  bgClass: string;
  label: string;
}> = {
  pending:  {
    icon: <Clock className="w-3.5 h-3.5" />,
    colorClass: "text-white/40",
    borderClass: "border-white/10",
    bgClass: "bg-transparent",
    label: "Pending",
  },
  running:  {
    icon: <Loader2 className="w-3.5 h-3.5 animate-spin" />,
    colorClass: "text-orange-500",
    borderClass: "border-orange-500/50",
    bgClass: "bg-orange-500/10",
    label: "Running",
  },
  done:     {
    icon: <CheckCircle2 className="w-3.5 h-3.5" />,
    colorClass: "text-emerald-500",
    borderClass: "border-emerald-500/50",
    bgClass: "bg-emerald-500/10",
    label: "Done",
  },
  failed:   {
    icon: <XCircle className="w-3.5 h-3.5" />,
    colorClass: "text-red-500",
    borderClass: "border-red-500/50",
    bgClass: "bg-red-500/10",
    label: "Failed",
  },
  retrying: {
    icon: <RefreshCw className="w-3.5 h-3.5 animate-spin" />,
    colorClass: "text-amber-500",
    borderClass: "border-amber-500/50",
    bgClass: "bg-amber-500/10",
    label: "Retrying",
  },
  blocked:  {
    icon: <AlertTriangle className="w-3.5 h-3.5" />,
    colorClass: "text-amber-500",
    borderClass: "border-amber-500/50",
    bgClass: "bg-amber-500/10",
    label: "Blocked",
  },
  skipped:  {
    icon: <div className="w-1.5 h-1.5 rounded-full bg-white/20" />,
    colorClass: "text-white/30",
    borderClass: "border-white/10",
    bgClass: "bg-transparent",
    label: "Skipped",
  },
};

function JsonViewer({ data }: { data: unknown }) {
  if (!data) return null;
  return (
    <pre className="text-[0.65rem] rounded-md p-3 overflow-auto max-h-52 font-mono leading-relaxed bg-[#0e0e0f] border border-white/10 text-emerald-500/80">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

function StageNode({ stage, index, isLast }: { stage: StageStatus; index: number; isLast: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const cfg = STATUS_CONFIG[stage.status] ?? STATUS_CONFIG.pending;
  const isRunning = stage.status === "running";
  const isDone = stage.status === "done";

  return (
    <div className="relative flex gap-4">
      {/* Timeline column */}
      <div className="flex flex-col items-center shrink-0 w-8">
        <div
          className={cn(
            "w-8 h-8 rounded-full flex items-center justify-center shrink-0 border transition-all duration-300",
            cfg.colorClass, cfg.borderClass, cfg.bgClass,
            isRunning && "ring-2 ring-orange-500/20 ring-offset-2 ring-offset-[#0A0A0A]"
          )}
        >
          {cfg.icon}
        </div>
        {!isLast && (
          <div
            className={cn(
              "flex-1 mt-2 w-px min-h-[20px] transition-colors duration-300",
              isDone ? "bg-emerald-500/40" : isRunning ? "bg-orange-500/60" : "bg-white/10"
            )}
          />
        )}
      </div>

      {/* Content */}
      <div className="flex-1 pb-6 min-w-0">
        <Card className={cn(
          "overflow-hidden transition-all duration-200 border",
          isRunning ? "border-orange-500/30 bg-orange-500/[0.02]" : "border-white/10"
        )}>
          <div
            className={cn(
              "flex items-center gap-3 px-4 py-3 select-none",
              stage.output && "cursor-pointer hover:bg-white/[0.02]"
            )}
            onClick={() => stage.output && setExpanded(!expanded)}
          >
            <span className="font-mono text-[0.65rem] text-white/30 shrink-0">
              {String(index + 1).padStart(2, "0")}
            </span>

            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-sm font-medium text-white/90">
                  {stage.display_name}
                </span>
                <span className={cn("text-[0.6rem] font-mono uppercase tracking-wider px-1.5 py-0.5 rounded border", cfg.colorClass, cfg.borderClass, cfg.bgClass)}>
                  {cfg.label}
                </span>
                {stage.duration_seconds != null && (
                  <span className="font-mono text-[0.65rem] text-white/40">
                    [{formatDuration(stage.duration_seconds)}]
                  </span>
                )}
              </div>

              <div className="font-mono text-[0.65rem] mt-1 text-white/40">
                agent:{stage.agent_name}
              </div>

              {isRunning && (
                <div className="mt-2.5 h-0.5 rounded-full overflow-hidden bg-white/10">
                  <div className="h-full rounded-full w-[60%] bg-orange-500 animate-pulse" />
                </div>
              )}

              {stage.error && (
                <p className="text-xs mt-2 font-mono text-red-500 bg-red-500/10 px-2 py-1 rounded">
                  ✕ {stage.error}
                </p>
              )}
            </div>

            {stage.output && (
              <div className="text-white/40 shrink-0">
                {expanded ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
              </div>
            )}
          </div>

          {expanded && stage.output && (
            <div className="px-4 pb-4 pt-2 border-t border-white/5 bg-black/20">
              <p className="text-[0.65rem] font-mono uppercase tracking-widest text-white/40 mb-2">
                Agent Output
              </p>
              <JsonViewer data={stage.output} />
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

export default function ProjectDashboard() {
  const params = useParams();
  const projectId = params.id as string;
  const { status, isLoading: loading, error, fetchInitialStatus } = useWorkflowStore();

  useEffect(() => {
    fetchInitialStatus(projectId);
  }, [fetchInitialStatus, projectId]);

  const isTerminal = status?.overall_status === "completed" || status?.overall_status === "failed";
  const doneCount = status?.stages.filter(s => s.status === "done").length ?? 0;
  const totalCount = status?.stages.length ?? 9;
  const progressPct = Math.round((doneCount / totalCount) * 100);

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="px-6 py-4 flex items-center justify-between shrink-0 border-b border-white/10">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="icon" asChild className="h-8 w-8 text-white/50 hover:text-white">
            <Link href="/projects"><ChevronLeft className="w-4 h-4" /></Link>
          </Button>
          <div className="w-px h-4 bg-white/10" />
          <div className="flex flex-col">
             <span className="text-sm font-medium text-white/90">Pipeline Execution</span>
             <span className="font-mono text-[0.65rem] text-white/40">ID: {projectId}</span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {isTerminal && (
            <>
              <Link href={`/projects/${projectId}/results`} passHref legacyBehavior>
                <Button variant="outline" size="sm" className="border-emerald-500/30 text-emerald-500 hover:bg-emerald-500/10 hover:text-emerald-400">
                  <BarChart3 className="w-3.5 h-3.5 mr-1.5" /> Results
                </Button>
              </Link>
              <Link href={`/projects/${projectId}/monitoring`} passHref legacyBehavior>
                <Button variant="outline" size="sm" className="border-orange-500/30 text-orange-500 hover:bg-orange-500/10 hover:text-orange-400">
                  <Eye className="w-3.5 h-3.5 mr-1.5" /> Monitoring
                </Button>
              </Link>
            </>
          )}
          <Button variant="ghost" size="icon" onClick={() => fetchInitialStatus(projectId)} className="h-8 w-8">
            <RefreshCw className="w-3.5 h-3.5 text-white/50" />
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-6 py-8 w-full">
          
          {/* Overall progress panel */}
          {status && (
            <Card className={cn(
              "mb-8 border",
              status.overall_status === "completed" ? "border-emerald-500/30 bg-emerald-500/[0.02]" :
              status.overall_status === "failed" ? "border-red-500/30 bg-red-500/[0.02]" :
              "border-orange-500/30 bg-orange-500/[0.02]"
            )}>
              <CardContent className="p-6">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <h2 className="text-base font-semibold text-white/90">
                      {status.overall_status === "completed" ? "Pipeline Complete" :
                       status.overall_status === "failed" ? "Pipeline Failed" : "Pipeline Running"}
                    </h2>
                    {status.current_stage && (
                      <p className="text-xs font-mono mt-1 text-orange-400 flex items-center gap-1.5">
                        <Activity className="w-3 h-3" />
                        {status.current_stage.replace(/_/g, " ").toUpperCase()}
                      </p>
                    )}
                  </div>
                  <Badge variant="outline" className="font-mono text-xs">
                    {doneCount} / {totalCount}
                  </Badge>
                </div>

                <div className="h-1.5 rounded-full overflow-hidden bg-white/10">
                  <div
                    className={cn(
                      "h-full rounded-full transition-all duration-700",
                      status.overall_status === "failed" ? "bg-red-500" :
                      status.overall_status === "completed" ? "bg-emerald-500" : "bg-orange-500"
                    )}
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
                <div className="flex items-center justify-between mt-2">
                  <span className="font-mono text-[0.65rem] text-white/40">{progressPct}% complete</span>
                  {status.started_at && (
                    <span className="font-mono text-[0.65rem] text-white/40">
                      Started: {new Date(status.started_at).toLocaleTimeString()}
                    </span>
                  )}
                </div>
              </CardContent>
            </Card>
          )}

          {error && (
            <div className="flex items-center gap-3 px-4 py-3 rounded-md border border-red-500/30 bg-red-500/10 mb-6 text-sm text-red-500">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              {error}
            </div>
          )}

          {loading && (
            <div className="space-y-4">
              {[...Array(5)].map((_, i) => (
                <div key={i} className="flex gap-4">
                  <div className="w-8 h-8 rounded-full bg-white/5 animate-pulse shrink-0" />
                  <div className="flex-1 space-y-2 pt-1">
                    <div className="h-16 bg-white/5 rounded-md animate-pulse" />
                  </div>
                </div>
              ))}
            </div>
          )}

          {status && !loading && (
            <div>
              <p className="text-[0.65rem] font-mono uppercase tracking-widest mb-6 text-white/40 border-b border-white/5 pb-2">
                Execution Graph
              </p>
              <div className="space-y-0 relative">
                {status.stages.map((stage, i) => (
                  <StageNode key={stage.agent_name} stage={stage} index={i} isLast={i === status.stages.length - 1} />
                ))}
              </div>
            </div>
          )}

          {status?.overall_status === "completed" && (
            <Card className="mt-8 border-emerald-500/20 bg-emerald-500/[0.02]">
              <CardContent className="p-8 text-center flex flex-col items-center">
                <div className="w-12 h-12 rounded-full bg-emerald-500/10 flex items-center justify-center mb-4">
                  <CheckCircle2 className="w-6 h-6 text-emerald-500" />
                </div>
                <h3 className="text-lg font-semibold text-white/90 mb-2">Ready for Deployment</h3>
                <p className="text-sm text-white/50 mb-6 max-w-sm">
                  The model has been successfully trained, evaluated, and registered in the model registry.
                </p>
                <Link href={`/projects/${projectId}/results`} passHref legacyBehavior>
                  <Button className="bg-emerald-600 hover:bg-emerald-700 text-white">
                    View Results & Deploy
                  </Button>
                </Link>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
