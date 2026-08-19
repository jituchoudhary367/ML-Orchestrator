import * as React from "react"
import { FolderKanban, AlertCircle, Database, GitBranch, FlaskConical, Brain, Rocket, Activity, FileText, Settings, LucideIcon } from "lucide-react"

import { cn } from "@/lib/utils"

interface EmptyStateProps extends React.HTMLAttributes<HTMLDivElement> {
  icon?: LucideIcon
  title: string
  description: string
  action?: React.ReactNode
}

export function EmptyState({
  icon: Icon = FolderKanban,
  title,
  description,
  action,
  className,
  ...props
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex min-h-[400px] flex-col items-center justify-center rounded-lg border border-dashed border-white/10 bg-white/5 p-8 text-center animate-in fade-in-50",
        className
      )}
      {...props}
    >
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-white/5">
        <Icon className="h-6 w-6 text-white/40" aria-hidden="true" />
      </div>
      <h3 className="mt-4 text-sm font-semibold text-white/90">{title}</h3>
      <p className="mt-2 text-sm text-white/50 max-w-sm">{description}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  )
}
