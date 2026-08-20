"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Plus, Search, ChevronRight, CheckCircle2, XCircle,
  Loader2, RefreshCw, Clock, ArrowRight, Activity, FolderKanban,
  MoreVertical, Calendar, User
} from "lucide-react";
import { api, Project } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";
import React from "react";

import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow
} from "@/components/ui/table";

function StatusBadge({ status }: { status: string }) {
  switch (status) {
    case "running": return <Badge variant="default" className="uppercase font-mono text-[0.65rem]">Running</Badge>;
    case "completed": return <Badge variant="success" className="uppercase font-mono text-[0.65rem]">Completed</Badge>;
    case "failed": return <Badge variant="destructive" className="uppercase font-mono text-[0.65rem]">Failed</Badge>;
    case "retraining": return <Badge variant="warning" className="uppercase font-mono text-[0.65rem]">Retraining</Badge>;
    default: return <Badge variant="secondary" className="uppercase font-mono text-[0.65rem]">{status}</Badge>;
  }
}

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [viewMode, setViewMode] = useState<"grid" | "list">("list");

  const load = () => {
    setLoading(true);
    api.listProjects({ limit: 100 })
      .then(r => setProjects(r.projects))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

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

  const filtered = projects.filter(p => {
    const matchSearch = !search || p.name.toLowerCase().includes(search.toLowerCase()) || p.objective.toLowerCase().includes(search.toLowerCase());
    const matchStatus = statusFilter === "all" || p.status === statusFilter;
    return matchSearch && matchStatus;
  });

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="px-8 py-5 flex items-start justify-between shrink-0 border-b border-white/10">
        <div>
          <h1 className="text-xl font-semibold text-white/90">Projects</h1>
          <p className="text-xs mt-0.5 text-white/50">
            {projects.length} total · {projects.filter(p => p.status === "running").length} active
          </p>
        </div>
        <Link href="/projects/new" passHref legacyBehavior>
          <Button size="sm">
            <Plus className="w-4 h-4 mr-2" />
            New Project
          </Button>
        </Link>
      </div>

      {/* Filters */}
      <div className="px-8 py-4 flex items-center justify-between border-b border-white/10 shrink-0">
        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-white/40" />
            <input
              placeholder="Search projects..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="pl-9 pr-3 py-1.5 text-sm rounded-md w-64 bg-white/5 border border-white/10 text-white/90 focus:outline-none focus:ring-2 focus:ring-orange-500/50 transition-all"
            />
          </div>
          <select
            value={statusFilter}
            onChange={e => setStatusFilter(e.target.value)}
            className="px-3 py-1.5 text-sm rounded-md bg-white/5 border border-white/10 text-white/80 focus:outline-none focus:ring-2 focus:ring-orange-500/50 transition-all appearance-none cursor-pointer pr-8"
          >
            <option value="all">All Status</option>
            <option value="running">Running</option>
            <option value="completed">Completed</option>
            <option value="pending">Pending</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        
        <div className="flex items-center bg-white/5 p-1 rounded-md border border-white/10">
          <button 
            onClick={() => setViewMode("list")}
            className={`px-3 py-1 text-xs font-medium rounded-sm transition-colors ${viewMode === "list" ? "bg-white/10 text-white" : "text-white/50 hover:text-white/80"}`}
          >
            List
          </button>
          <button 
            onClick={() => setViewMode("grid")}
            className={`px-3 py-1 text-xs font-medium rounded-sm transition-colors ${viewMode === "grid" ? "bg-white/10 text-white" : "text-white/50 hover:text-white/80"}`}
          >
            Grid
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6">
        {loading ? (
          <div className={viewMode === "grid" ? "grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4" : "space-y-3"}>
            {[...Array(6)].map((_, i) => <Skeleton key={i} className={viewMode === "grid" ? "h-40 w-full" : "h-16 w-full"} />)}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={FolderKanban}
            title={search || statusFilter !== "all" ? "No matches found" : "No projects yet"}
            description={search || statusFilter !== "all" ? "Try adjusting your filters or search terms." : "Create your first project to start the ML orchestration."}
            action={
              (!search && statusFilter === "all") ? (
                <Link href="/projects/new" passHref legacyBehavior>
                  <Button>Create your first project</Button>
                </Link>
              ) : (
                <Button variant="outline" onClick={() => { setSearch(""); setStatusFilter("all"); }}>
                  Clear Filters
                </Button>
              )
            }
          />
        ) : viewMode === "list" ? (
          <div className="rounded-lg border border-white/10 bg-[#0A0A0A]/80 shadow-sm overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[300px]">Project</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Current Stage</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right"></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((p) => (
                  <TableRow key={p.id} className="cursor-pointer group" onClick={() => window.location.href = `/projects/${p.id}`}>
                    <TableCell>
                      <div className="font-medium text-white/90">{p.name}</div>
                      <div className="text-xs text-white/50 line-clamp-1 mt-0.5">{p.objective}</div>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={p.status} />
                    </TableCell>
                    <TableCell>
                      <span className="text-xs font-mono text-white/60">
                        {p.current_stage ? p.current_stage.replace(/_/g, " ").toUpperCase() : "—"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <span className="text-xs text-white/50 flex items-center gap-1.5">
                        <Calendar className="w-3 h-3" />
                        {new Date(p.created_at).toLocaleDateString()}
                      </span>
                    </TableCell>
                    <TableCell className="text-right">
                      <Button variant="ghost" size="icon" className="h-8 w-8 opacity-0 group-hover:opacity-100 transition-opacity" asChild>
                        <Link href={`/projects/${p.id}`}>
                          <ChevronRight className="w-4 h-4 text-white/60" />
                        </Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {filtered.map((p) => (
              <Link key={p.id} href={`/projects/${p.id}`} className="block h-full">
                <Card className="h-full hover:border-orange-500/30 transition-colors group">
                  <CardContent className="p-5 flex flex-col h-full">
                    <div className="flex items-start justify-between mb-3">
                      <StatusBadge status={p.status} />
                      <Button variant="ghost" size="icon" className="h-6 w-6 opacity-0 group-hover:opacity-100">
                        <ChevronRight className="w-3 h-3 text-white/50" />
                      </Button>
                    </div>
                    <h3 className="text-sm font-semibold text-white/90 group-hover:text-orange-500 transition-colors line-clamp-1">{p.name}</h3>
                    <p className="text-xs text-white/50 mt-1 line-clamp-2 flex-1">{p.objective}</p>
                    
                    <div className="mt-4 pt-4 border-t border-white/5 flex items-center justify-between">
                      <div className="flex flex-col gap-1">
                        <span className="text-[0.65rem] font-mono uppercase text-white/40 tracking-wider">Stage</span>
                        <span className="text-xs text-white/70 font-mono">
                           {p.current_stage ? p.current_stage.replace(/_/g, " ").substring(0, 15) : "—"}
                        </span>
                      </div>
                      <div className="flex flex-col gap-1 text-right">
                        <span className="text-[0.65rem] font-mono uppercase text-white/40 tracking-wider">Created</span>
                        <span className="text-xs text-white/70 flex items-center justify-end gap-1">
                          {new Date(p.created_at).toLocaleDateString()}
                        </span>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
