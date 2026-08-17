"use client";

import { useEffect, useState, useRef } from "react";
import { Database, Upload, Search, FileText, ChevronRight, Clock, Loader2 } from "lucide-react";
import { api, Dataset } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";

const FILE_TYPES: Record<string, string> = {
  csv: "bg-green-500/10 text-green-400 border-green-500/30",
  xlsx: "bg-blue-500/10 text-blue-400 border-blue-500/30",
  parquet: "bg-purple-500/10 text-purple-400 border-purple-500/30",
  json: "bg-amber-500/10 text-amber-400 border-amber-500/30",
};

function formatBytes(bytes?: number): string {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DatasetsPage() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Dataset | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = () => {
    setLoading(true);
    api.listDatasets()
      .then(r => setDatasets(r.datasets || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  useEffect(() => {
    const unsubUpload = useEventStore.getState().subscribe("dataset.uploaded", () => load());
    const unsubProcess = useEventStore.getState().subscribe("dataset.processed", () => load());
    
    return () => {
      unsubUpload();
      unsubProcess();
    };
  }, []);

  const filtered = datasets.filter(d =>
    d.filename.toLowerCase().includes(search.toLowerCase())
  );

  const handleFileUpload = async (file: File, projectId: string) => {
    setUploading(true);
    try {
      await api.uploadDataset(projectId, file);
      load();
    } catch (e) {
      alert(String(e));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="p-6 space-y-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Database className="w-6 h-6 text-blue-400" /> Datasets
          </h1>
          <p className="text-[var(--text-muted)] text-sm mt-1">{datasets.length} total · supports CSV, XLSX, Parquet, JSON</p>
        </div>
        <button
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
          className="flex items-center gap-2 px-4 py-2 rounded-lg font-semibold text-sm"
          style={{ background: "var(--gradient-accent)" }}
        >
          {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
          Upload Dataset
        </button>
        <input
          ref={fileRef}
          type="file"
          accept=".csv,.xlsx,.parquet,.json"
          className="hidden"
          onChange={e => {
            const file = e.target.files?.[0];
            if (file) {
              const pid = prompt("Enter Project ID to link this dataset:");
              if (pid) handleFileUpload(file, pid);
            }
          }}
        />
      </div>

      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--text-muted)]" />
        <input
          placeholder="Search datasets..."
          value={search}
          onChange={e => setSearch(e.target.value)}
          className="w-full max-w-sm pl-9 pr-4 py-2 rounded-lg border text-sm bg-transparent text-white outline-none"
          style={{ borderColor: "var(--border)" }}
        />
      </div>

      {loading ? (
        <div className="flex justify-center py-16"><Loader2 className="w-8 h-8 animate-spin text-blue-400" /></div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filtered.map(d => (
            <div
              key={d.id}
              onClick={() => setSelected(d)}
              className="glass-card p-5 cursor-pointer hover:border-blue-500/40 transition-all"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-2">
                    <FileText className="w-4 h-4 text-blue-400 shrink-0" />
                    <span className="font-medium text-white text-sm truncate">{d.filename}</span>
                    <span className={`text-xs px-1.5 py-0.5 rounded border uppercase font-mono ${FILE_TYPES[d.file_type] ?? ""}`}>
                      {d.file_type}
                    </span>
                    <span className="text-xs text-[var(--text-muted)] border border-[var(--border)] rounded px-1.5">
                      v{d.version}
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-xs text-[var(--text-muted)]">
                    <div><span className="text-white">{d.row_count?.toLocaleString() ?? "—"}</span> rows</div>
                    <div><span className="text-white">{d.column_count ?? "—"}</span> cols</div>
                    <div><span className="text-white">{formatBytes(d.file_size)}</span></div>
                  </div>
                </div>
                <ChevronRight className="w-4 h-4 text-[var(--text-muted)] shrink-0 mt-1" />
              </div>
              <div className="flex items-center gap-1 mt-3 text-xs text-[var(--text-muted)]">
                <Clock className="w-3 h-3" />
                {new Date(d.created_at).toLocaleDateString()}
                {d.parent_id && (
                  <span className="ml-2 text-blue-400">Updated version</span>
                )}
              </div>
            </div>
          ))}

          {filtered.length === 0 && !loading && (
            <div className="col-span-2 glass-card p-12 text-center">
              <Database className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-3" />
              <p className="text-[var(--text-secondary)]">No datasets yet. Upload your first CSV, Excel, Parquet or JSON file.</p>
            </div>
          )}
        </div>
      )}

      {/* Dataset detail panel */}
      {selected && (
        <div
          className="fixed inset-0 bg-black/50 z-50 flex items-end justify-end"
          onClick={() => setSelected(null)}
        >
          <div
            className="w-full max-w-lg h-full overflow-y-auto p-6 space-y-4"
            style={{ background: "var(--surface)", borderLeft: "1px solid var(--border)" }}
            onClick={e => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-white">{selected.filename}</h2>
              <button onClick={() => setSelected(null)} className="text-[var(--text-muted)] hover:text-white">✕</button>
            </div>
            <div className="space-y-3">
              {[
                ["File type", selected.file_type.toUpperCase()],
                ["Version", `v${selected.version}`],
                ["Rows", selected.row_count?.toLocaleString() ?? "—"],
                ["Columns", String(selected.column_count ?? "—")],
                ["Size", formatBytes(selected.file_size)],
                ["Content hash", selected.content_hash ? selected.content_hash.slice(0, 16) + "…" : "—"],
                ["Project ID", selected.project_id],
                ["Uploaded", new Date(selected.created_at).toLocaleString()],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between text-sm">
                  <span className="text-[var(--text-muted)]">{k}</span>
                  <span className="text-white font-mono text-xs">{v}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
