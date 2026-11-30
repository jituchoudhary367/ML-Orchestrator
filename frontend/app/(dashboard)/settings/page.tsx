"use client";

import { useCallback, useEffect, useState } from "react";
import { User, Key, Bell, Shield, Copy, Check, Loader2, Users, Brain, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, type LLMModelMetadata } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { SearchableModelSelect } from "@/components/settings/SearchableModelSelect";
import React from "react";

type Tab = "profile" | "team" | "api" | "llm" | "notifications";

const LLM_PROVIDERS = [
  { id: "openrouter", label: "OpenRouter", keyPlaceholder: "sk-or-v1-..." },
  { id: "groq", label: "Groq", keyPlaceholder: "gsk_..." },
  { id: "openai", label: "OpenAI", keyPlaceholder: "sk-..." },
  { id: "anthropic", label: "Anthropic", keyPlaceholder: "sk-ant-..." },
  { id: "google", label: "Google (Gemini)", keyPlaceholder: "AIza..." },
  { id: "ollama", label: "Ollama (Local)", keyPlaceholder: "" },
] as const;

export default function SettingsPage() {
  const { user, isAdmin, isTeamLead, updateUser } = useAuth();
  const [tab, setTab] = useState<Tab>("profile");
  const [name, setName] = useState(user?.name ?? "");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  
  useEffect(() => {
    if (user?.name) {
      setName(user.name);
    }
  }, [user?.name]);
  
  // API Key tab state
  const [apiKey, setApiKey] = useState<string | null>(null);
  const [generatingKey, setGeneratingKey] = useState(false);
  const [copied, setCopied] = useState(false);
  
  // LLM Settings tab state (per-provider draft preservation)
  const [llmProvider, setLlmProvider] = useState("openrouter");
  const [savedLlmProvider, setSavedLlmProvider] = useState<string | null>(null);
  const [hasLlmKey, setHasLlmKey] = useState(false);
  const [providerApiKeys, setProviderApiKeys] = useState<Record<string, string>>({});
  const [providerModels, setProviderModels] = useState<Record<string, string>>({});
  const [providerCustomFlags, setProviderCustomFlags] = useState<Record<string, boolean>>({});
  const [providerCatalogs, setProviderCatalogs] = useState<Record<string, LLMModelMetadata[]>>({});
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [catalogWarnings, setCatalogWarnings] = useState<string[]>([]);
  const [fetchingModels, setFetchingModels] = useState(false);
  const [llmSaving, setLlmSaving] = useState(false);
  const [llmMessage, setLlmMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const activeProviderMeta = LLM_PROVIDERS.find((p) => p.id === llmProvider) ?? LLM_PROVIDERS[0];
  const activeApiKey = providerApiKeys[llmProvider] ?? "";
  const activeHasSavedKey = Boolean(hasLlmKey && savedLlmProvider === llmProvider);
  const activeModel = providerModels[llmProvider] ?? "";
  const activeIsCustom = Boolean(providerCustomFlags[llmProvider]);
  const activeCatalog = providerCatalogs[llmProvider] ?? [];

  const [teamMembers, setTeamMembers] = useState<{id: string; name: string; email: string; role: string}[]>([]);
  const [notifPrefs, setNotifPrefs] = useState({ in_app: true, email: false, slack: false });
  const [slackWebhook, setSlackWebhook] = useState("");

  useEffect(() => {
    if (isAdmin || isTeamLead) {
      api.listUsers().then(users => setTeamMembers(users as typeof teamMembers)).catch(() => {});
    }
    // Load saved BYOK LLM settings
    api.getLLMSettings().then(data => {
      const normalized = data.llm_provider === "gemini" ? "google" : data.llm_provider;
      if (normalized) {
        setLlmProvider(normalized);
        setSavedLlmProvider(normalized);
        if (data.llm_model) {
          setProviderModels(prev => ({ ...prev, [normalized]: data.llm_model as string }));
        }
      }
      setHasLlmKey(!!data.has_key);
    }).catch(console.error);
  }, [isAdmin, isTeamLead]);

  const saveProfile = async () => {
    setSaving(true);
    try {
      const res = await api.updateMe({ name, notification_prefs: notifPrefs });
      if (res && res.user) {
        updateUser(res.user);
      } else {
        updateUser({ name });
      }
      setSaved(true); setTimeout(() => setSaved(false), 2000);
    } catch (e) { alert(String(e)); }
    finally { setSaving(false); }
  };

  const fetchProviderCatalog = useCallback(
    async (targetProvider: string, apiKeyInput: string, hasSavedForProvider: boolean, forceRefresh = false) => {
      // OpenRouter exposes a public model catalog; cloud key providers require a key first.
      if (targetProvider !== "ollama" && targetProvider !== "openrouter" && !hasSavedForProvider && !apiKeyInput.trim()) {
        setCatalogError(null);
        setCatalogWarnings([]);
        return;
      }

      setFetchingModels(true);
      setCatalogError(null);
      setCatalogWarnings([]);
      try {
        const res = await api.listLLMModels(
          targetProvider,
          apiKeyInput.trim() || undefined,
          forceRefresh
        );
        const entries = res.catalog ?? [];
        setProviderCatalogs((prev) => ({ ...prev, [targetProvider]: entries }));
        setCatalogWarnings(res.warnings ?? []);

        if (entries.length > 0) {
          setProviderModels((prev) => {
            if (prev[targetProvider]) return prev;
            const preferred = entries.find((m) => m.is_recommended) ?? entries[0];
            return { ...prev, [targetProvider]: preferred.id };
          });
        }
      } catch (e: any) {
        setCatalogError(e?.message || `Failed to load models for ${targetProvider}.`);
      } finally {
        setFetchingModels(false);
      }
    },
    []
  );

  useEffect(() => {
    setLlmMessage(null);
    setCatalogError(null);
    setCatalogWarnings([]);

    if (
      llmProvider !== "ollama" &&
      llmProvider !== "openrouter" &&
      !activeHasSavedKey &&
      !activeApiKey.trim()
    ) {
      return;
    }

    let cancelled = false;
    const timeout = setTimeout(() => {
      if (!cancelled) {
        fetchProviderCatalog(llmProvider, activeApiKey, activeHasSavedKey, false);
      }
    }, activeApiKey.trim() ? 450 : 100);

    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, [llmProvider, activeApiKey, activeHasSavedKey, fetchProviderCatalog]);

  const saveLlmSettings = async () => {
    setLlmSaving(true);
    setLlmMessage(null);
    try {
      if (llmProvider !== "ollama" && !activeApiKey.trim() && !activeHasSavedKey) {
        throw new Error(`API key is required for ${activeProviderMeta.label}.`);
      }
      if (!activeModel.trim()) {
        throw new Error("Please select or enter a model ID before saving.");
      }

      const res = await api.updateLLMSettings(
        llmProvider,
        activeModel.trim(),
        activeApiKey.trim() || undefined,
        activeIsCustom
      );
      const savedProv = res?.llm_provider || llmProvider;
      setSavedLlmProvider(savedProv);
      setHasLlmKey(Boolean(res?.has_key ?? true));
      setProviderApiKeys((prev) => ({ ...prev, [llmProvider]: "" }));
      setLlmMessage({
        type: "success",
        text: `Saved ${activeProviderMeta.label} (${activeModel.trim()}) successfully.`,
      });
    } catch (e: any) {
      setLlmMessage({ type: "error", text: e.message || "Failed to update LLM Settings" });
    } finally {
      setLlmSaving(false);
    }
  };

  const generateKey = async () => {
    setGeneratingKey(true);
    try { const res = await api.generateApiKey(); setApiKey(res.api_key); }
    catch (e) { alert(String(e)); }
    finally { setGeneratingKey(false); }
  };

  const copyKey = () => {
    if (apiKey) { navigator.clipboard.writeText(apiKey); setCopied(true); setTimeout(() => setCopied(false), 2000); }
  };

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: "profile",       label: "Profile",       icon: <User className="w-3.5 h-3.5" /> },
    { id: "team",          label: "Team",           icon: <Users className="w-3.5 h-3.5" /> },
    { id: "api",           label: "API Keys",       icon: <Key className="w-3.5 h-3.5" /> },
    { id: "llm",           label: "AI Models",      icon: <Brain className="w-3.5 h-3.5" /> },
    { id: "notifications", label: "Notifications",  icon: <Bell className="w-3.5 h-3.5" /> },
  ];

  return (
    <div className="flex flex-col h-full">
      <div className="px-8 py-5 shrink-0" style={{ borderBottom: "1px solid var(--border)" }}>
        <h1 className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>Settings</h1>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>Profile · Team · API · Notifications</p>
      </div>

      {/* Tab bar */}
      <div className="px-8 flex items-center gap-0" style={{ borderBottom: "1px solid var(--border)" }}>
        {tabs.map(t => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className="flex items-center gap-1.5 px-4 py-3 text-xs font-medium transition-colors duration-150 border-b-2"
            style={{
              borderColor: tab === t.id ? "var(--accent)" : "transparent",
              color: tab === t.id ? "var(--accent)" : "var(--text-muted)",
            }}
          >
            {t.icon} {t.label}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto px-8 py-6">
        <div className="max-w-3xl w-full space-y-5">
          {/* Profile */}
          {tab === "profile" && (
            <div className="rounded border p-5 space-y-5" style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}>
              <div className="flex items-center gap-4">
                <div
                  className="w-12 h-12 rounded flex items-center justify-center text-sm font-bold shrink-0"
                  style={{ background: "var(--accent-dim)", color: "var(--accent)", border: "1px solid var(--border-strong)" }}
                >
                  {name.split(" ").map(n => n[0]).join("").toUpperCase().slice(0, 2) || "?"}
                </div>
                <div>
                  <div className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>{user?.name}</div>
                  <div className="text-xs" style={{ color: "var(--text-muted)" }}>{user?.email}</div>
                  <div className="font-mono text-[0.6rem] mt-0.5 uppercase tracking-wider" style={{ color: "var(--accent)", letterSpacing: "0.10em" }}>
                    {user?.role?.replace("_", " ")}
                  </div>
                </div>
              </div>
              <div>
                <label className="block text-xs mb-1.5" style={{ color: "var(--text-muted)" }}>Display Name</label>
                <input
                  value={name} onChange={e => setName(e.target.value)}
                  className="w-full px-3 py-2 rounded text-sm outline-none"
                  style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                />
              </div>
              <div>
                <label className="block text-xs mb-1.5" style={{ color: "var(--text-muted)" }}>Email</label>
                <input
                  value={user?.email ?? ""} disabled
                  className="w-full px-3 py-2 rounded text-sm outline-none opacity-50"
                  style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                />
              </div>
              <Button
                onClick={saveProfile} disabled={saving}
                className="w-full sm:w-auto"
                icon={saving ? <Loader2 className="w-4 h-4 animate-spin" /> : saved ? <Check className="w-4 h-4" /> : undefined}
              >
                {saved ? "Saved!" : "Save Changes"}
              </Button>
            </div>
          )}

          {/* Team */}
          {tab === "team" && (
            <div className="rounded border overflow-hidden" style={{ borderColor: "var(--border)", background: "var(--bg-surface)" }}>
              {!isAdmin && !isTeamLead ? (
                <p className="px-4 py-6 text-sm" style={{ color: "var(--text-muted)" }}>
                  Team Lead or Admin access required to manage members.
                </p>
              ) : teamMembers.length === 0 ? (
                <p className="px-4 py-6 text-sm" style={{ color: "var(--text-muted)" }}>No team members found.</p>
              ) : teamMembers.map((m, i) => (
                <div
                  key={m.id}
                  className="flex items-center justify-between px-4 py-3"
                  style={{ borderBottom: i < teamMembers.length - 1 ? "1px solid var(--border-subtle)" : "none" }}
                >
                  <div className="flex items-center gap-3">
                    <div
                      className="w-7 h-7 rounded flex items-center justify-center text-xs font-bold shrink-0"
                      style={{ background: "var(--accent-dim)", color: "var(--accent)" }}
                    >
                      {m.name.slice(0, 2).toUpperCase()}
                    </div>
                    <div>
                      <div className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>{m.name}</div>
                      <div className="font-mono text-[0.6rem]" style={{ color: "var(--text-faint)" }}>{m.email}</div>
                    </div>
                  </div>
                  <span
                    className="font-mono text-[0.6rem] uppercase px-1.5 py-0.5 rounded border capitalize"
                    style={{ color: "var(--text-muted)", borderColor: "var(--border)", background: "transparent" }}
                  >
                    {m.role.replace("_", " ")}
                  </span>
                </div>
              ))}
            </div>
          )}

          {/* API */}
          {tab === "api" && (
            <div className="rounded border p-5 space-y-4" style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                Use your API key to authenticate programmatic access.{" "}
                Pass it as the <code className="font-mono px-1 rounded" style={{ background: "var(--bg-input)", color: "var(--accent)" }}>X-API-Key</code> header.
              </p>
              {apiKey ? (
                <div
                  className="p-3 rounded border space-y-3"
                  style={{ borderColor: "rgba(249,115,22,0.20)", background: "rgba(249,115,22,0.04)" }}
                >
                  <p className="flex items-center gap-1.5 text-xs" style={{ color: "var(--status-blocked)" }}>
                    <Shield className="w-3 h-3" /> Store this key securely — shown once only.
                  </p>
                  <div className="flex items-center gap-2">
                    <code className="flex-1 text-[0.65rem] font-mono break-all" style={{ color: "var(--status-done)" }}>
                      {apiKey}
                    </code>
                    <button onClick={copyKey} className="p-1.5 rounded transition-colors hover:bg-white/4">
                      {copied
                        ? <Check className="w-4 h-4" style={{ color: "var(--status-done)" }} />
                        : <Copy className="w-4 h-4" style={{ color: "var(--text-muted)" }} />
                      }
                    </button>
                  </div>
                </div>
              ) : (
                <Button
                  onClick={generateKey} disabled={generatingKey}
                  icon={generatingKey ? <Loader2 className="w-4 h-4 animate-spin" /> : <Key className="w-4 h-4" />}
                >
                  Generate New API Key
                </Button>
              )}
            </div>
          )}

          {/* LLM / AI Models */}
          {tab === "llm" && (
            <div className="rounded border p-5 space-y-5" style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}>
              <div>
                <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>AI Provider Settings</h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                  Configure your "Bring Your Own Key" (BYOK) settings to power the ML pipeline.
                </p>
              </div>

              <div className="space-y-2">
                <label className="block text-xs" style={{ color: "var(--text-muted)" }}>Provider</label>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                  {LLM_PROVIDERS.map((p) => {
                    const isActive = llmProvider === p.id;
                    const isConfiguredProvider = hasLlmKey && savedLlmProvider === p.id;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => setLlmProvider(p.id)}
                        className="py-2.5 px-3 rounded text-xs font-medium border transition-colors duration-150 flex items-center justify-between gap-1.5"
                        style={{
                          borderColor: isActive ? "var(--accent)" : "var(--border)",
                          background: isActive ? "var(--accent-dim)" : "var(--bg-input)",
                          color: isActive ? "var(--accent)" : "var(--text-muted)",
                        }}
                      >
                        <span className="truncate">{p.label}</span>
                        {isConfiguredProvider && (
                          <Check className="w-3 h-3 shrink-0" style={{ color: "var(--status-done)" }} />
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>

              {llmProvider !== "ollama" && (
                <div>
                  <label className="flex items-center justify-between text-xs mb-1.5">
                    <span style={{ color: "var(--text-muted)" }}>{activeProviderMeta.label} API Key</span>
                    {activeHasSavedKey && (
                      <span className="flex items-center gap-1" style={{ color: "var(--status-done)" }}>
                        <Check className="w-3 h-3" /> Configured
                      </span>
                    )}
                  </label>
                  <input
                    type="password"
                    autoComplete="off"
                    value={activeApiKey}
                    onChange={(e) =>
                      setProviderApiKeys((prev) => ({ ...prev, [llmProvider]: e.target.value }))
                    }
                    placeholder={
                      activeHasSavedKey
                        ? "Enter new key to overwrite saved key..."
                        : activeProviderMeta.keyPlaceholder || "Enter API key..."
                    }
                    className="w-full px-3 py-2 rounded text-sm outline-none"
                    style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                  />
                  <p className="text-[0.65rem] mt-1.5" style={{ color: "var(--text-faint)" }}>
                    Your key is securely encrypted at rest. It is never logged or shared.
                  </p>
                </div>
              )}

              <div>
                <div className="flex items-center justify-between text-xs mb-1.5 gap-2">
                  <span className="flex items-center gap-1.5" style={{ color: "var(--text-muted)" }}>
                    <span>Select Model</span>
                    {fetchingModels && <Loader2 className="inline w-3 h-3 animate-spin" />}
                    {!fetchingModels && activeCatalog.length > 0 && (
                      <span style={{ color: "var(--text-faint)" }}>({activeCatalog.length} available)</span>
                    )}
                  </span>
                  <div className="flex items-center gap-3">
                    {!activeIsCustom && (
                      <button
                        type="button"
                        disabled={
                          fetchingModels ||
                          (llmProvider !== "ollama" && llmProvider !== "openrouter" && !activeHasSavedKey && !activeApiKey.trim())
                        }
                        onClick={() => fetchProviderCatalog(llmProvider, activeApiKey, activeHasSavedKey, true)}
                        className="inline-flex items-center gap-1 text-xs hover:underline disabled:opacity-40"
                        style={{ color: "var(--text-muted)" }}
                      >
                        <RefreshCw className={`w-3 h-3 ${fetchingModels ? "animate-spin" : ""}`} />
                        Refresh
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        setProviderCustomFlags((prev) => ({
                          ...prev,
                          [llmProvider]: !prev[llmProvider],
                        }))
                      }
                      className="text-xs hover:underline"
                      style={{ color: "var(--accent)" }}
                    >
                      {activeIsCustom ? "Select from list" : "Add custom model"}
                    </button>
                  </div>
                </div>

                {activeIsCustom ? (
                  <input
                    type="text"
                    value={activeModel}
                    onChange={(e) =>
                      setProviderModels((prev) => ({ ...prev, [llmProvider]: e.target.value }))
                    }
                    placeholder={`Enter custom ${activeProviderMeta.label} model ID...`}
                    className="w-full px-3 py-2 rounded text-sm outline-none font-mono"
                    style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                  />
                ) : (
                  <SearchableModelSelect
                    models={activeCatalog}
                    value={activeModel}
                    loading={fetchingModels}
                    onChange={(modelId) =>
                      setProviderModels((prev) => ({ ...prev, [llmProvider]: modelId }))
                    }
                    placeholder={
                      llmProvider !== "ollama" &&
                      llmProvider !== "openrouter" &&
                      !activeHasSavedKey &&
                      !activeApiKey.trim()
                        ? `Enter your ${activeProviderMeta.label} API key to load models...`
                        : `Search ${activeProviderMeta.label} models...`
                    }
                    emptyMessage={
                      llmProvider !== "ollama" &&
                      llmProvider !== "openrouter" &&
                      !activeHasSavedKey &&
                      !activeApiKey.trim()
                        ? `Enter your ${activeProviderMeta.label} API key above to load official models.`
                        : `No models returned from ${activeProviderMeta.label}.`
                    }
                  />
                )}
              </div>

              {catalogError && (
                <div
                  className="p-3 rounded border text-xs"
                  style={{
                    borderColor: "rgba(239,68,68,0.25)",
                    background: "rgba(239,68,68,0.06)",
                    color: "var(--status-blocked)",
                  }}
                >
                  {catalogError}
                </div>
              )}

              {catalogWarnings.length > 0 && !catalogError && (
                <div
                  className="p-3 rounded border text-xs"
                  style={{
                    borderColor: "rgba(245,158,11,0.25)",
                    background: "rgba(245,158,11,0.06)",
                    color: "#f59e0b",
                  }}
                >
                  {catalogWarnings.join(" ")}
                </div>
              )}

              {llmMessage && (
                <div
                  className="p-3 rounded border text-xs"
                  style={{
                    borderColor: llmMessage.type === "success" ? "rgba(16,185,129,0.2)" : "rgba(239,68,68,0.2)",
                    background: llmMessage.type === "success" ? "rgba(16,185,129,0.05)" : "rgba(239,68,68,0.05)",
                    color: llmMessage.type === "success" ? "var(--status-done)" : "var(--status-blocked)",
                  }}
                >
                  {llmMessage.text}
                </div>
              )}

              <Button
                onClick={saveLlmSettings}
                disabled={llmSaving || (llmProvider !== "ollama" && !activeHasSavedKey && !activeApiKey.trim())}
                icon={llmSaving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Brain className="w-4 h-4" />}
              >
                Save Configuration
              </Button>
            </div>
          )}

          {/* Notifications */}
          {tab === "notifications" && (
            <div className="rounded border p-5 space-y-4" style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}>
              <div className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                {[
                  { key: "in_app", label: "In-App Notifications", desc: "Show notifications in the bell icon" },
                  { key: "email",  label: "Email Notifications",  desc: "Send pipeline alerts to your email" },
                  { key: "slack",  label: "Slack Notifications",  desc: "Post alerts to your Slack workspace" },
                ].map(pref => (
                  <div key={pref.key} className="flex items-center justify-between py-3">
                    <div>
                      <div className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>{pref.label}</div>
                      <div className="text-[0.65rem] mt-0.5" style={{ color: "var(--text-muted)" }}>{pref.desc}</div>
                    </div>
                    <button
                      onClick={() => setNotifPrefs(p => ({ ...p, [pref.key]: !p[pref.key as keyof typeof p] }))}
                      className="w-9 h-5 rounded-full transition-colors shrink-0"
                      style={{ background: notifPrefs[pref.key as keyof typeof notifPrefs] ? "var(--accent)" : "rgba(255,255,255,0.12)" }}
                    >
                      <div
                        className="w-3.5 h-3.5 bg-white rounded-full mx-0.5 transition-transform"
                        style={{ transform: notifPrefs[pref.key as keyof typeof notifPrefs] ? "translateX(16px)" : "none" }}
                      />
                    </button>
                  </div>
                ))}
              </div>
              {notifPrefs.slack && (
                <div>
                  <label className="block text-xs mb-1.5" style={{ color: "var(--text-muted)" }}>Slack Webhook URL</label>
                  <input
                    placeholder="https://hooks.slack.com/services/..."
                    value={slackWebhook} onChange={e => setSlackWebhook(e.target.value)}
                    className="w-full px-3 py-2 rounded text-xs outline-none"
                    style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                  />
                </div>
              )}
              <Button
                onClick={saveProfile}
                icon={saved ? <Check className="w-4 h-4" /> : undefined}
              >
                {saved ? "Saved!" : "Save Preferences"}
              </Button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
