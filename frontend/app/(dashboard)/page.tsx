"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Project } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";
import {
  Brain,
  Plus,
  Clock,
  CheckCircle2,
  XCircle,
  Loader2,
  RefreshCw,
  ChevronRight,
  Zap,
  Database,
  BarChart3,
  Rocket,
} from "lucide-react";

const STATUS_ICON: Record<string, React.ReactNode> = {
  pending: <Clock className="w-4 h-4 text-gray-400" />,
  running: <Loader2 className="w-4 h-4 text-blue-400 animate-spin" />,
  completed: <CheckCircle2 className="w-4 h-4 text-green-400" />,
  failed: <XCircle className="w-4 h-4 text-red-400" />,
  retraining: <RefreshCw className="w-4 h-4 text-purple-400 animate-spin" />,
};

const STATUS_CLASS: Record<string, string> = {
  pending: "badge-pending",
  running: "badge-running",
  completed: "badge-done",
  failed: "badge-failed",
  retraining: "badge-retraining",
};

function StatCard({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="glass-card p-4 flex items-center gap-4">
      <div className="p-2 rounded-lg bg-blue-500/10 text-blue-400">{icon}</div>
      <div>
        <div className="text-2xl font-bold text-white">{value}</div>
        <div className="text-sm text-[var(--text-secondary)]">{label}</div>
      </div>
    </div>
  );
}

export default function HomePage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.listProjects()
      .then((r) => setProjects(r.projects))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const unsubUpdate = useEventStore.getState().subscribe("project.updated", (e) => {
      setProjects((prev) =>
        prev.map((p) => (p.id === e.project_id ? { ...p, ...e.payload } : p))
      );
    });

    const unsubCreate = useEventStore.getState().subscribe("project.created", (e) => {
      setProjects((prev) => {
        // Prevent duplicates if already fetched
        if (prev.find((p) => p.id === e.project_id)) return prev;
        return [{ id: e.project_id, ...e.payload } as Project, ...prev];
      });
    });

    const unsubDelete = useEventStore.getState().subscribe("project.deleted", (e) => {
      setProjects((prev) => prev.filter((p) => p.id !== e.project_id));
    });

    return () => {
      unsubUpdate();
      unsubCreate();
      unsubDelete();
    };
  }, []);

  const completed = projects.filter((p) => p.status === "completed").length;
  const running = projects.filter((p) => p.status === "running" || p.status === "retraining").length;

  return (
    <div className="min-h-screen flex flex-col">
      {/* ── Hero header ─────────────────────────────────────────────── */}
      <header className="border-b border-[var(--border)] px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-blue-500/10">
            <Brain className="w-6 h-6 text-blue-400" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white">ML Orchestrator AI</h1>
            <p className="text-xs text-[var(--text-secondary)]">Autonomous ML Pipeline</p>
          </div>
        </div>
        <Link
          href="/projects/new"
          className="flex items-center gap-2 px-4 py-2 rounded-lg font-semibold text-sm transition-all"
          style={{
            background: "var(--gradient-accent)",
            boxShadow: "0 0 20px var(--accent-primary-glow)",
          }}
        >
          <Plus className="w-4 h-4" />
          New Project
        </Link>
      </header>

      <main className="flex-1 max-w-6xl mx-auto w-full px-6 py-8 space-y-8">
        {/* ── Stats ───────────────────────────────────────────────────── */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <StatCard icon={<Database className="w-5 h-5" />} label="Total Projects" value={String(projects.length)} />
          <StatCard icon={<Loader2 className="w-5 h-5" />} label="Running" value={String(running)} />
          <StatCard icon={<CheckCircle2 className="w-5 h-5" />} label="Completed" value={String(completed)} />
          <StatCard icon={<Zap className="w-5 h-5" />} label="Pipeline Stages" value="9" />
        </div>

        {/* ── Hero banner ─────────────────────────────────────────────── */}
        {projects.length === 0 && !loading && (
          <div className="glass-card p-10 text-center space-y-4">
            <div className="inline-flex p-4 rounded-2xl bg-blue-500/10 mb-2">
              <Brain className="w-12 h-12 text-blue-400" />
            </div>
            <h2 className="text-2xl font-bold gradient-text">Your Autonomous ML Engineer</h2>
            <p className="text-[var(--text-secondary)] max-w-xl mx-auto">
              Upload a CSV, describe your goal in plain English, and watch the full ML lifecycle
              run autonomously — data analysis → cleaning → training → deployment → monitoring.
            </p>
            <Link
              href="/projects/new"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-semibold transition-all mt-2"
              style={{ background: "var(--gradient-accent)", boxShadow: "0 0 24px var(--accent-primary-glow)" }}
            >
              <Rocket className="w-5 h-5" />
              Launch Your First Pipeline
            </Link>
          </div>
        )}

        {/* ── Projects list ────────────────────────────────────────────── */}
        {projects.length > 0 && (
          <div className="space-y-3">
            <h2 className="text-xl font-semibold text-white">Projects</h2>
            {loading ? (
              <div className="flex justify-center py-12">
                <Loader2 className="w-8 h-8 animate-spin text-blue-400" />
              </div>
            ) : (
              <div className="space-y-3">
                {projects.map((project) => (
                  <Link
                    key={project.id}
                    href={`/projects/${project.id}`}
                    className="glass-card p-4 flex items-center gap-4 hover:border-[var(--accent-primary)] transition-all group block"
                  >
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="font-semibold text-white truncate">{project.name}</span>
                        <span
                          className={`text-xs px-2 py-0.5 rounded-full border font-medium ${STATUS_CLASS[project.status] ?? "badge-pending"}`}
                        >
                          {project.status}
                        </span>
                        {project.problem_type && (
                          <span className="text-xs px-2 py-0.5 rounded-full border border-purple-800 bg-purple-900/20 text-purple-400">
                            {project.problem_type}
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-[var(--text-secondary)] truncate">{project.objective}</p>
                      {project.current_stage && (
                        <p className="text-xs text-blue-400 mt-1">
                          Current: {project.current_stage.replace(/_/g, " ")}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      {STATUS_ICON[project.status]}
                      <ChevronRight className="w-4 h-4 text-[var(--text-muted)] group-hover:text-white transition-colors" />
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
