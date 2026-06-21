"use client";

import { useEffect, useState } from "react";
import { FileText, Download, RefreshCw, Loader2, Calendar, ExternalLink } from "lucide-react";
import { api } from "@/lib/api";

interface Report {
  id: string;
  project_id: string;
  filename: string;
  generated_at: string;
  size_bytes: number;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function ReportsPage() {
  const [reports, setReports] = useState<Report[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [generateProjectId, setGenerateProjectId] = useState("");

  const load = () => {
    setLoading(true);
    api.listReports()
      .then(r => setReports(r.reports || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const generateReport = async () => {
    if (!generateProjectId) return;
    setGenerating(true);
    try {
      await api.generateReport(generateProjectId);
      // Poll for a few seconds then reload
      setTimeout(load, 3000);
    } catch (e) { alert(String(e)); }
    finally { setGenerating(false); }
  };

  return (
    <div className="p-6 space-y-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <FileText className="w-6 h-6 text-blue-400" /> Reports
          </h1>
          <p className="text-[var(--text-muted)] text-sm mt-1">{reports.length} generated reports</p>
        </div>
        <button
          onClick={load}
          className="p-2 rounded-lg border hover:bg-white/5 transition-colors"
          style={{ borderColor: "var(--border)" }}
        >
          <RefreshCw className="w-4 h-4 text-[var(--text-muted)]" />
        </button>
      </div>

      {/* Generate report */}
      <div className="glass-card p-5">
        <h2 className="text-sm font-semibold text-white mb-3">Generate New Report</h2>
        <div className="flex gap-2">
          <input
            placeholder="Enter Project ID..."
            value={generateProjectId}
            onChange={e => setGenerateProjectId(e.target.value)}
            className="flex-1 max-w-sm px-4 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
            style={{ borderColor: "var(--border)" }}
          />
          <button
            onClick={generateReport}
            disabled={generating || !generateProjectId}
            className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold disabled:opacity-50"
            style={{ background: "var(--gradient-accent)" }}
          >
            {generating ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileText className="w-4 h-4" />}
            Generate
          </button>
        </div>
        <p className="text-xs text-[var(--text-muted)] mt-2">
          Generates a full HTML report: objective, data summary, model leaderboard, evaluation metrics, SHAP, deployment, and monitoring.
        </p>
      </div>

      {/* Reports list */}
      {loading ? (
        <div className="flex justify-center py-16"><Loader2 className="w-8 h-8 animate-spin text-blue-400" /></div>
      ) : reports.length === 0 ? (
        <div className="glass-card p-12 text-center">
          <FileText className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-3" />
          <p className="text-[var(--text-secondary)]">No reports yet. Enter a project ID and generate your first report.</p>
        </div>
      ) : (
        <div className="glass-card overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                {["Filename", "Project", "Generated", "Size", "Actions"].map(h => (
                  <th key={h} className="text-left px-4 py-3 text-xs text-[var(--text-muted)] uppercase font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y" style={{ borderColor: "var(--border)" }}>
              {reports.map(r => (
                <tr key={r.id} className="hover:bg-white/3 transition-colors">
                  <td className="px-4 py-3 text-white font-medium">
                    <div className="flex items-center gap-2">
                      <FileText className="w-4 h-4 text-blue-400 shrink-0" />
                      <span className="truncate max-w-48">{r.filename}</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-[var(--text-muted)] font-mono text-xs">{r.project_id.slice(0, 8)}…</td>
                  <td className="px-4 py-3 text-[var(--text-muted)]">
                    <div className="flex items-center gap-1">
                      <Calendar className="w-3 h-3" />
                      {r.generated_at.replace(/_/g, " ").replace("T", " ").slice(0, 16)}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-[var(--text-muted)]">{formatBytes(r.size_bytes)}</td>
                  <td className="px-4 py-3">
                    <a
                      href={api.getReportDownloadUrl(r.filename)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center gap-1 text-blue-400 hover:text-blue-300 transition-colors"
                    >
                      <Download className="w-3.5 h-3.5" />
                      Download
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
