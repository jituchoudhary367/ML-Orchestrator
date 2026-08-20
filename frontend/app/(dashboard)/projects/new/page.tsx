"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import {
  Upload,
  ChevronLeft,
  Rocket,
  Loader2,
  AlertCircle,
  CheckCircle2,
  X,
} from "lucide-react";


const EXAMPLE_OBJECTIVES = [
  "Predict customer churn based on usage patterns",
  "Forecast monthly sales revenue",
  "Detect fraudulent transactions",
];

export default function NewProjectPage() {
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);

  const [name, setName] = useState("");
  const [objective, setObjective] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [step, setStep] = useState<"form" | "creating" | "uploading" | "starting">("form");
  const [error, setError] = useState<string | null>(null);

  const [hasLlmKey, setHasLlmKey] = useState<boolean | null>(null);

  useEffect(() => {
    api.getLLMSettings().then(res => {
      setHasLlmKey(!!res.has_key);
    }).catch(console.error);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files[0];
    if (f && f.name.endsWith(".csv")) {
      setFile(f);
      setError(null);
    } else {
      setError("Only CSV files are supported in this MVP.");
    }
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!name.trim()) return setError("Please enter a project name.");
    if (!objective.trim()) return setError("Please describe your ML objective.");
    if (!file) return setError("Please upload a CSV dataset.");

    try {
      setStep("creating");
      const project = await api.createProject(name.trim(), objective.trim());

      setStep("uploading");
      await api.uploadDataset(project.id, file);

      setStep("starting");
      await api.startPipeline(project.id);

      router.push(`/projects/${project.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setStep("form");
    }
  };

  const isLoading = step !== "form";
  const stepLabel = {
    creating: "Creating project...",
    uploading: "Uploading dataset...",
    starting: "Launching pipeline...",
    form: "",
  }[step];

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="px-8 py-5 shrink-0 border-b border-white/10 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Link href="/projects" className="text-white/50 hover:text-white transition-colors">
            <ChevronLeft className="w-5 h-5" />
          </Link>
          <div>
            <h1 className="text-xl font-semibold text-white/90">New ML Project</h1>
            <p className="text-xs mt-0.5 text-white/50">Launch an automated ML pipeline</p>
          </div>
        </div>
      </div>

      <main className="flex-1 overflow-y-auto px-8 py-8 max-w-3xl w-full mx-auto">
        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="bg-[#0e0e0f] border border-white/10 rounded-xl overflow-hidden">
            <div className="p-6 space-y-6">
              
              {/* Project name */}
              <div className="space-y-2">
                <label className="text-xs font-semibold text-white/70 uppercase tracking-widest">Project Name</label>
                <input
                  id="project-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Churn Prediction Q3 2025"
                  disabled={isLoading}
                  className="w-full bg-[#0e0e0f] border border-white/10 rounded-md px-4 py-2.5 text-sm text-white placeholder:text-white/20 focus:outline-none focus:border-orange-500/50 transition-colors"
                />
              </div>

              {/* Objective */}
              <div className="space-y-2">
                <label className="text-xs font-semibold text-white/70 uppercase tracking-widest flex items-center justify-between">
                  <span>ML Objective</span>
                  <span className="text-[10px] text-white/30 font-mono">PLAIN ENGLISH</span>
                </label>
                <textarea
                  id="ml-objective"
                  value={objective}
                  onChange={(e) => setObjective(e.target.value)}
                  disabled={isLoading}
                  rows={3}
                  placeholder="Describe what you want to predict or achieve..."
                  className="w-full bg-[#0e0e0f] border border-white/10 rounded-md px-4 py-2.5 text-sm text-white placeholder:text-white/20 focus:outline-none focus:border-orange-500/50 transition-colors resize-none"
                />
                
                {/* Example prompts */}
                <div className="flex flex-wrap gap-2 pt-1">
                  {EXAMPLE_OBJECTIVES.map((ex, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => setObjective(ex)}
                      disabled={isLoading}
                      className="text-[10px] px-2.5 py-1 rounded-md bg-white/[0.02] border border-white/5 text-white/40 hover:text-white/80 hover:bg-white/[0.05] hover:border-white/20 transition-all text-left truncate max-w-[200px]"
                    >
                      {ex}
                    </button>
                  ))}
                </div>
              </div>

              {/* Dataset upload */}
              <div className="space-y-2 pt-2">
                <label className="text-xs font-semibold text-white/70 uppercase tracking-widest flex items-center justify-between">
                  <span>Dataset</span>
                  <span className="text-[10px] text-white/30 font-mono">CSV ONLY</span>
                </label>

                {file ? (
                  <div className="flex items-center justify-between p-4 rounded-md bg-emerald-500/5 border border-emerald-500/20">
                    <div className="flex items-center gap-3">
                      <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                      <div>
                        <p className="text-sm font-medium text-white/90">{file.name}</p>
                        <p className="text-[10px] text-white/40 font-mono mt-0.5">
                          {(file.size / 1024).toFixed(0)} KB
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setFile(null)}
                      disabled={isLoading}
                      className="p-2 text-white/30 hover:text-red-400 hover:bg-red-500/10 rounded-md transition-colors"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                ) : (
                  <div
                    onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={handleDrop}
                    onClick={() => fileRef.current?.click()}
                    className={`border border-dashed rounded-md p-8 text-center cursor-pointer transition-all
                      ${dragging
                        ? "border-orange-500 bg-orange-500/10"
                        : "border-white/10 hover:border-orange-500/50 hover:bg-orange-500/5 bg-[#0e0e0f]"
                      }`}
                  >
                    <Upload className="w-6 h-6 text-white/20 mx-auto mb-3" />
                    <p className="text-sm text-white/70 font-medium">Click to browse or drop CSV</p>
                    <p className="text-[10px] font-mono text-white/30 mt-1 uppercase tracking-wider">
                      Up to 50 MB
                    </p>
                    <input
                      ref={fileRef}
                      type="file"
                      accept=".csv"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) { setFile(f); setError(null); }
                      }}
                    />
                  </div>
                )}
              </div>

            </div>
          </div>

          {/* Error */}
          {error && (
            <div className="flex items-center gap-3 p-3 rounded-md bg-red-500/10 border border-red-500/20 text-red-500 text-sm">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <p>{error}</p>
            </div>
          )}

          {/* LLM Key Warning */}
          {hasLlmKey === false && (
            <div className="flex items-center justify-between p-4 rounded-xl border border-orange-500/30 bg-orange-500/5">
              <div className="flex items-center gap-3 text-orange-500">
                <AlertCircle className="w-5 h-5 flex-shrink-0" />
                <div>
                  <p className="text-sm font-medium">LLM Configuration Required</p>
                  <p className="text-xs text-orange-500/70 mt-0.5">You must configure an AI Provider to run the ML Agent.</p>
                </div>
              </div>
              <Link href="/settings" className="px-3 py-1.5 rounded-md text-xs font-medium bg-orange-500/20 hover:bg-orange-500/30 text-orange-500 transition-colors">
                Settings
              </Link>
            </div>
          )}

          {/* Submit */}
          <button
            id="run-ml-agent"
            type="submit"
            disabled={isLoading || hasLlmKey === false}
            className={`w-full group flex items-center justify-center gap-[2px] transition-all ${
              isLoading || hasLlmKey === false
                ? "opacity-50 cursor-not-allowed"
                : ""
            }`}
          >
            <div className={`h-14 flex items-center justify-center rounded-l-xl [clip-path:polygon(0_0,100%_0,calc(100%-16px)_100%,0_100%)] pr-8 pl-6 flex-1 text-sm font-semibold tracking-wide transition-all ${
              isLoading || hasLlmKey === false
                ? "bg-white/5 text-white/40"
                : "bg-orange-500 hover:bg-orange-600 text-[#0a0a0a]"
            }`}>
              {isLoading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin mr-2 inline" />
                  {stepLabel}
                </>
              ) : (
                "LAUNCH PIPELINE"
              )}
            </div>
            
            <div className={`h-14 flex items-center justify-center rounded-r-xl [clip-path:polygon(16px_0,100%_0,100%_100%,0_100%)] pl-6 pr-6 transition-all ${
              isLoading || hasLlmKey === false
                ? "bg-white/5 text-white/40"
                : "bg-orange-500 hover:bg-orange-600 text-[#0a0a0a] group-hover:translate-x-0.5"
            }`}>
              <Rocket className="w-5 h-5" />
            </div>
          </button>
        </form>
      </main>
    </div>
  );
}
