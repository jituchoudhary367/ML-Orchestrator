"use client";

import { useEffect, useState } from "react";
import { User, Key, Bell, Shield, Copy, Check, Loader2, Users, Brain } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import React from "react";

type Tab = "profile" | "team" | "api" | "llm" | "notifications";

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
  
  // LLM Settings tab state
  const [llmProvider, setLlmProvider] = useState("openrouter");
  const [llmApiKey, setLlmApiKey] = useState("");
  const [hasLlmKey, setHasLlmKey] = useState(false);
  const [llmSaving, setLlmSaving] = useState(false);
  const [llmMessage, setLlmMessage] = useState<{type: "success" | "error", text: string} | null>(null);
  const [llmModel, setLlmModel] = useState("");
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [fetchingModels, setFetchingModels] = useState(false);
  const [isCustomModel, setIsCustomModel] = useState(false);

  const OPENROUTER_FREE_MODELS = [
    "moonshotai/kimi-k2.6:free",
    "minimax/minimax-m3:free",
    "z-ai/glm-5.2:free",
    "google/gemma-4-26b-a4b-it:free",
    "minimax/minimax-m2.7:free",
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "poolside/laguna-s-2.1:free",
    "nvidia/nemotron-3-super-120b-a12b:free",
    "cohere/north-mini-code:free",
  ];

  const [teamMembers, setTeamMembers] = useState<{id: string; name: string; email: string; role: string}[]>([]);
  const [notifPrefs, setNotifPrefs] = useState({ in_app: true, email: false, slack: false });
  const [slackWebhook, setSlackWebhook] = useState("");

  useEffect(() => {
    if (isAdmin || isTeamLead) {
      api.listUsers().then(users => setTeamMembers(users as typeof teamMembers)).catch(() => {});
    }
    // Load LLM settings
    api.getLLMSettings().then(data => {
      if (data.llm_provider) setLlmProvider(data.llm_provider as string);
      if (data.llm_model) setLlmModel(data.llm_model as string);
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

  useEffect(() => {
    // Auto-fetch models when provider or key is present
    if (llmProvider !== "ollama" && !hasLlmKey && !llmApiKey) {
      setAvailableModels([]);
      return;
    }

    let isMounted = true;
    const fetchModels = async () => {
      setFetchingModels(true);
      try {
        const res = await api.listLLMModels(llmProvider, llmApiKey || undefined);
        if (isMounted) {
          const models = (res as any).models || [];
          setAvailableModels(models);
          if (models.length > 0 && !llmModel) {
            setLlmModel(models[0]);
          } else if (llmProvider === "openrouter" && !llmModel) {
            setLlmModel(OPENROUTER_FREE_MODELS[0]);
          }
        }
      } catch (e: any) {
        console.error("Failed to fetch models", e);
      } finally {
        if (isMounted) setFetchingModels(false);
      }
    };

    const timeout = setTimeout(fetchModels, 500); // debounce
    return () => {
      isMounted = false;
      clearTimeout(timeout);
    };
  }, [llmProvider, llmApiKey, hasLlmKey]);

  const saveLlmSettings = async () => {
    setLlmSaving(true);
    setLlmMessage(null);
    try {
      if (llmProvider !== "ollama" && !llmApiKey && !hasLlmKey) {
        throw new Error("API Key is required for cloud providers.");
      }
      await api.updateLLMSettings(llmProvider, llmModel, llmApiKey || undefined);
      setHasLlmKey(true);
      setLlmApiKey("");
      setLlmMessage({ type: "success", text: "LLM Settings updated successfully!" });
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
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {["openrouter", "groq", "openai", "ollama"].map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => setLlmProvider(p)}
                      className="py-2.5 px-3 rounded text-xs font-medium border transition-colors duration-150"
                      style={{
                        borderColor: llmProvider === p ? "var(--accent)" : "var(--border)",
                        background: llmProvider === p ? "var(--accent-dim)" : "var(--bg-input)",
                        color: llmProvider === p ? "var(--accent)" : "var(--text-muted)",
                      }}
                    >
                      {p === "openrouter" ? "OpenRouter" : p === "groq" ? "Groq (Llama)" : p === "openai" ? "OpenAI (GPT)" : "Ollama"}
                    </button>
                  ))}
                </div>
              </div>

              {llmProvider !== "ollama" && (
                <div>
                  <label className="flex items-center justify-between block text-xs mb-1.5">
                    <span style={{ color: "var(--text-muted)" }}>API Key</span>
                    {hasLlmKey && <span className="flex items-center gap-1" style={{ color: "var(--status-done)" }}><Check className="w-3 h-3" /> Configured</span>}
                  </label>
                  <input
                    type="password"
                    value={llmApiKey}
                    onChange={(e) => setLlmApiKey(e.target.value)}
                    placeholder={hasLlmKey ? "Enter new key to overwrite existing..." : "sk-..."}
                    className="w-full px-3 py-2 rounded text-sm outline-none"
                    style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                  />
                  <p className="text-[0.65rem] mt-1.5" style={{ color: "var(--text-faint)" }}>
                    Your key is securely encrypted at rest. It is never shared.
                  </p>
                </div>
              )}

              <div>
                <label className="flex items-center justify-between block text-xs mb-1.5" style={{ color: "var(--text-muted)" }}>
                  <span>Select Model {fetchingModels && <Loader2 className="inline w-3 h-3 animate-spin ml-1" />}</span>
                  <button 
                    type="button" 
                    onClick={() => setIsCustomModel(!isCustomModel)}
                    className="text-xs hover:underline"
                    style={{ color: "var(--accent)" }}
                  >
                    {isCustomModel ? "Select from list" : "Add custom model"}
                  </button>
                </label>
                
                {isCustomModel ? (
                  <input
                    type="text"
                    value={llmModel}
                    onChange={(e) => setLlmModel(e.target.value)}
                    placeholder="Enter model ID (e.g., anthropic/claude-3-opus)"
                    className="w-full px-3 py-2 rounded text-sm outline-none"
                    style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                  />
                ) : (
                  <select
                    value={llmModel}
                    onChange={(e) => setLlmModel(e.target.value)}
                    className="w-full px-3 py-2 rounded text-sm outline-none"
                    style={{ background: "var(--bg-input)", border: "1px solid var(--border)", color: "var(--text-primary)" }}
                  >
                    <option value="" disabled>Select a model...</option>
                    {llmProvider === "openrouter" && OPENROUTER_FREE_MODELS.map(m => (
                      <option key={m} value={m}>{m} (Free)</option>
                    ))}
                    {availableModels.filter(m => llmProvider !== "openrouter" || !OPENROUTER_FREE_MODELS.includes(m)).map(m => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </select>
                )}
              </div>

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
                disabled={llmSaving || (llmProvider !== "ollama" && !hasLlmKey && !llmApiKey)}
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
