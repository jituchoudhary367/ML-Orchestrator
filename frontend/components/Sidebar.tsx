"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, FolderKanban, Database, GitBranch,
  FlaskConical, Brain, Rocket, Activity, FileText, Settings,
  Eye, Workflow, Cpu, ShieldCheck, CheckSquare, RefreshCw, DollarSign, Server, BellRing,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV_PRIMARY = [
  { label: "Dashboard",   href: "/dashboard",     icon: LayoutDashboard },
  { label: "Projects",    href: "/projects",      icon: FolderKanban },
  { label: "Workflows",   href: "/workflows",     icon: GitBranch },
  { label: "Datasets",    href: "/datasets",      icon: Database },
  { label: "Experiments", href: "/experiments",   icon: FlaskConical },
];

const NAV_MODELS = [
  { label: "Models",      href: "/models",        icon: Brain },
  { label: "Deployments", href: "/deployments",   icon: Rocket },
  { label: "Monitoring",  href: "/monitoring",    icon: Activity },
];

const NAV_OBSERVABILITY = [
  { label: "Overview",         href: "/observability",              icon: Eye, exact: true },
  { label: "Workflow Traces",  href: "/observability/traces",       icon: Workflow },
  { label: "Agent Performance",href: "/observability/agents",       icon: Cpu },
  { label: "Evaluations",      href: "/observability/evaluations",  icon: CheckSquare },
  { label: "Grounding",        href: "/observability/grounding",    icon: ShieldCheck },
  { label: "Self-Healing",     href: "/observability/self-healing", icon: RefreshCw },
  { label: "Costs & Resources",href: "/observability/costs",        icon: DollarSign },
  { label: "System Health",    href: "/observability/health",       icon: Server },
  { label: "Alerts & Incidents",href: "/observability/alerts",      icon: BellRing },
];

const NAV_SYSTEM = [
  { label: "Reports",     href: "/reports",       icon: FileText },
  { label: "Settings",    href: "/settings",      icon: Settings },
];

function NavGroup({ items }: { items: Array<{ label: string; href: string; icon: any; exact?: boolean }> }) {
  const pathname = usePathname();
  return (
    <>
      {items.map(({ label, href, exact }) => {
        const active = exact ? pathname === href : (href === "/" ? pathname === "/" : pathname.startsWith(href));
        return (
          <Link
            key={href}
            href={href}
            className={cn(
              "group flex items-center px-3 py-1.5 rounded-md text-sm transition-all duration-150 border-l-2",
              active 
                ? "bg-orange-500/10 border-orange-500 text-white" 
                : "border-transparent text-white/50 hover:bg-white/5 hover:text-white/80"
            )}
          >
            <span className="font-medium">{label}</span>
          </Link>
        );
      })}
    </>
  );
}

export function Sidebar() {
  return (
    <aside className="w-64 shrink-0 flex flex-col bg-[#0A0A0A] border-r border-white/10 min-h-screen">
      {/* Brand */}
      <div className="px-6 py-4 flex items-center gap-3 border-b border-white/10 shrink-0">
        {/* Mark */}
        <div className="w-8 h-8 flex items-center justify-center shrink-0 overflow-hidden">
          <img src="/logo.png" alt="Logo" className="w-full h-full object-contain" />
        </div>
        <div>
          <div className="leading-none font-bold text-xs tracking-widest uppercase text-white/90">
            <span className="text-[#f97316]">ML</span> Orchestrator
          </div>
          <div className="text-[0.65rem] mt-1 font-mono uppercase tracking-widest text-orange-500 font-semibold">
            AI Platform
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 overflow-y-auto space-y-0.5">
        <div className="px-3 pb-1 text-[0.65rem] font-mono uppercase tracking-widest text-white/30">Workspace</div>
        <NavGroup items={NAV_PRIMARY} />

        <div className="my-2 border-t border-white/5 mx-2" />
        <div className="px-3 pb-1 text-[0.65rem] font-mono uppercase tracking-widest text-white/30">Lifecycle</div>
        <NavGroup items={NAV_MODELS} />

        <div className="my-2 border-t border-white/5 mx-2" />
        <div className="px-3 pb-1 text-[0.65rem] font-mono uppercase tracking-widest text-white/30">Observability</div>
        <NavGroup items={NAV_OBSERVABILITY} />

        <div className="my-2 border-t border-white/5 mx-2" />
        <div className="px-3 pb-1 text-[0.65rem] font-mono uppercase tracking-widest text-white/30">System</div>
        <NavGroup items={NAV_SYSTEM} />
      </nav>

      {/* Footer */}
      <div className="px-6 py-4 flex items-center gap-3 border-t border-white/10 shrink-0 bg-[#0e0e0f]">
        <div className="w-2 h-2 rounded-full bg-emerald-500 pulse-dot shrink-0 shadow-[0_0_8px_rgba(16,185,129,0.5)]" />
        <div className="flex flex-col">
          <span className="font-mono text-[0.65rem] uppercase tracking-widest text-white/50">
            System Online
          </span>
          <span className="font-mono text-[0.6rem] text-white/30">
            Connected to DB
          </span>
        </div>
      </div>
    </aside>
  );
}
