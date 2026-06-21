"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  FolderKanban, Plus, Search, Filter, Archive, Trash2,
  CheckCircle2, XCircle, Loader2, RefreshCw, Clock,
  ChevronRight, SlidersHorizontal,
} from "lucide-react";
import { api, Project } from "@/lib/api";

const STATUS_COLOR: Record<string, string> = {
  pending: "text-gray-400 bg-gray-400/10 border-gray-400/30",
  running: "text-blue-400 bg-blue-400/10 border-blue-400/30",
  completed: "text-green-400 bg-green-400/10 border-green-400/30",
  failed: "text-red-400 bg-red-400/10 border-red-400/30",
  blocked: "text-amber-400 bg-amber-400/10 border-amber-400/30",
  retraining: "text-purple-400 bg-purple-400/10 border-purple-400/30",
};

const STATUS_ICON: Record<string, React.ReactNode> = {
  pending: <Clock className="w-3.5 h-3.5" />,
  running: <Loader2 className="w-3.5 h-3.5 animate-spin" />,
  completed: <CheckCircle2 className="w-3.5 h-3.5" />,
  failed: <XCircle className="w-3.5 h-3.5" />,
  blocked: <XCircle className="w-3.5 h-3.5" />,
  retraining: <RefreshCw className="w-3.5 h-3.5 animate-spin" />,
};

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [filtered, setFiltered] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [showArchived, setShowArchived] = useState(false);
  const [page, setPage] = useState(0);
  const PER_PAGE = 20;

  const load = () => {
    setLoading(true);
    api.listProjects({ skip: page * PER_PAGE, limit: PER_PAGE })
      .then(r => { setProjects(r.projects); setFiltered(r.projects); })
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, [page]);

  useEffect(() => {
    let result = projects;
    if (!showArchived) result = result.filter(p => !p.archived);
    if (statusFilter !== "all") result = result.filter(p => p.status === statusFilter);
    if (search) result = result.filter(p =>
      p.name.toLowerCase().includes(search.toLowerCase()) ||
      p.objective.toLowerCase().includes(search.toLowerCase())
    );
    setFiltered(result);
  }, [projects, search, statusFilter, showArchived]);

  const deleteProject = async (id: string) => {
    if (!confirm("Delete this project? This cannot be undone.")) return;
    await api.deleteProject(id);
    load();
  };

  return (
    <div className="p-6 space-y-6 max-w-6xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <FolderKanban className="w-6 h-6 text-blue-400" /> Projects
          </h1>
          <p className="text-[var(--text-muted)] text-sm mt-1">{filtered.length} projects</p>
        </div>
        <Link
          href="/projects/new"
          className="flex items-center gap-2 px-4 py-2 rounded-lg font-semibold text-sm"
          style={{ background: "var(--gradient-accent)" }}
        >
          <Plus className="w-4 h-4" /> New Project
        </Link>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-48">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--text-muted)]" />
          <input
            placeholder="Search projects..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
            style={{ borderColor: "var(--border)" }}
          />
        </div>
        <select
          value={statusFilter}
          onChange={e => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg border text-sm bg-transparent text-[var(--text-secondary)] outline-none"
          style={{ borderColor: "var(--border)" }}
        >
          <option value="all">All statuses</option>
          <option value="running">Running</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="pending">Pending</option>
          <option value="blocked">Blocked</option>
        </select>
        <button
          onClick={() => setShowArchived(v => !v)}
          className={`flex items-center gap-2 px-3 py-2 rounded-lg border text-sm transition-colors ${showArchived ? "border-blue-500 text-blue-400" : "text-[var(--text-muted)]"}`}
          style={{ borderColor: showArchived ? undefined : "var(--border)" }}
        >
          <Archive className="w-4 h-4" /> Archived
        </button>
      </div>

      {/* Table */}
      {loading ? (
        <div className="flex justify-center py-16"><Loader2 className="w-8 h-8 animate-spin text-blue-400" /></div>
      ) : filtered.length === 0 ? (
        <div className="glass-card p-12 text-center">
          <FolderKanban className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-3" />
          <p className="text-[var(--text-secondary)]">No projects found.</p>
          <Link href="/projects/new" className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold" style={{ background: "var(--gradient-accent)" }}>
            <Plus className="w-4 h-4" /> Create First Project
          </Link>
        </div>
      ) : (
        <div className="space-y-2">
          {filtered.map(p => (
            <div key={p.id} className="glass-card p-4 flex items-center gap-4 hover:border-blue-500/40 transition-all group">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-semibold text-white truncate">{p.name}</span>
                  <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full border font-medium ${STATUS_COLOR[p.status] ?? ""}`}>
                    {STATUS_ICON[p.status]} {p.status}
                  </span>
                  {p.problem_type && (
                    <span className="text-xs px-2 py-0.5 rounded-full border border-purple-800 bg-purple-900/20 text-purple-400">
                      {p.problem_type}
                    </span>
                  )}
                </div>
                <p className="text-sm text-[var(--text-muted)] mt-0.5 truncate">{p.objective}</p>
                <p className="text-xs text-[var(--text-muted)]/60 mt-0.5">
                  Created {new Date(p.created_at).toLocaleDateString()}
                  {p.current_stage && ` · ${p.current_stage.replace(/_/g, " ")}`}
                </p>
              </div>
              <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                <button
                  onClick={() => deleteProject(p.id)}
                  className="p-2 rounded-lg hover:bg-red-500/10 text-[var(--text-muted)] hover:text-red-400 transition-colors"
                  title="Delete"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
                <Link
                  href={`/projects/${p.id}`}
                  className="p-2 rounded-lg hover:bg-white/5 text-[var(--text-muted)] hover:text-white transition-colors"
                >
                  <ChevronRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Pagination */}
      <div className="flex items-center justify-between pt-2">
        <button
          disabled={page === 0}
          onClick={() => setPage(v => v - 1)}
          className="px-4 py-2 rounded-lg border text-sm disabled:opacity-40 transition-colors hover:bg-white/5"
          style={{ borderColor: "var(--border)", color: "var(--text-secondary)" }}
        >
          Previous
        </button>
        <span className="text-sm text-[var(--text-muted)]">Page {page + 1}</span>
        <button
          disabled={filtered.length < PER_PAGE}
          onClick={() => setPage(v => v + 1)}
          className="px-4 py-2 rounded-lg border text-sm disabled:opacity-40 transition-colors hover:bg-white/5"
          style={{ borderColor: "var(--border)", color: "var(--text-secondary)" }}
        >
          Next
        </button>
      </div>
    </div>
  );
}
