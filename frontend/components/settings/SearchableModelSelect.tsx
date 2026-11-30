"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Search, Sparkles, X, Check } from "lucide-react";
import type { LLMModelMetadata } from "@/lib/api";

interface SearchableModelSelectProps {
  models: LLMModelMetadata[];
  value: string;
  onChange: (modelId: string) => void;
  loading?: boolean;
  disabled?: boolean;
  placeholder?: string;
  emptyMessage?: string;
}

type GroupKey = "recommended" | "free" | "production" | "paid" | "preview" | "other";

const GROUP_LABELS: Record<GroupKey, string> = {
  recommended: "Recommended",
  free: "Free",
  production: "Production",
  paid: "Paid",
  preview: "Preview",
  other: "Other",
};

const GROUP_ORDER: GroupKey[] = [
  "recommended",
  "free",
  "production",
  "paid",
  "preview",
  "other",
];

function formatContextLength(ctx?: number | null): string | null {
  if (!ctx || ctx <= 0) return null;
  if (ctx >= 1_000_000) {
    const val = ctx / 1_000_000;
    return `${Number.isInteger(val) ? val : val.toFixed(1)}M ctx`;
  }
  if (ctx >= 1_000) {
    return `${Math.round(ctx / 1_000)}k ctx`;
  }
  return `${ctx} ctx`;
}

function resolvePrimaryGroup(model: LLMModelMetadata): GroupKey {
  if (model.is_recommended || model.category === "recommended") {
    return "recommended";
  }
  if (model.is_free || model.category === "free") {
    return "free";
  }
  if (model.is_preview || model.category === "preview") {
    return "preview";
  }
  if (model.category === "paid") {
    return "paid";
  }
  if (model.category === "production") {
    return "production";
  }
  return "other";
}

export function SearchableModelSelect({
  models,
  value,
  onChange,
  loading = false,
  disabled = false,
  placeholder = "Search and select a model...",
  emptyMessage = "No models available for this provider yet.",
}: SearchableModelSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const containerRef = useRef<HTMLDivElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const handleOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, []);

  useEffect(() => {
    if (open) {
      setTimeout(() => searchInputRef.current?.focus(), 0);
    } else {
      setQuery("");
    }
  }, [open]);

  const dedupedModels = useMemo(() => {
    const seen = new Set<string>();
    const list: LLMModelMetadata[] = [];
    for (const m of models) {
      if (!m.id || seen.has(m.id)) continue;
      seen.add(m.id);
      list.push(m);
    }
    return list;
  }, [models]);

  const selectedModel = useMemo(
    () => dedupedModels.find((m) => m.id === value) ?? null,
    [dedupedModels, value]
  );

  const filteredModels = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return dedupedModels;
    return dedupedModels.filter((m) => {
      const haystack = [
        m.id,
        m.name,
        m.category,
        m.owned_by ?? "",
        m.is_free ? "free" : "",
        m.is_preview ? "preview" : "",
        m.is_recommended ? "recommended" : "",
        ...(m.modalities ?? []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [dedupedModels, query]);

  const groupedSections = useMemo(() => {
    const buckets: Record<GroupKey, LLMModelMetadata[]> = {
      recommended: [],
      free: [],
      production: [],
      paid: [],
      preview: [],
      other: [],
    };
    for (const m of filteredModels) {
      buckets[resolvePrimaryGroup(m)].push(m);
    }
    return GROUP_ORDER.filter((key) => buckets[key].length > 0).map((key) => ({
      key,
      label: GROUP_LABELS[key],
      items: buckets[key],
    }));
  }, [filteredModels]);

  return (
    <div ref={containerRef} className="relative w-full">
      <button
        type="button"
        disabled={disabled}
        aria-expanded={open}
        aria-haspopup="listbox"
        onClick={() => !disabled && setOpen((prev) => !prev)}
        className="w-full px-3 py-2 rounded text-left text-sm flex items-center justify-between gap-2 outline-none transition-colors"
        style={{
          background: "var(--bg-input)",
          border: `1px solid ${open ? "var(--accent)" : "var(--border)"}`,
          color: value ? "var(--text-primary)" : "var(--text-muted)",
          opacity: disabled ? 0.65 : 1,
          cursor: disabled ? "not-allowed" : "pointer",
        }}
      >
        <div className="min-w-0 flex-1 flex items-center gap-2 flex-wrap">
          {selectedModel ? (
            <>
              <span className="truncate font-medium" style={{ color: "var(--text-primary)" }}>
                {selectedModel.name}
              </span>
              <span className="text-xs font-mono truncate" style={{ color: "var(--text-faint)" }}>
                {selectedModel.id}
              </span>
              {selectedModel.is_free && (
                <span
                  className="text-[0.65rem] px-1.5 py-0.5 rounded font-medium"
                  style={{ background: "rgba(16,185,129,0.12)", color: "var(--status-done)" }}
                >
                  Free
                </span>
              )}
              {selectedModel.is_preview && (
                <span
                  className="text-[0.65rem] px-1.5 py-0.5 rounded font-medium"
                  style={{ background: "rgba(245,158,11,0.14)", color: "#f59e0b" }}
                >
                  Preview
                </span>
              )}
              {formatContextLength(selectedModel.context_length) && (
                <span
                  className="text-[0.65rem] px-1.5 py-0.5 rounded"
                  style={{ background: "var(--bg-surface)", color: "var(--text-muted)", border: "1px solid var(--border)" }}
                >
                  {formatContextLength(selectedModel.context_length)}
                </span>
              )}
            </>
          ) : value ? (
            <span className="truncate font-mono text-xs" style={{ color: "var(--text-primary)" }}>
              {value}
            </span>
          ) : (
            <span className="truncate">
              {loading ? "Loading models..." : placeholder}
            </span>
          )}
        </div>
        <ChevronDown
          className={`w-4 h-4 shrink-0 transition-transform ${open ? "rotate-180" : ""}`}
          style={{ color: "var(--text-muted)" }}
        />
      </button>

      {open && (
        <div
          className="absolute z-50 left-0 right-0 mt-1.5 rounded border shadow-xl overflow-hidden"
          style={{
            background: "var(--bg-surface)",
            borderColor: "var(--border)",
          }}
        >
          {/* Search Input */}
          <div
            className="p-2 border-b flex items-center gap-2"
            style={{ borderColor: "var(--border)", background: "var(--bg-input)" }}
          >
            <Search className="w-3.5 h-3.5 shrink-0" style={{ color: "var(--text-muted)" }} />
            <input
              ref={searchInputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search model name, ID, free, preview..."
              className="w-full bg-transparent text-xs outline-none"
              style={{ color: "var(--text-primary)" }}
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                className="p-0.5 rounded hover:opacity-80"
                style={{ color: "var(--text-muted)" }}
                aria-label="Clear search"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* Grouped Option List */}
          <div role="listbox" className="max-h-72 overflow-y-auto py-1">
            {loading && dedupedModels.length === 0 ? (
              <div className="px-3 py-6 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                Fetching models from provider catalog...
              </div>
            ) : groupedSections.length === 0 ? (
              <div className="px-3 py-6 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                {query ? `No models matched "${query}".` : emptyMessage}
              </div>
            ) : (
              groupedSections.map((section) => (
                <div key={section.key} className="mb-1 last:mb-0">
                  <div
                    className="px-3 py-1 text-[0.65rem] font-semibold uppercase tracking-wider sticky top-0"
                    style={{
                      background: "var(--bg-surface)",
                      color: "var(--text-faint)",
                      borderBottom: "1px solid var(--border-subtle)",
                    }}
                  >
                    {section.label} ({section.items.length})
                  </div>
                  {section.items.map((model) => {
                    const isSelected = model.id === value;
                    const ctxLabel = formatContextLength(model.context_length);
                    const hasVision = model.modalities?.includes("image");
                    const pricingLabel =
                      model.pricing?.display && !model.is_free ? model.pricing.display : null;

                    return (
                      <button
                        key={model.id}
                        type="button"
                        role="option"
                        aria-selected={isSelected}
                        onClick={() => {
                          onChange(model.id);
                          setOpen(false);
                        }}
                        className="w-full px-3 py-2 text-left flex items-start justify-between gap-2 transition-colors hover:bg-white/5"
                        style={{
                          background: isSelected ? "var(--accent-dim)" : "transparent",
                        }}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span
                              className="text-xs font-medium truncate"
                              style={{ color: isSelected ? "var(--accent)" : "var(--text-primary)" }}
                            >
                              {model.name}
                            </span>
                            {model.is_recommended && (
                              <span
                                className="inline-flex items-center gap-0.5 text-[0.625rem] px-1.5 py-0.5 rounded font-medium"
                                style={{ background: "var(--accent-dim)", color: "var(--accent)" }}
                              >
                                <Sparkles className="w-2.5 h-2.5" /> Recommended
                              </span>
                            )}
                            {model.is_free && (
                              <span
                                className="text-[0.625rem] px-1.5 py-0.5 rounded font-medium"
                                style={{ background: "rgba(16,185,129,0.12)", color: "var(--status-done)" }}
                              >
                                Free
                              </span>
                            )}
                            {!model.is_free && pricingLabel && (
                              <span
                                className="text-[0.625rem] px-1.5 py-0.5 rounded"
                                style={{
                                  background: "var(--bg-input)",
                                  color: "var(--text-muted)",
                                  border: "1px solid var(--border)",
                                }}
                              >
                                {pricingLabel}
                              </span>
                            )}
                            {model.is_preview && (
                              <span
                                className="text-[0.625rem] px-1.5 py-0.5 rounded font-medium"
                                style={{ background: "rgba(245,158,11,0.14)", color: "#f59e0b" }}
                              >
                                Preview
                              </span>
                            )}
                            {model.is_deprecated && (
                              <span
                                className="text-[0.625rem] px-1.5 py-0.5 rounded font-medium"
                                style={{ background: "rgba(239,68,68,0.12)", color: "var(--status-blocked)" }}
                              >
                                Deprecated
                              </span>
                            )}
                            {ctxLabel && (
                              <span
                                className="text-[0.625rem] px-1.5 py-0.5 rounded"
                                style={{
                                  background: "var(--bg-input)",
                                  color: "var(--text-faint)",
                                  border: "1px solid var(--border)",
                                }}
                              >
                                {ctxLabel}
                              </span>
                            )}
                            {hasVision && (
                              <span
                                className="text-[0.625rem] px-1.5 py-0.5 rounded"
                                style={{ background: "var(--bg-input)", color: "var(--text-faint)" }}
                              >
                                Vision
                              </span>
                            )}
                          </div>
                          <div
                            className="text-[0.68rem] font-mono truncate mt-0.5"
                            style={{ color: "var(--text-faint)" }}
                          >
                            {model.id}
                          </div>
                        </div>
                        {isSelected && (
                          <Check className="w-3.5 h-3.5 shrink-0 mt-0.5" style={{ color: "var(--accent)" }} />
                        )}
                      </button>
                    );
                  })}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
