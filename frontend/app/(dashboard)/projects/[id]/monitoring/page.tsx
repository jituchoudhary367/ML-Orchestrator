"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, MonitoringReport } from "@/lib/api";
import {
  ChevronLeft, Activity, AlertTriangle, CheckCircle2,
  RefreshCw, Loader2, BarChart3, TrendingDown, TrendingUp,
  Bell, Eye,
} from "lucide-react";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";

function DriftBar({ feature, score, threshold }: { feature: string; score: number; threshold: number }) {
  const drifted = score > threshold;
  return (
    <div className="flex items-center gap-3">
      <span className="text-xs text-[var(--text-secondary)] w-32 truncate text-right">{feature}</span>
      <div className="flex-1 h-2 rounded-full bg-[var(--bg-surface)] overflow-hidden">
        <div
          className="h-full rounded-full transition-all"
          style={{
            width: `${Math.min(score * 500, 100)}%`,
            background: drifted ? "var(--accent-red)" : "var(--accent-green)",
          }}
        />
      </div>
      <span className={`text-xs font-mono ${drifted ? "text-red-400" : "text-green-400"}`}>
        {score.toFixed(3)}
      </span>
    </div>
  );
}

export default function MonitoringPage() {
  const params = useParams();
  const projectId = params.id as string;

  const [report, setReport] = useState<MonitoringReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retraining, setRetraining] = useState(false);
  const [retrainMsg, setRetrainMsg] = useState<string | null>(null);

  const fetchReport = async () => {
    try {
      const r = await api.getDriftReport(projectId);
      setReport(r);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load monitoring report");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchReport(); }, []);

  const handleRetrain = async () => {
    setRetraining(true);
    setRetrainMsg(null);
    try {
      const result = await api.triggerRetrain(projectId);
      setRetrainMsg(result.message);
    } catch (err: unknown) {
      setRetrainMsg(err instanceof Error ? err.message : "Retrain failed");
    } finally {
      setRetraining(false);
    }
  };

  const topFeatures = report
    ? Object.entries(report.feature_drifts)
        .sort(([, a], [, b]) => b - a)
        .slice(0, 10)
    : [];

  const chartData = topFeatures.map(([feature, score]) => ({
    feature: feature.length > 12 ? feature.slice(0, 12) + "…" : feature,
    fullFeature: feature,
    score: parseFloat(score.toFixed(4)),
    drifted: score > (report?.drift_threshold ?? 0.1),
  }));

  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--border)] px-6 py-4 flex items-center gap-4">
        <Link href={`/projects/${projectId}/results`} className="flex items-center gap-2 text-[var(--text-secondary)] hover:text-white transition-colors">
          <ChevronLeft className="w-4 h-4" />
          Results
        </Link>
        <div className="flex items-center gap-3">
          <Activity className="w-5 h-5 text-purple-400" />
          <span className="font-semibold text-white">Monitoring</span>
        </div>
        <button
          onClick={fetchReport}
          className="ml-auto p-2 rounded-lg bg-[var(--bg-surface)] border border-[var(--border)] text-[var(--text-secondary)] hover:text-white transition-colors"
        >
          <RefreshCw className="w-4 h-4" />
        </button>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-8 space-y-6 w-full">
        {/* Alert banner */}
        {report?.retrain_recommended && (
          <div className="flex items-center gap-4 p-4 rounded-xl bg-amber-500/10 border border-amber-700">
            <Bell className="w-5 h-5 text-amber-400 flex-shrink-0" />
            <div className="flex-1">
              <p className="font-semibold text-amber-400">Retraining Recommended</p>
              <p className="text-sm text-[var(--text-secondary)] mt-0.5">{report.retrain_reason}</p>
            </div>
            <button
              id="retrain-now"
              onClick={handleRetrain}
              disabled={retraining}
              className="flex items-center gap-2 px-4 py-2 rounded-lg font-semibold text-sm bg-amber-500/20 border border-amber-600 text-amber-400 hover:bg-amber-500/30 transition-all"
            >
              {retraining ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
              Retrain Now
            </button>
          </div>
        )}

        {retrainMsg && (
          <div className="p-4 rounded-xl bg-blue-500/10 border border-blue-700 text-blue-400 text-sm">
            {retrainMsg}
          </div>
        )}

        {loading && (
          <div className="flex justify-center py-16">
            <Loader2 className="w-10 h-10 animate-spin text-purple-400" />
          </div>
        )}

        {error && (
          <div className="flex items-center gap-3 p-4 rounded-xl bg-red-500/10 border border-red-700 text-red-400">
            <AlertTriangle className="w-5 h-5" />
            <p className="text-sm">{error}</p>
          </div>
        )}

        {report && (
          <>
            {/* Summary cards */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div className="glass-card p-4 text-center">
                <div className={`text-2xl font-bold mb-1 ${report.drift_detected ? "text-red-400" : "text-green-400"}`}>
                  {report.drift_detected ? "Drifting" : "Stable"}
                </div>
                <div className="text-xs text-[var(--text-secondary)]">Data Drift Status</div>
              </div>
              <div className="glass-card p-4 text-center">
                <div className={`text-2xl font-bold mb-1 ${report.drift_detected ? "text-red-400" : "text-green-400"}`}>
                  {report.drift_score.toFixed(3)}
                </div>
                <div className="text-xs text-[var(--text-secondary)]">Overall KS Score</div>
              </div>
              {report.performance_baseline != null && (
                <div className="glass-card p-4 text-center">
                  <div className="text-2xl font-bold text-white mb-1">
                    {(report.performance_baseline * 100).toFixed(2)}%
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">Baseline Accuracy</div>
                </div>
              )}
              {report.performance_current != null && (
                <div className="glass-card p-4 text-center">
                  <div className={`text-2xl font-bold mb-1 flex items-center justify-center gap-1 ${
                    (report.performance_drop ?? 0) > 0 ? "text-red-400" : "text-green-400"
                  }`}>
                    {(report.performance_drop ?? 0) > 0
                      ? <TrendingDown className="w-5 h-5" />
                      : <TrendingUp className="w-5 h-5" />
                    }
                    {(report.performance_current * 100).toFixed(2)}%
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">Current Performance</div>
                </div>
              )}
            </div>

            {/* Drift chart */}
            {chartData.length > 0 && (
              <div className="glass-card p-6">
                <h2 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
                  <BarChart3 className="w-5 h-5 text-purple-400" />
                  Feature Drift (KS Statistic)
                </h2>
                <p className="text-xs text-[var(--text-secondary)] mb-4">
                  Threshold: {report.drift_threshold} — Values above threshold indicate drift.
                </p>
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={chartData} margin={{ top: 0, right: 16, left: -10, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis
                      dataKey="feature"
                      tick={{ fill: "var(--text-secondary)", fontSize: 11 }}
                      axisLine={{ stroke: "var(--border)" }}
                    />
                    <YAxis
                      tick={{ fill: "var(--text-secondary)", fontSize: 11 }}
                      axisLine={{ stroke: "var(--border)" }}
                    />
                    <Tooltip
                      contentStyle={{
                        background: "var(--bg-card)",
                        border: "1px solid var(--border)",
                        borderRadius: 8,
                        color: "var(--text-primary)",
                      }}
                    />
                    <Bar dataKey="score" radius={[4, 4, 0, 0]}>
                      {chartData.map((entry, index) => (
                        <Cell
                          key={index}
                          fill={entry.drifted ? "var(--accent-red)" : "var(--accent-green)"}
                          opacity={0.8}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>

                {/* Feature drift bars */}
                <div className="mt-6 space-y-2">
                  {topFeatures.map(([feature, score]) => (
                    <DriftBar
                      key={feature}
                      feature={feature}
                      score={score}
                      threshold={report.drift_threshold}
                    />
                  ))}
                </div>
              </div>
            )}

            {/* Manual retrain */}
            {!report.retrain_recommended && (
              <div className="glass-card p-6 flex items-center justify-between">
                <div>
                  <h3 className="font-semibold text-white flex items-center gap-2">
                    <CheckCircle2 className="w-5 h-5 text-green-400" />
                    Model is Healthy
                  </h3>
                  <p className="text-sm text-[var(--text-secondary)] mt-1">
                    No significant drift detected. You can still trigger a manual retrain below.
                  </p>
                </div>
                <button
                  id="manual-retrain"
                  onClick={handleRetrain}
                  disabled={retraining}
                  className="flex items-center gap-2 px-4 py-2 rounded-lg font-medium text-sm bg-[var(--bg-surface)] border border-[var(--border)] text-[var(--text-secondary)] hover:text-white hover:border-blue-500 transition-all"
                >
                  {retraining ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
                  Manual Retrain
                </button>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
