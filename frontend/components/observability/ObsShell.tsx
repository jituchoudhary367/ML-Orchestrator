"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { RefreshCw } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { useEventStore } from "@/lib/stores/useEventStore";
import { Project } from "@/lib/api";
import { TimeRange } from "@/lib/observability-api";

const OBS_TABS = [
  { label: "Overview", href: "/observability", exact: true },
  { label: "Traces", href: "/observability/traces" },
  { label: "Agents", href: "/observability/agents" },
  { label: "Evaluations", href: "/observability/evaluations" },
  { label: "Grounding", href: "/observability/grounding" },
  { label: "Self-Healing", href: "/observability/self-healing" },
  { label: "Costs", href: "/observability/costs" },
  { label: "Health", href: "/observability/health" },
  { label: "Alerts", href: "/observability/alerts" },
];

export const TIME_RANGES: { value: TimeRange; label: string }[] = [
  { value: "1h", label: "1H" },
  { value: "6h", label: "6H" },
  { value: "24h", label: "24H" },
  { value: "7d", label: "7D" },
  { value: "30d", label: "30D" },
  { value: "all", label: "ALL" },
];

export function StatusPill({ status }: { status?: string | null }) {
  const s = (status || "unknown").toLowerCase();
  const tone =
    s === "completed" || s === "succeeded" || s === "valid" || s === "verified" || s === "up" || s === "healthy" || s === "pass" || s === "passed" || s === "resolved"
      ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/25"
      : s === "running" || s === "retraining" || s === "in_progress"
      ? "bg-orange-500/10 text-orange-400 border-orange-500/25"
      : s === "warning" || s === "warn" || s === "degraded" || s === "valid_with_warnings" || s === "blocked" || s === "acknowledged" || s === "partially_verified" || s === "healing" || s === "recovery_attempted"
      ? "bg-amber-500/10 text-amber-400 border-amber-500/25"
      : s === "failed" || s === "rejected" || s === "down" || s === "unhealthy" || s === "fail" || s === "contradicted" || s === "budget_exhausted" || s === "requires_escalation" || s === "critical" || s === "open"
      ? "bg-red-500/10 text-red-400 border-red-500/25"
      : "bg-white/5 text-white/60 border-white/15";

  return (
    <span className={cn("inline-flex items-center px-2 py-0.5 rounded border font-mono text-[0.65rem] uppercase tracking-wider", tone)}>
      {s.replace(/_/g, " ")}
    </span>
  );
}

export function MetricValue({
  value,
  format = "number",
  unavailableLabel = "Unavailable",
  className,
}: {
  value: number | null | undefined;
  format?: "number" | "percent" | "seconds" | "ms" | "usd";
  unavailableLabel?: string;
  className?: string;
}) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return (
      <span className={cn("font-mono text-white/35 text-sm font-normal", className)} title="Insufficient data or not configured">
        {unavailableLabel}
      </span>
    );
  }
  let formatted = "";
  if (format === "percent") {
    formatted = `${(value * 100).toFixed(1)}%`;
  } else if (format === "seconds") {
    formatted = value < 1 ? `${(value * 1000).toFixed(0)}ms` : `${value.toFixed(2)}s`;
  } else if (format === "ms") {
    formatted = `${value.toFixed(1)}ms`;
  } else if (format === "usd") {
    formatted = value === 0 ? "$0.00" : value < 0.01 ? `$${value.toFixed(5)}` : `$${value.toFixed(4)}`;
  } else {
    formatted = value.toLocaleString();
  }
  return <span className={cn("font-mono tabular-nums", className)}>{formatted}</span>;
}

interface ObsShellProps {
  title: string;
  subtitle: string;
  timeRange?: TimeRange;
  onTimeRangeChange?: (tr: TimeRange) => void;
  projectId?: string;
  onProjectChange?: (pid: string) => void;
  projects?: Project[];
  onRefresh?: () => void;
  refreshing?: boolean;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

export function ObsShell({
  title,
  subtitle,
  timeRange,
  onTimeRangeChange,
  projectId,
  onProjectChange,
  projects,
  onRefresh,
  refreshing,
  actions,
  children,
}: ObsShellProps) {
  const pathname = usePathname();
  const connStatus = useEventStore((s) => s.connectionStatus);
  const lastEvTs = useEventStore((s) => s.lastEventTimestamp);

  return (
    <div className="flex flex-col h-full bg-[#0e0e0f] text-[#f0ece4]">
      {/* Sub-navigation bar */}
      <div className="px-6 pt-3 border-b border-white/[0.08] bg-[#111113] flex items-center justify-between gap-4 overflow-x-auto shrink-0">
        <div className="flex items-center gap-1">
          {OBS_TABS.map((tab) => {
            const active = tab.exact ? pathname === tab.href : pathname.startsWith(tab.href);
            return (
              <Link
                key={tab.href}
                href={tab.href}
                className={cn(
                  "px-3 py-2 text-xs font-mono uppercase tracking-wider border-b-2 transition-colors whitespace-nowrap",
                  active
                    ? "border-orange-500 text-white bg-white/[0.03]"
                    : "border-transparent text-white/45 hover:text-white/80"
                )}
              >
                {tab.label}
              </Link>
            );
          })}
        </div>

        <div className="flex items-center gap-2 pb-2 shrink-0">
          <div className="flex items-center gap-1.5 px-2 py-1 rounded border border-white/10 bg-[#141416] text-[0.65rem] font-mono text-white/60">
            <span
              className={cn(
                "w-1.5 h-1.5 rounded-full",
                connStatus === "connected"
                  ? "bg-emerald-500"
                  : connStatus === "connecting"
                  ? "bg-amber-500 animate-pulse"
                  : "bg-white/25"
              )}
            />
            <span>SSE: {connStatus}</span>
            {lastEvTs && (
              <span className="text-white/35 hidden xl:inline">
                · {new Date(lastEvTs).toLocaleTimeString()}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Header + Controls */}
      <div className="px-6 py-4 border-b border-white/[0.07] bg-[#141416]/60 flex flex-wrap items-center justify-between gap-4 shrink-0">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-white">{title}</h1>
          <p className="text-xs text-white/50 mt-0.5">{subtitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onProjectChange && projects && (
            <select
              value={projectId || ""}
              onChange={(e) => onProjectChange(e.target.value)}
              className="h-8 px-2.5 rounded border border-white/10 bg-[#0e0e0f] text-xs font-mono text-white/80 outline-none focus:border-orange-500/60"
            >
              <option value="">All Scoped Projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          )}

          {onTimeRangeChange && timeRange && (
            <div className="flex items-center rounded border border-white/10 bg-[#0e0e0f] p-0.5">
              {TIME_RANGES.map((tr) => (
                <button
                  key={tr.value}
                  onClick={() => onTimeRangeChange(tr.value)}
                  className={cn(
                    "px-2 py-1 rounded-sm font-mono text-[0.65rem] transition-colors",
                    timeRange === tr.value
                      ? "bg-orange-500/20 text-orange-400 border border-orange-500/30"
                      : "text-white/45 hover:text-white/80"
                  )}
                >
                  {tr.label}
                </button>
              ))}
            </div>
          )}

          {onRefresh && (
            <Button variant="outline" size="sm" onClick={onRefresh} disabled={refreshing}>
              <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", refreshing && "animate-spin")} />
              Refresh
            </Button>
          )}
          {actions}
        </div>
      </div>

      {/* Scrollable workspace */}
      <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">{children}</div>
    </div>
  );
}
