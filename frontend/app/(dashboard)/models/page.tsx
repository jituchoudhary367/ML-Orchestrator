"use client";

import { useEffect, useState } from "react";
import { Brain, ArrowUpCircle, Loader2, Star, Link2 } from "lucide-react";
import { api, MLModel } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { useEventStore } from "@/lib/stores/useEventStore";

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
  if (s === "development") return <Badge variant="secondary" className="uppercase text-[0.65rem]">Development</Badge>;
  return <Badge variant="outline" className="uppercase text-[0.65rem] text-white/30 border-white/10">{stage}</Badge>;
}

export default function ModelsPage() {
  const { isTeamLead } = useAuth();
  const [models, setModels] = useState<MLModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [stageFilter, setStageFilter] = useState("all");
  const [promoting, setPromoting] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    api.listModels({ limit: 100 })
      .then(r => setModels(r.models || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);
  useEffect(() => {
    const unsubA = useEventStore.getState().subscribe("model.registered",   () => load());
    const unsubB = useEventStore.getState().subscribe("model.promoted",     () => load());
    const unsubC = useEventStore.getState().subscribe("model.stage_changed",() => load());
    return () => { unsubA(); unsubB(); unsubC(); };
  }, []);

  const promote = async (model: MLModel) => {
    const next = model.stage === "development" ? "staging" : "production";
    if (!confirm(`Promote ${model.model_name} to ${next}?`)) return;
    setPromoting(model.id);
    try { await api.promoteDeployment(model.id, next); load(); }
    catch (e) { alert(String(e)); }
    finally { setPromoting(null); }
  };

  const filtered = stageFilter === "all" ? models : models.filter(m => m.stage === stageFilter);

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="px-8 py-5 shrink-0 border-b border-white/10">
        <h1 className="text-xl font-semibold text-white/90">Model Registry</h1>
        <p className="text-xs mt-0.5 text-white/50">
          {models.length} versions · {models.filter(m => m.stage === "production").length} in production
        </p>
      </div>

      {/* Stage filter */}
      <div className="px-8 py-4 flex items-center gap-2 flex-wrap border-b border-white/10 shrink-0">
        {["all", "development", "staging", "production", "archived"].map(s => (
          <button
            key={s}
            onClick={() => setStageFilter(s)}
            className={cn(
              "px-3 py-1.5 rounded-md text-xs font-medium capitalize transition-all",
              stageFilter === s 
                ? "bg-orange-500/10 text-orange-500 border border-orange-500/20" 
                : "bg-white/5 text-white/50 border border-white/5 hover:text-white/80 hover:bg-white/10"
            )}
          >
            {s}{s !== "all" ? ` (${models.filter(m => m.stage === s).length})` : ""}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6">
        {loading ? (
          <div className="space-y-3">
            {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={Brain}
            title={stageFilter === "all" ? "No models registered" : `No models in ${stageFilter}`}
            description="Run a pipeline to train and register models automatically."
          />
        ) : (
          <div className="rounded-lg border border-white/10 bg-[#0A0A0A]/80 shadow-sm overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[300px]">Model</TableHead>
                  <TableHead>Stage</TableHead>
                  <TableHead>Primary Metric</TableHead>
                  <TableHead>Version</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((m) => (
                  <TableRow key={m.id} className="hover:bg-white/[0.02]">
                    <TableCell>
                      <div className="font-medium text-white/90 flex items-center gap-2">
                        {m.model_name}
                        {m.stage === "production" && <Star className="w-3.5 h-3.5 text-emerald-500 fill-emerald-500" />}
                      </div>
                      {m.deploy_url && (
                        <a href={m.deploy_url} target="_blank" rel="noopener noreferrer"
                           className="font-mono text-[0.65rem] text-orange-500 hover:underline flex items-center gap-1 mt-1 truncate max-w-[250px]">
                          <Link2 className="w-3 h-3" /> {m.deploy_url.replace(/^https?:\/\//, '')}
                        </a>
                      )}
                    </TableCell>
                    <TableCell>
                      <StageBadge stage={m.stage} />
                    </TableCell>
                    <TableCell>
                      <span className="font-mono text-xs text-emerald-400">
                        {m.primary_metric_value != null ? m.primary_metric_value.toFixed(4) : "—"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <span className="font-mono text-xs text-white/50">
                        #{m.deployment_version ?? "—"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <span className="text-xs text-white/50">
                        {new Date(m.created_at).toLocaleDateString()}
                      </span>
                    </TableCell>
                    <TableCell className="text-right">
                      {isTeamLead && m.stage !== "production" && m.stage !== "archived" && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => promote(m)}
                          disabled={promoting === m.id}
                        >
                          {promoting === m.id ? <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <ArrowUpCircle className="w-3.5 h-3.5 mr-1.5" />}
                          Promote
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </div>
  );
}
