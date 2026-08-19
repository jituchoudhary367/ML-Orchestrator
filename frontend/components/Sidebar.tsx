"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, FolderKanban, Database, GitBranch,
  FlaskConical, Brain, Rocket, Activity, FileText, Settings,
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

const NAV_SYSTEM = [
  { label: "Reports",     href: "/reports",       icon: FileText },
  { label: "Settings",    href: "/settings",      icon: Settings },
];

function NavGroup({ items }: { items: typeof NAV_PRIMARY }) {
  const pathname = usePathname();
  return (
    <>
      {items.map(({ label, href, icon: Icon }) => {
        const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            className={cn(
              "group flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-all duration-150 border-l-2",
              active 
                ? "bg-orange-500/10 border-orange-500 text-white" 
                : "border-transparent text-white/50 hover:bg-white/5 hover:text-white/80"
            )}
          >
            <Icon
              className={cn(
                "w-4 h-4 shrink-0 transition-colors duration-150",
                active ? "text-orange-500" : "text-white/40 group-hover:text-white/70"
              )}
            />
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
      <div className="px-6 py-5 flex items-center gap-3 border-b border-white/10 shrink-0">
        {/* Mark */}
        <div className="w-8 h-8 flex items-center justify-center rounded-md bg-orange-500 text-[#0A0A0A] shrink-0 shadow-[0_0_15px_rgba(249,115,22,0.3)]">
          <svg width="16" height="16" viewBox="0 0 14 14" fill="none">
            <rect x="1" y="1" width="5" height="5" fill="currentColor" opacity="0.9"/>
            <rect x="8" y="1" width="5" height="5" fill="currentColor" opacity="0.5"/>
            <rect x="1" y="8" width="5" height="5" fill="currentColor" opacity="0.5"/>
            <rect x="8" y="8" width="5" height="5" fill="currentColor" opacity="0.9"/>
          </svg>
        </div>
        <div>
          <div className="leading-none font-bold text-xs tracking-widest uppercase text-white/90">
            ML Orchestrator
          </div>
          <div className="text-[0.65rem] mt-1 font-mono uppercase tracking-widest text-orange-500 font-semibold">
            AI Platform
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-6 overflow-y-auto space-y-1">
        <div className="px-3 pb-2 text-[0.65rem] font-mono uppercase tracking-widest text-white/30">Workspace</div>
        <NavGroup items={NAV_PRIMARY} />

        <div className="my-6 border-t border-white/5 mx-2" />
        <div className="px-3 pb-2 text-[0.65rem] font-mono uppercase tracking-widest text-white/30">Lifecycle</div>
        <NavGroup items={NAV_MODELS} />

        <div className="my-6 border-t border-white/5 mx-2" />
        <div className="px-3 pb-2 text-[0.65rem] font-mono uppercase tracking-widest text-white/30">System</div>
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
