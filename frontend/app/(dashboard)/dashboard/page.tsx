"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Project, Dataset, MLModel } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";
import {
  Plus, CheckCircle2, XCircle, ArrowRight,
  Database, Brain, Activity, UploadCloud, ChevronRight
} from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";

import { formatDuration } from "@/lib/utils";

function StatusBadge({ status }: { status: string }) {
  switch (status) {
    case "running": return <Badge variant="default" className="uppercase font-mono text-[0.65rem]">Running</Badge>;
    case "completed": return <Badge variant="success" className="uppercase font-mono text-[0.65rem]">Completed</Badge>;
    case "failed": return <Badge variant="destructive" className="uppercase font-mono text-[0.65rem]">Failed</Badge>;
    case "retraining": return <Badge variant="warning" className="uppercase font-mono text-[0.65rem]">Retraining</Badge>;
    default: return <Badge variant="secondary" className="uppercase font-mono text-[0.65rem]">{status}</Badge>;
  }
}

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [datasetsTotal, setDatasetsTotal] = useState<number>(0);
  const [modelsTotal, setModelsTotal] = useState<number>(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.listProjects(),
      api.listDatasets(),
      api.listModels(),
    ])
      .then(([projRes, dsRes, modRes]) => {
        setProjects(projRes.projects);
        setDatasetsTotal(dsRes.total);
        setModelsTotal(modRes.total);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const unsubUpdate = useEventStore.getState().subscribe("project.updated", (e) => {
      setProjects(prev => prev.map(p => p.id === e.project_id ? { ...p, ...e.payload } : p));
    });
    const unsubCreate = useEventStore.getState().subscribe("project.created", (e) => {
      setProjects(prev => prev.find(p => p.id === e.project_id) ? prev : [{ id: e.project_id, ...e.payload } as Project, ...prev]);
    });
    const unsubDelete = useEventStore.getState().subscribe("project.deleted", (e) => {
      setProjects(prev => prev.filter(p => p.id !== e.project_id));
    });
    return () => { unsubUpdate(); unsubCreate(); unsubDelete(); };
  }, []);

  const active = projects.filter(p => p.status === "running" || p.status === "retraining");
  const completed = projects.filter(p => p.status === "completed");
  const failed = projects.filter(p => p.status === "failed");

  return (
    <div className="flex flex-col h-full">
      {/* Page header */}
      <div className="px-8 py-5 flex items-start justify-between shrink-0 border-b border-white/10">
        <div>
          <h1 className="text-xl font-semibold text-white/90">Control Center</h1>
          <p className="text-xs mt-0.5 text-white/50">ML Orchestration Activity & Metrics</p>
        </div>
        <div className="flex items-center gap-3">
          <Link href="/datasets" passHref legacyBehavior>
            <Button variant="outline" size="sm">
              <UploadCloud className="w-4 h-4 mr-2" /> Upload Dataset
            </Button>
          </Link>
          <Link href="/projects/new" passHref legacyBehavior>
            <Button size="sm">
              <Plus className="w-4 h-4 mr-2" /> New Project
            </Button>
          </Link>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6 space-y-6">
        {/* Core Metrics Row */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card>
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-white/50">Total Projects</p>
                  <h3 className="text-2xl font-bold mt-2 font-mono">{projects.length}</h3>
                </div>
                <div className="w-10 h-10 rounded-full bg-white/5 flex items-center justify-center">
                  <Activity className="w-5 h-5 text-white/40" />
                </div>
              </div>
              <div className="mt-4 flex items-center gap-4 text-xs text-white/40">
                <span className="flex items-center gap-1.5"><div className="w-1.5 h-1.5 rounded-full bg-orange-500 pulse-dot" /> {active.length} active</span>
                <span className="flex items-center gap-1.5"><CheckCircle2 className="w-3 h-3 text-emerald-500" /> {completed.length} done</span>
                <span className="flex items-center gap-1.5"><XCircle className="w-3 h-3 text-red-500" /> {failed.length} failed</span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-6 flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-white/50">Total Datasets</p>
                <h3 className="text-2xl font-bold mt-2 font-mono">{datasetsTotal}</h3>
              </div>
              <div className="w-10 h-10 rounded-full bg-white/5 flex items-center justify-center">
                <Database className="w-5 h-5 text-white/40" />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-6 flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-white/50">Models in Registry</p>
                <h3 className="text-2xl font-bold mt-2 font-mono">{modelsTotal}</h3>
              </div>
              <div className="w-10 h-10 rounded-full bg-white/5 flex items-center justify-center">
                <Brain className="w-5 h-5 text-white/40" />
              </div>
            </CardContent>
          </Card>
          
          <Card>
            <CardContent className="p-6">
              <p className="text-sm font-medium text-white/50">System Status</p>
              <div className="mt-4 flex flex-col gap-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-white/60">PostgreSQL</span>
                  <span className="text-emerald-500 flex items-center gap-1.5"><div className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> Operational</span>
                </div>
                <div className="flex items-center justify-between text-xs">
                  <span className="text-white/60">Redis Event Stream</span>
                  <span className="text-emerald-500 flex items-center gap-1.5"><div className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> Connected</span>
                </div>
                <div className="flex items-center justify-between text-xs">
                  <span className="text-white/60">Background Workers</span>
                  <span className="text-emerald-500 flex items-center gap-1.5"><div className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> Idle</span>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Active pipelines panel */}
        {active.length > 0 && (
          <section>
            <div className="flex items-center gap-2 mb-4">
              <div className="w-1.5 h-1.5 rounded-full pulse-dot bg-orange-500" />
              <h2 className="text-xs font-semibold uppercase tracking-widest text-white/50">
                Active Pipelines
              </h2>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {active.map((p) => (
                <Card key={p.id} className="hover:border-orange-500/40 transition-colors">
                  <CardContent className="p-5 flex items-start gap-4">
                    <div className="w-8 h-8 rounded-full bg-orange-500/10 flex items-center justify-center shrink-0">
                      <div className="w-2 h-2 rounded-full bg-orange-500 pulse-dot" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between">
                        <Link href={`/projects/${p.id}`} className="text-sm font-medium text-white hover:text-orange-500 transition-colors truncate">
                          {p.name}
                        </Link>
                        <StatusBadge status={p.status} />
                      </div>
                      <p className="text-xs text-white/50 mt-1 truncate">{p.objective}</p>
                      {p.current_stage && (
                        <div className="mt-3 text-[0.7rem] font-mono text-orange-400 bg-orange-500/10 px-2 py-1 rounded inline-flex items-center gap-1.5">
                          <Activity className="w-3 h-3" />
                          Running: {p.current_stage.replace(/_/g, " ").toUpperCase()}
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          </section>
        )}

        {/* Recent Projects Table */}
        {!loading && projects.length > 0 && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between py-4">
              <CardTitle className="text-xs font-semibold uppercase tracking-widest text-white/50">Recent Projects</CardTitle>
              <Button variant="link" size="sm" className="h-auto p-0 text-white/50 hover:text-white" asChild>
                <Link href="/projects">
                  View all <ChevronRight className="w-3 h-3 ml-1" />
                </Link>
              </Button>
            </CardHeader>
            <div className="divide-y divide-white/5 border-t border-white/5">
              {projects.slice(0, 10).map((p) => (
                <Link
                  key={p.id}
                  href={`/projects/${p.id}`}
                  className="flex items-center gap-4 px-6 py-4 hover:bg-white/[0.02] transition-colors group"
                >
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium text-white/90 truncate">{p.name}</div>
                    <div className="text-xs text-white/50 truncate mt-0.5">{p.objective}</div>
                  </div>
                  <div className="w-32 flex justify-end">
                    <StatusBadge status={p.status} />
                  </div>
                  <div className="w-48 text-right hidden md:block">
                    <span className="text-[0.7rem] font-mono text-white/40">
                      {p.current_stage ? p.current_stage.replace(/_/g, " ").toUpperCase() : "—"}
                    </span>
                  </div>
                  <div className="w-8 flex justify-end">
                    <ChevronRight className="w-4 h-4 text-white/20 group-hover:text-white/60 transition-colors" />
                  </div>
                </Link>
              ))}
            </div>
          </Card>
        )}

        {/* Skeleton while loading */}
        {loading && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              {[...Array(4)].map((_, i) => <Skeleton key={i} className="h-32 w-full" />)}
            </div>
            <Skeleton className="h-64 w-full" />
          </div>
        )}

        {/* Empty state */}
        {!loading && projects.length === 0 && (
          <EmptyState
            title="Your workspace is empty"
            description="Upload a dataset, describe your goal, and watch the ML pipeline run autonomously."
            action={
              <Link href="/projects/new" passHref legacyBehavior>
                <Button>
                  Create your first project <ArrowRight className="w-4 h-4 ml-2" />
                </Button>
              </Link>
            }
          />
        )}
      </div>
    </div>
  );
}
