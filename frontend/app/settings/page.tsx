"use client";

import { useEffect, useState } from "react";
import { Settings, User, Key, Bell, Shield, Copy, Check, Loader2, Users, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";

type Tab = "profile" | "team" | "api" | "notifications";

export default function SettingsPage() {
  const { user, isAdmin, isTeamLead } = useAuth();
  const [tab, setTab] = useState<Tab>("profile");
  const [name, setName] = useState(user?.name ?? "");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [apiKey, setApiKey] = useState<string | null>(null);
  const [generatingKey, setGeneratingKey] = useState(false);
  const [copied, setCopied] = useState(false);
  const [teamMembers, setTeamMembers] = useState<{id: string; name: string; email: string; role: string}[]>([]);
  const [notifPrefs, setNotifPrefs] = useState({ in_app: true, email: false, slack: false });
  const [slackWebhook, setSlackWebhook] = useState("");

  useEffect(() => {
    if (isAdmin || isTeamLead) {
      api.listUsers()
        .then(users => setTeamMembers(users as typeof teamMembers))
        .catch(() => {});
    }
  }, [isAdmin, isTeamLead]);

  const saveProfile = async () => {
    setSaving(true);
    try {
      await api.updateMe({ name, notification_prefs: notifPrefs });
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch (e) { alert(String(e)); }
    finally { setSaving(false); }
  };

  const generateKey = async () => {
    setGeneratingKey(true);
    try {
      const res = await api.generateApiKey();
      setApiKey(res.api_key);
    } catch (e) { alert(String(e)); }
    finally { setGeneratingKey(false); }
  };

  const copyKey = () => {
    if (apiKey) {
      navigator.clipboard.writeText(apiKey);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: "profile", label: "Profile", icon: <User className="w-4 h-4" /> },
    { id: "team", label: "Team", icon: <Users className="w-4 h-4" /> },
    { id: "api", label: "API Keys", icon: <Key className="w-4 h-4" /> },
    { id: "notifications", label: "Notifications", icon: <Bell className="w-4 h-4" /> },
  ];

  return (
    <div className="p-6 space-y-6 max-w-3xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Settings className="w-6 h-6 text-blue-400" /> Settings
        </h1>
        <p className="text-[var(--text-muted)] text-sm mt-1">Manage your profile, team, and preferences</p>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 border-b" style={{ borderColor: "var(--border)" }}>
        {tabs.map(t => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
              tab === t.id
                ? "border-blue-500 text-blue-400"
                : "border-transparent text-[var(--text-muted)] hover:text-white"
            }`}
          >
            {t.icon} {t.label}
          </button>
        ))}
      </div>

      {/* Profile tab */}
      {tab === "profile" && (
        <div className="glass-card p-6 space-y-5">
          <div className="flex items-center gap-4">
            <div className="w-16 h-16 rounded-full bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center text-xl font-bold text-white">
              {name.split(" ").map(n => n[0]).join("").toUpperCase().slice(0, 2) || "?"}
            </div>
            <div>
              <div className="text-white font-semibold">{user?.name}</div>
              <div className="text-sm text-[var(--text-muted)]">{user?.email}</div>
              <div className="text-xs text-blue-400 capitalize mt-0.5">{user?.role?.replace("_", " ")}</div>
            </div>
          </div>

          <div>
            <label className="block text-sm text-[var(--text-muted)] mb-1.5">Display Name</label>
            <input
              value={name}
              onChange={e => setName(e.target.value)}
              className="w-full px-4 py-2.5 rounded-lg border text-sm text-white bg-transparent outline-none"
              style={{ borderColor: "var(--border)" }}
            />
          </div>

          <div>
            <label className="block text-sm text-[var(--text-muted)] mb-1.5">Email</label>
            <input
              value={user?.email ?? ""}
              disabled
              className="w-full px-4 py-2.5 rounded-lg border text-sm text-[var(--text-muted)] bg-transparent outline-none opacity-60"
              style={{ borderColor: "var(--border)" }}
            />
          </div>

          <button
            onClick={saveProfile}
            disabled={saving}
            className="flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold"
            style={{ background: "var(--gradient-accent)" }}
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : saved ? <Check className="w-4 h-4" /> : null}
            {saved ? "Saved!" : "Save Changes"}
          </button>
        </div>
      )}

      {/* Team tab */}
      {tab === "team" && (
        <div className="glass-card p-6 space-y-4">
          <h2 className="text-sm font-semibold text-white">Team Members</h2>
          {!isAdmin && !isTeamLead && (
            <p className="text-sm text-[var(--text-muted)]">Team Lead or Admin access required to manage members.</p>
          )}
          <div className="space-y-2">
            {teamMembers.map(m => (
              <div key={m.id} className="flex items-center justify-between p-3 rounded-lg border" style={{ borderColor: "var(--border)" }}>
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center text-xs font-bold text-white">
                    {m.name.slice(0, 2).toUpperCase()}
                  </div>
                  <div>
                    <div className="text-sm text-white">{m.name}</div>
                    <div className="text-xs text-[var(--text-muted)]">{m.email}</div>
                  </div>
                </div>
                <span className="text-xs px-2 py-0.5 rounded-full border border-[var(--border)] text-[var(--text-muted)] capitalize">
                  {m.role.replace("_", " ")}
                </span>
              </div>
            ))}
            {teamMembers.length === 0 && (
              <p className="text-sm text-[var(--text-muted)]">No team members found.</p>
            )}
          </div>
        </div>
      )}

      {/* API Keys tab */}
      {tab === "api" && (
        <div className="glass-card p-6 space-y-4">
          <h2 className="text-sm font-semibold text-white">API Key Management</h2>
          <p className="text-sm text-[var(--text-muted)]">
            Use your API key to authenticate programmatic access. Pass it as the <code className="text-blue-400">X-API-Key</code> header.
          </p>

          {apiKey ? (
            <div className="p-4 rounded-lg border space-y-3" style={{ borderColor: "var(--border)", background: "rgba(96,165,250,0.05)" }}>
              <p className="text-xs text-amber-400 flex items-center gap-1">
                <Shield className="w-3.5 h-3.5" /> Store this key securely — it will only be shown once.
              </p>
              <div className="flex items-center gap-2">
                <code className="flex-1 text-xs font-mono text-green-400 break-all">{apiKey}</code>
                <button onClick={copyKey} className="p-1.5 rounded hover:bg-white/5 transition-colors">
                  {copied ? <Check className="w-4 h-4 text-green-400" /> : <Copy className="w-4 h-4 text-[var(--text-muted)]" />}
                </button>
              </div>
            </div>
          ) : (
            <button
              onClick={generateKey}
              disabled={generatingKey}
              className="flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-semibold"
              style={{ background: "var(--gradient-accent)" }}
            >
              {generatingKey ? <Loader2 className="w-4 h-4 animate-spin" /> : <Key className="w-4 h-4" />}
              Generate New API Key
            </button>
          )}
        </div>
      )}

      {/* Notifications tab */}
      {tab === "notifications" && (
        <div className="glass-card p-6 space-y-5">
          <h2 className="text-sm font-semibold text-white">Notification Preferences</h2>
          <div className="space-y-3">
            {[
              { key: "in_app", label: "In-App Notifications", desc: "Show notifications in the bell icon" },
              { key: "email", label: "Email Notifications", desc: "Send pipeline alerts to your email" },
              { key: "slack", label: "Slack Notifications", desc: "Post alerts to your Slack workspace" },
            ].map(pref => (
              <div key={pref.key} className="flex items-center justify-between p-3 rounded-lg border" style={{ borderColor: "var(--border)" }}>
                <div>
                  <div className="text-sm text-white">{pref.label}</div>
                  <div className="text-xs text-[var(--text-muted)]">{pref.desc}</div>
                </div>
                <button
                  onClick={() => setNotifPrefs(p => ({ ...p, [pref.key]: !p[pref.key as keyof typeof p] }))}
                  className={`w-11 h-6 rounded-full transition-colors ${
                    notifPrefs[pref.key as keyof typeof notifPrefs]
                      ? "bg-blue-500"
                      : "bg-gray-600"
                  }`}
                >
                  <div className={`w-4 h-4 bg-white rounded-full mx-1 transition-transform ${
                    notifPrefs[pref.key as keyof typeof notifPrefs] ? "translate-x-5" : ""
                  }`} />
                </button>
              </div>
            ))}
          </div>

          {notifPrefs.slack && (
            <div>
              <label className="block text-sm text-[var(--text-muted)] mb-1.5">Slack Webhook URL</label>
              <input
                placeholder="https://hooks.slack.com/services/..."
                value={slackWebhook}
                onChange={e => setSlackWebhook(e.target.value)}
                className="w-full px-4 py-2.5 rounded-lg border text-sm text-white bg-transparent outline-none"
                style={{ borderColor: "var(--border)" }}
              />
            </div>
          )}

          <button onClick={saveProfile} className="flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold" style={{ background: "var(--gradient-accent)" }}>
            {saved ? <Check className="w-4 h-4" /> : null}
            {saved ? "Saved!" : "Save Preferences"}
          </button>
        </div>
      )}
    </div>
  );
}
