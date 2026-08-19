"use client";

import { useEffect, useState } from "react";
import { Rocket, RotateCcw, CheckCircle2, XCircle, Loader2, ExternalLink, Activity } from "lucide-react";
import { api, MLModel } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { useEventStore } from "@/lib/stores/useEventStore";
import React from "react";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

function StageBadge({ stage }: { stage: string }) {
  const s = stage.toLowerCase();
  if (s === "production") return <Badge variant="success" className="uppercase text-[0.65rem]">Production</Badge>;
  if (s === "staging") return <Badge variant="warning" className="uppercase text-[0.65rem]">Staging</Badge>;
  return <Badge variant="outline" className="uppercase text-[0.65rem] text-white/30 border-white/10">{stage}</Badge>;
}

export default function DeploymentsPage() {
  const { isTeamLead } = useAuth();
  const [deployments, setDeployments] = useState<MLModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [envFilter, setEnvFilter] = useState<"all" | "staging" | "production">("all");
  const [rolling, setRolling] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    api.listDeployments({ limit: 50 })
      .then(r => setDeployments(r.deployments || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);
  useEffect(() => {
    const unsubA = useEventStore.getState().subscribe("deployment.created",       () => load());
    const unsubB = useEventStore.getState().subscribe("deployment.health_changed", () => load());
    const unsubC = useEventStore.getState().subscribe("deployment.rolled_back",   () => load());
    return () => { unsubA(); unsubB(); unsubC(); };
  }, []);

  const rollback = async (dep: MLModel) => {
    if (!confirm(`Rollback ${dep.model_name}?`)) return;
    setRolling(dep.id);
    try { await api.rollbackDeployment(dep.id, ""); load(); }
    catch (e) { alert(String(e)); }
    finally { setRolling(null); }
  };

  const filtered = envFilter === "all" ? deployments : deployments.filter(d => d.stage === envFilter);

  return (
    <div className="flex flex-col h-full">
      <div className="px-8 py-5 shrink-0 border-b border-white/10">
        <h1 className="text-xl font-semibold text-white/90">Deployments</h1>
        <p className="text-xs mt-0.5 text-white/50">
          {deployments.filter(d => d.stage === "production").length} in production · {deployments.filter(d => d.stage === "staging").length} in staging
        </p>
      </div>

      <div className="px-8 py-4 flex items-center gap-2 flex-wrap border-b border-white/10 shrink-0">
        {(["all", "staging", "production"] as const).map(f => (
          <button
            key={f}
            onClick={() => setEnvFilter(f)}
            className={cn(
              "px-3 py-1.5 rounded-md text-xs font-medium capitalize transition-all",
              envFilter === f 
                ? "bg-orange-500/10 text-orange-500 border border-orange-500/20" 
                : "bg-white/5 text-white/50 border border-white/5 hover:text-white/80 hover:bg-white/10"
            )}
          >
            {f}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6">
        {loading ? (
          <div className="space-y-3">
            {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={Rocket}
            title={envFilter === "all" ? "No deployments found" : `No ${envFilter} deployments`}
            description="Complete a pipeline and promote a model to see it deployed here."
          />
        ) : (
          <div className="rounded-lg border border-white/10 bg-[#0A0A0A]/80 shadow-sm overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[300px]">Model</TableHead>
                  <TableHead>Environment</TableHead>
                  <TableHead>Health</TableHead>
                  <TableHead>Version</TableHead>
                  <TableHead>Endpoint</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((d) => {
                  const isHealthy = d.status === "healthy" || d.status === "active";
                  
                  return (
                    <TableRow key={d.id} className="hover:bg-white/[0.02]">
                      <TableCell>
                        <div className="font-medium text-white/90">{d.model_name}</div>
                        <div className="font-mono text-[0.65rem] text-white/40 mt-1">
                          Project: {d.project_id?.slice(0, 12)}…
                        </div>
                      </TableCell>
                      <TableCell>
                        <StageBadge stage={d.stage} />
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-1.5">
                          {isHealthy ? (
                            <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                          ) : (
                            <XCircle className="w-4 h-4 text-red-500" />
                          )}
                          <span className={cn(
                            "font-mono text-xs capitalize",
                            isHealthy ? "text-emerald-500" : "text-red-500"
                          )}>
                            {d.status ?? "—"}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <span className="font-mono text-xs text-white/50">
                          #{d.deployment_version ?? "—"}
                        </span>
                      </TableCell>
                      <TableCell>
                        {d.deploy_url ? (
                          <a
                            href={d.deploy_url} 
                            target="_blank" 
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1.5 font-mono text-[0.65rem] text-orange-500 hover:text-orange-400 hover:underline px-2 py-1 rounded-md bg-orange-500/10 border border-orange-500/20 transition-colors"
                          >
                            <ExternalLink className="w-3 h-3" />
                            Endpoint
                          </a>
                        ) : (
                          <span className="text-white/30 text-xs">—</span>
                        )}
                      </TableCell>
                      <TableCell className="text-right">
                        {isTeamLead && d.stage === "production" && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => rollback(d)}
                            disabled={rolling === d.id}
                            className="border-white/10 text-white/50 hover:text-white hover:border-white/30"
                          >
                            {rolling === d.id ? <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <RotateCcw className="w-3.5 h-3.5 mr-1.5" />}
                            Rollback
                          </Button>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </div>
  );
}
