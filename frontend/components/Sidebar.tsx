"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, FolderKanban, Database, GitBranch,
  FlaskConical, Brain, Rocket, Activity, FileText,
  Settings, ChevronRight, Zap,
} from "lucide-react";

const NAV = [
  { label: "Dashboard",   href: "/",              icon: LayoutDashboard },
  { label: "Projects",    href: "/projects",      icon: FolderKanban },
  { label: "Datasets",    href: "/datasets",      icon: Database },
  { label: "Workflows",   href: "/workflows",     icon: GitBranch },
  { label: "Experiments", href: "/experiments",   icon: FlaskConical },
  { label: "Models",      href: "/models",        icon: Brain },
  { label: "Deployments", href: "/deployments",   icon: Rocket },
  { label: "Monitoring",  href: "/monitoring",    icon: Activity },
  { label: "Reports",     href: "/reports",       icon: FileText },
  { label: "Settings",    href: "/settings",      icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside
      className="w-60 shrink-0 flex flex-col border-r"
      style={{
        background: "var(--surface)",
        borderColor: "var(--border)",
        minHeight: "100vh",
      }}
    >
      {/* Logo */}
      <div
        className="px-5 py-4 flex items-center gap-3 border-b"
        style={{ borderColor: "var(--border)" }}
      >
        <div className="p-2 rounded-lg bg-blue-500/10">
          <Zap className="w-5 h-5 text-blue-400" />
        </div>
        <div>
          <div className="text-sm font-bold text-white leading-tight">ML Orchestrator</div>
          <div className="text-[10px] text-[var(--text-muted)]">AI Pipeline Platform</div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
        {NAV.map(({ label, href, icon: Icon }) => {
          const active =
            href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all group relative"
              style={{
                background: active ? "rgba(96,165,250,0.12)" : "transparent",
                color: active ? "#60a5fa" : "var(--text-secondary)",
                borderLeft: active ? "2px solid #60a5fa" : "2px solid transparent",
              }}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="flex-1">{label}</span>
              {active && <ChevronRight className="w-3 h-3 opacity-50" />}
            </Link>
          );
        })}
      </nav>

      {/* Footer */}
      <div
        className="px-4 py-3 border-t text-[10px] text-[var(--text-muted)]"
        style={{ borderColor: "var(--border)" }}
      >
        Phase 2 · Production Ready
      </div>
    </aside>
  );
}
