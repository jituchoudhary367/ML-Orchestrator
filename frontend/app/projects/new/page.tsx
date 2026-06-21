"use client";

import { useState, useRef, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import {
  Brain,
  Upload,
  FileText,
  ChevronLeft,
  Rocket,
  Loader2,
  AlertCircle,
  CheckCircle2,
  X,
  Sparkles,
} from "lucide-react";

const EXAMPLE_OBJECTIVES = [
  "Build a customer churn prediction system to identify customers likely to cancel.",
  "Predict house prices based on property features and location.",
  "Detect fraudulent transactions in financial data.",
  "Forecast monthly sales revenue for the next quarter.",
  "Classify customer sentiment from survey responses.",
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
      // Step 1: Create project
      setStep("creating");
      const project = await api.createProject(name.trim(), objective.trim());

      // Step 2: Upload dataset
      setStep("uploading");
      await api.uploadDataset(project.id, file);

      // Step 3: Start pipeline
      setStep("starting");
      await api.startPipeline(project.id);

      // Navigate to live dashboard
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
    starting: "Launching ML pipeline...",
    form: "",
  }[step];

  return (
    <div className="min-h-screen">
      {/* Header */}
      <header className="border-b border-[var(--border)] px-6 py-4 flex items-center gap-4">
        <Link href="/" className="flex items-center gap-2 text-[var(--text-secondary)] hover:text-white transition-colors">
          <ChevronLeft className="w-4 h-4" />
          Back
        </Link>
        <div className="flex items-center gap-3">
          <Brain className="w-5 h-5 text-blue-400" />
          <span className="font-semibold text-white">New ML Project</span>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-6 py-10">
        <div className="mb-8 text-center">
          <div className="inline-flex p-3 rounded-2xl bg-blue-500/10 mb-4">
            <Sparkles className="w-8 h-8 text-blue-400" />
          </div>
          <h1 className="text-3xl font-bold text-white mb-2">Launch Your ML Pipeline</h1>
          <p className="text-[var(--text-secondary)]">
            Upload a CSV and describe your goal — the AI will handle everything else.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Project name */}
          <div className="glass-card p-6 space-y-2">
            <label className="text-sm font-medium text-[var(--text-secondary)]">Project Name</label>
            <input
              id="project-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Churn Prediction Q3 2025"
              disabled={isLoading}
              className="w-full bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg px-4 py-3 text-white placeholder:text-[var(--text-muted)] focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>

          {/* Dataset upload */}
          <div className="glass-card p-6 space-y-3">
            <label className="text-sm font-medium text-[var(--text-secondary)]">
              Dataset <span className="text-xs text-[var(--text-muted)]">(CSV only — MVP)</span>
            </label>

            {file ? (
              <div className="flex items-center gap-3 p-4 rounded-lg bg-green-500/10 border border-green-700">
                <CheckCircle2 className="w-5 h-5 text-green-400 flex-shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="font-medium text-white truncate">{file.name}</p>
                  <p className="text-sm text-[var(--text-secondary)]">
                    {(file.size / 1024).toFixed(0)} KB
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setFile(null)}
                  disabled={isLoading}
                  className="text-[var(--text-muted)] hover:text-red-400 transition-colors"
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
                className={`border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-all
                  ${dragging
                    ? "border-blue-400 bg-blue-500/10"
                    : "border-[var(--border)] hover:border-blue-500 hover:bg-blue-500/5"
                  }`}
              >
                <Upload className="w-8 h-8 text-[var(--text-muted)] mx-auto mb-3" />
                <p className="text-white font-medium">Drop your CSV here or click to browse</p>
                <p className="text-sm text-[var(--text-secondary)] mt-1">
                  Supports CSV files up to 50 MB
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

          {/* Objective */}
          <div className="glass-card p-6 space-y-3">
            <label className="text-sm font-medium text-[var(--text-secondary)]">
              ML Objective <span className="text-xs text-[var(--text-muted)]">(plain English)</span>
            </label>
            <textarea
              id="ml-objective"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              disabled={isLoading}
              rows={4}
              placeholder="Describe what you want to predict or achieve..."
              className="w-full bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg px-4 py-3 text-white placeholder:text-[var(--text-muted)] focus:outline-none focus:border-blue-500 transition-colors resize-none"
            />
            {/* Example prompts */}
            <div className="space-y-1">
              <p className="text-xs text-[var(--text-muted)]">Examples:</p>
              <div className="flex flex-wrap gap-2">
                {EXAMPLE_OBJECTIVES.slice(0, 3).map((ex, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => setObjective(ex)}
                    disabled={isLoading}
                    className="text-xs px-3 py-1.5 rounded-lg bg-[var(--bg-surface)] border border-[var(--border)] text-[var(--text-secondary)] hover:text-white hover:border-blue-500 transition-all text-left"
                  >
                    {ex.slice(0, 50)}…
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Error */}
          {error && (
            <div className="flex items-center gap-3 p-4 rounded-lg bg-red-500/10 border border-red-700 text-red-400">
              <AlertCircle className="w-5 h-5 flex-shrink-0" />
              <p className="text-sm">{error}</p>
            </div>
          )}

          {/* Submit */}
          <button
            id="run-ml-agent"
            type="submit"
            disabled={isLoading}
            className="w-full py-4 rounded-xl font-bold text-lg flex items-center justify-center gap-3 transition-all"
            style={{
              background: isLoading ? "var(--bg-surface)" : "var(--gradient-accent)",
              boxShadow: isLoading ? "none" : "0 0 30px var(--accent-primary-glow)",
              border: isLoading ? "1px solid var(--border)" : "none",
            }}
          >
            {isLoading ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                {stepLabel}
              </>
            ) : (
              <>
                <Rocket className="w-5 h-5" />
                Run ML Agent
              </>
            )}
          </button>
        </form>
      </main>
    </div>
  );
}
