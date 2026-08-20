"use client";

import { useEffect, useState, useRef } from "react";
import { Database, Upload, Search, FileText, ChevronRight, Clock, Loader2, X, HardDrive, Calendar } from "lucide-react";
import { api, Dataset } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";
import React from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow
} from "@/components/ui/table";
import { formatDuration, cn } from "@/lib/utils";

function formatBytes(bytes?: number): string {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function FileTypeBadge({ type }: { type: string }) {
  const normalized = type.toLowerCase();
  if (normalized.includes("csv")) return <Badge variant="success" className="uppercase text-[0.65rem]">CSV</Badge>;
  if (normalized.includes("xlsx") || normalized.includes("xls")) return <Badge variant="default" className="uppercase text-[0.65rem]">XLSX</Badge>;
  if (normalized.includes("parquet")) return <Badge className="uppercase text-[0.65rem] bg-purple-500/10 text-purple-500 hover:bg-purple-500/20">PRQT</Badge>;
  if (normalized.includes("json")) return <Badge variant="warning" className="uppercase text-[0.65rem]">JSON</Badge>;
  return <Badge variant="secondary" className="uppercase text-[0.65rem]">{type.substring(0, 4)}</Badge>;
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
    const unsubUpload  = useEventStore.getState().subscribe("dataset.uploaded",  () => load());
    const unsubProcess = useEventStore.getState().subscribe("dataset.processed", () => load());
    return () => { unsubUpload(); unsubProcess(); };
  }, []);

  const filtered = datasets.filter(d =>
    d.filename.toLowerCase().includes(search.toLowerCase())
  );

  const handleFileUpload = async (file: File, projectId: string) => {
    setUploading(true);
    try {
      await api.uploadDataset(projectId, file);
      load();
    } catch (e) { alert(String(e)); }
    finally { setUploading(false); }
  };

  return (
    <div className="flex flex-col h-full relative">
      {/* Header */}
      <div className="px-8 py-5 flex items-start justify-between shrink-0 border-b border-white/10">
        <div>
          <h1 className="text-xl font-semibold text-white/90">Datasets</h1>
          <p className="text-xs mt-0.5 font-mono text-white/50">
            {datasets.length} assets · CSV · XLSX · Parquet · JSON
          </p>
        </div>
        <Button 
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
        >
          {uploading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Upload className="w-4 h-4 mr-2" />}
          Upload Dataset
        </Button>
        <input
          ref={fileRef} type="file" accept=".csv,.xlsx,.parquet,.json" className="hidden"
          onChange={e => {
            const file = e.target.files?.[0];
            if (file) {
              const pid = prompt("Enter Project ID to link this dataset:");
              if (pid) handleFileUpload(file, pid);
            }
          }}
        />
      </div>

      {/* Search & Filters */}
      <div className="px-8 py-4 flex items-center justify-between border-b border-white/10 shrink-0">
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-white/40" />
          <input
            placeholder="Search datasets..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="pl-9 pr-3 py-1.5 text-sm rounded-md w-72 bg-white/5 border border-white/10 text-white/90 focus:outline-none focus:ring-2 focus:ring-orange-500/50 transition-all"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6">
        {loading ? (
          <div className="space-y-3">
            {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={Database}
            title={search ? "No datasets match your search" : "No datasets found"}
            description={search ? "Try a different search term" : "Upload your first CSV, Excel, Parquet, or JSON file to start."}
            action={
              !search ? (
                <Button onClick={() => fileRef.current?.click()} disabled={uploading}>
                  <Upload className="w-4 h-4 mr-2" /> Upload File
                </Button>
              ) : (
                <Button variant="outline" onClick={() => setSearch("")}>Clear Search</Button>
              )
            }
          />
        ) : (
          <div className="rounded-lg border border-white/10 bg-[#0A0A0A]/80 shadow-sm overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-20">Type</TableHead>
                  <TableHead>Filename</TableHead>
                  <TableHead>Rows</TableHead>
                  <TableHead>Cols</TableHead>
                  <TableHead>Size</TableHead>
                  <TableHead>Uploaded</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((d) => (
                  <TableRow 
                    key={d.id} 
                    className="cursor-pointer group"
                    onClick={() => setSelected(d)}
                  >
                    <TableCell>
                      <FileTypeBadge type={d.file_type} />
                    </TableCell>
                    <TableCell>
                      <div className="font-medium text-white/90 group-hover:text-orange-500 transition-colors">
                        {d.filename}
                      </div>
                      <div className="font-mono text-[0.65rem] text-white/40 mt-1">
                        v{d.version} · Project: {d.project_id.slice(0, 8)}…
                      </div>
                    </TableCell>
                    <TableCell className="font-mono text-xs text-white/60">
                      {d.row_count?.toLocaleString() ?? "—"}
                    </TableCell>
                    <TableCell className="font-mono text-xs text-white/60">
                      {d.column_count ?? "—"}
                    </TableCell>
                    <TableCell className="font-mono text-xs text-white/60">
                      {formatBytes(d.file_size)}
                    </TableCell>
                    <TableCell>
                      <span className="text-xs text-white/50 flex items-center gap-1.5">
                        <Calendar className="w-3 h-3" />
                        {new Date(d.created_at).toLocaleDateString()}
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>

      {/* Detail panel overlay */}
      {selected && (
        <>
          <div 
            className="fixed inset-0 bg-black/60 backdrop-blur-sm z-40 transition-opacity" 
            onClick={() => setSelected(null)}
          />
          <div 
            className="fixed inset-y-0 right-0 w-full max-w-sm bg-[#0e0e0f] border-l border-white/10 shadow-2xl z-50 flex flex-col transform transition-transform animate-in slide-in-from-right"
          >
            <div className="p-6 border-b border-white/10 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-white/90 truncate pr-4" title={selected.filename}>
                  {selected.filename}
                </h2>
                <p className="font-mono text-[0.65rem] mt-1 text-white/50">
                  Dataset Detail
                </p>
              </div>
              <Button variant="ghost" size="icon" onClick={() => setSelected(null)} className="shrink-0 h-8 w-8 text-white/50 hover:text-white">
                <X className="w-4 h-4" />
              </Button>
            </div>
            
            <div className="flex-1 overflow-y-auto p-6">
              <Card className="bg-white/[0.02]">
                <CardContent className="p-0 divide-y divide-white/5">
                  {[
                    ["File type", selected.file_type.toUpperCase()],
                    ["Version",   `v${selected.version}`],
                    ["Rows",      selected.row_count?.toLocaleString() ?? "—"],
                    ["Columns",   String(selected.column_count ?? "—")],
                    ["Size",      formatBytes(selected.file_size)],
                    ["Hash",      selected.content_hash ? selected.content_hash.slice(0, 16) + "…" : "—"],
                    ["Project",   selected.project_id],
                    ["Uploaded",  new Date(selected.created_at).toLocaleString()],
                  ].map(([k, v]) => (
                    <div key={k} className="flex justify-between items-center px-4 py-3">
                      <span className="text-xs text-white/50">{k}</span>
                      <span className="font-mono text-xs text-white/90 max-w-[200px] truncate" title={String(v)}>{v}</span>
                    </div>
                  ))}
                </CardContent>
              </Card>

              <div className="mt-6 flex justify-end gap-3">
                <Button variant="outline" className="w-full" onClick={() => setSelected(null)}>
                  Close
                </Button>
                <a href={`/api/v1/datasets/${selected.id}/download`} download className="block">
                  <Button className="w-full" type="button">
                    <HardDrive className="w-4 h-4 mr-2" /> Download
                  </Button>
                </a>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
