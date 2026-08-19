"use client";

import { useEffect, useState } from "react";
import { FileText, Download, Loader2 } from "lucide-react";
import { api } from "@/lib/api";

interface Report { id: string; project_id: string; report_type: string; created_at: string; file_url?: string; }

export default function ReportsPage() {
  const [reports, setReports] = useState<Report[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.listReports({ limit: 50 })
      .then((r: any) => setReports(r.reports || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="flex flex-col h-full">
      <div className="px-8 py-5 shrink-0" style={{ borderBottom: "1px solid var(--border)" }}>
        <h1 className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>Reports</h1>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
          {reports.length} generated · pipeline, evaluation, drift
        </p>
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6">
        {loading ? (
          <div className="space-y-2">{[...Array(4)].map((_, i) => <div key={i} className="skeleton h-12 rounded" />)}</div>
        ) : reports.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 text-center">
            <FileText className="w-8 h-8 mb-3" style={{ color: "var(--text-faint)" }} />
            <p className="text-base font-light" style={{ color: "var(--text-secondary)" }}>No reports yet.</p>
            <p className="text-sm mt-1" style={{ color: "var(--text-muted)" }}>
              Reports are generated automatically when pipelines complete.
            </p>
          </div>
        ) : (
          <div className="rounded border overflow-hidden" style={{ borderColor: "var(--border)", background: "var(--bg-surface)" }}>
            <div
              className="grid grid-cols-[1fr_auto_auto_auto] gap-4 px-4 py-2 text-[0.6rem] font-mono uppercase tracking-widest"
              style={{ color: "var(--text-faint)", borderBottom: "1px solid var(--border)", background: "var(--bg-base)", letterSpacing: "0.10em" }}
            >
              <span>Report</span>
              <span>Type</span>
              <span>Project</span>
              <span>Generated</span>
            </div>
            {reports.map((r, i) => (
              <div
                key={r.id}
                className="grid grid-cols-[1fr_auto_auto_auto] gap-4 items-center px-4 py-3 hover:bg-white/3 transition-colors group"
                style={{ borderBottom: i < reports.length - 1 ? "1px solid var(--border-subtle)" : "none" }}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <FileText className="w-3.5 h-3.5 shrink-0" style={{ color: "var(--text-faint)" }} />
                  <span className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                    {r.report_type.replace(/_/g, " ")} Report
                  </span>
                </div>
                <span
                  className="font-mono text-[0.6rem] uppercase px-1.5 py-0.5 rounded border"
                  style={{ color: "var(--accent)", borderColor: "var(--border-strong)", background: "var(--accent-dim)" }}
                >
                  {r.report_type}
                </span>
                <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
                  {r.project_id.slice(0, 10)}…
                </span>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[0.65rem]" style={{ color: "var(--text-faint)" }}>
                    {new Date(r.created_at).toLocaleDateString()}
                  </span>
                  {r.file_url && (
                    <a
                      href={r.file_url} target="_blank" rel="noopener noreferrer"
                      className="opacity-0 group-hover:opacity-100 transition-opacity"
                      style={{ color: "var(--accent)" }}
                    >
                      <Download className="w-3.5 h-3.5" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
