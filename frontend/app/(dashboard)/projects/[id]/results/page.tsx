"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, MLModel } from "@/lib/api";
import {
  Brain, ChevronLeft, Trophy, Copy, CheckCheck, ExternalLink,
  Loader2, AlertTriangle, Star, Eye, Download, Server, Award,
} from "lucide-react";
import { formatScore } from "@/lib/utils";

function MetricCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="flex flex-col p-5 rounded-md bg-[#0e0e0f] border border-white/10 hover:border-orange-500/30 transition-all text-center group">
      <div className="text-3xl font-bold text-white group-hover:text-orange-500 transition-colors mb-1">
        {value}
      </div>
      <div className="text-xs font-semibold text-white/70 uppercase tracking-widest">{label}</div>
      {sub && <div className="text-[10px] text-white/40 font-mono mt-1">{sub}</div>}
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={() => {
        navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--bg-surface)] border border-[var(--border)] text-[var(--text-secondary)] hover:text-white hover:border-blue-500 transition-all"
    >
      {copied ? <CheckCheck className="w-3.5 h-3.5 text-green-400" /> : <Copy className="w-3.5 h-3.5" />}
      {copied ? "Copied!" : "Copy"}
    </button>
  );
}

async function testPredictEndpoint(url: string) {
  const res = await fetch(`${url}/predict`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ features: {} }),
  });
  return res.json();
}

export default function ResultsPage() {
  const params = useParams();
  const projectId = params.id as string;

  const [leaderboard, setLeaderboard] = useState<any | null>(null);
  const [bestModel, setBestModel] = useState<MLModel | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<unknown | null>(null);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    Promise.all([
      api.getLeaderboard(projectId).catch(() => null),
      api.getBestModel(projectId).catch(() => null),
    ]).then(([lb, bm]) => {
      setLeaderboard(lb);
      setBestModel(bm);
    }).catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [projectId]);

  const handleTestEndpoint = async () => {
    if (!bestModel?.deploy_url) return;
    setTesting(true);
    try {
      const result = await testPredictEndpoint(bestModel.deploy_url);
      setTestResult(result);
    } catch (err: unknown) {
      setTestResult({ error: err instanceof Error ? err.message : "Request failed" });
    } finally {
      setTesting(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Loader2 className="w-10 h-10 animate-spin text-blue-400" />
      </div>
    );
  }

  const predictUrl = bestModel?.deploy_url ? `${bestModel.deploy_url}/predict` : null;

  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--border)] px-6 py-4 flex items-center gap-4">
        <Link href={`/projects/${projectId}`} className="flex items-center gap-2 text-[var(--text-secondary)] hover:text-white transition-colors">
          <ChevronLeft className="w-4 h-4" />
          Dashboard
        </Link>
        <div className="flex items-center gap-3">
          <Trophy className="w-5 h-5 text-amber-400" />
          <span className="font-semibold text-white">Results</span>
        </div>
        <div className="ml-auto">
          <Link
            href={`/projects/${projectId}/monitoring`}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium bg-purple-500/10 text-purple-400 border border-purple-700 hover:bg-purple-500/20 transition-all"
          >
            <Eye className="w-4 h-4" />
            Monitoring
          </Link>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-6 py-8 space-y-6">
        {error && (
          <div className="flex items-center gap-3 p-4 rounded-xl bg-red-500/10 border border-red-700 text-red-400">
            <AlertTriangle className="w-5 h-5" />
            <p className="text-sm">{error}</p>
          </div>
        )}

        {/* Winner card */}
        {leaderboard?.winner && (
          <div className="glass-card p-6 glow-green border border-green-700">
            <div className="flex items-center gap-2 mb-4">
              <Award className="w-5 h-5 text-amber-400" />
              <h2 className="text-lg font-bold text-white">Best Model</h2>
              <span className="ml-auto px-3 py-1 rounded-full text-sm font-semibold bg-green-500/10 text-green-400 border border-green-700">
                Deployment Complete
              </span>
            </div>

            <div className="grid grid-cols-3 gap-4 mb-6">
              <MetricCard
                label={leaderboard.winner.metric_name.toUpperCase()}
                value={`${(leaderboard.winner.primary_metric * 100).toFixed(2)}%`}
                sub="Cross-validation score"
              />
              <MetricCard
                label="Algorithm"
                value={leaderboard.winner.model_name}
                sub="Winner"
              />
              <MetricCard
                label="Problem Type"
                value={leaderboard.problem_type}
                sub="Detected"
              />
            </div>

            {/* API endpoint */}
            {predictUrl && (
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                  Live Prediction Endpoint
                </h3>
                <div className="flex items-center gap-2 p-3 rounded-lg bg-[var(--bg-surface)] border border-[var(--border)]">
                  <Server className="w-4 h-4 text-green-400 flex-shrink-0" />
                  <code className="text-sm text-green-300 flex-1 truncate">{predictUrl}</code>
                  <CopyButton text={predictUrl} />
                  <a
                    href={`${bestModel?.deploy_url}/docs`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium bg-blue-500/10 border border-blue-700 text-blue-400 hover:bg-blue-500/20 transition-all"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    Swagger
                  </a>
                </div>

                <button
                  id="test-endpoint"
                  onClick={handleTestEndpoint}
                  disabled={testing}
                  className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-green-500/10 border border-green-700 text-green-400 hover:bg-green-500/20 transition-all"
                >
                  {testing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Server className="w-4 h-4" />}
                  Test Endpoint
                </button>

                {testResult !== null && (
                  <pre className="text-xs bg-[var(--bg-base)] rounded-lg p-4 text-green-300 border border-[var(--border)] overflow-auto">
                    {JSON.stringify(testResult, null, 2)}
                  </pre>
                )}
              </div>
            )}

            {/* Artifacts */}
            {bestModel && (
              <div className="mt-4 pt-4 border-t border-[var(--border)] space-y-2">
                <h3 className="text-sm font-semibold text-[var(--text-secondary)] uppercase tracking-wider">Artifacts</h3>
                <div className="flex flex-wrap gap-2">
                  {bestModel.docker_image && (
                    <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-[var(--bg-surface)] border border-[var(--border)] text-[var(--text-secondary)]">
                      <Download className="w-3.5 h-3.5" /> Docker: {bestModel.docker_image}
                    </span>
                  )}
                  <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-[var(--bg-surface)] border border-[var(--border)] text-[var(--text-secondary)]">
                    <Download className="w-3.5 h-3.5" /> Model v{bestModel.version} ({bestModel.model_name}.joblib)
                  </span>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Leaderboard */}
        {leaderboard && leaderboard.leaderboard.length > 0 && (
          <div className="glass-card p-6">
            <h2 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
              <Star className="w-5 h-5 text-amber-400" />
              Model Leaderboard
            </h2>
            <div className="space-y-2">
              {leaderboard.leaderboard.map((entry: any) => (
                <div
                  key={entry.experiment_id}
                  className={`flex items-center gap-4 p-3 rounded-xl border transition-all ${
                    entry.is_winner
                      ? "border-amber-700 bg-amber-500/5"
                      : "border-[var(--border)] bg-[var(--bg-surface)]"
                  }`}
                >
                  <span className="text-sm font-bold text-[var(--text-muted)] w-5 text-right">
                    #{entry.rank}
                  </span>
                  {entry.is_winner && <Trophy className="w-4 h-4 text-amber-400 flex-shrink-0" />}
                  <span className="flex-1 font-semibold text-white">{entry.model_name}</span>
                  <span className={`text-sm font-bold ${entry.is_winner ? "text-amber-400" : "text-[var(--text-secondary)]"}`}>
                    {(entry.primary_metric * 100).toFixed(2)}%
                  </span>
                  <span className="text-xs text-[var(--text-muted)]">{entry.metric_name}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
