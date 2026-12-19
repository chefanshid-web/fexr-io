// frontend/src/app/admin/monitor/page.tsx
"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import {
  api,
  AdminSystemMonitorError,
  AdminSystemMonitorSnapshot,
  UserResponse,
} from "@/lib/api";

const CONNECTOR_LABELS: Record<string, string> = {
  gemini: "Gemini AI",
  jsearch: "JSearch Jobs",
  gmail_smtp: "Gmail SMTP",
  resend: "Resend Email",
  stripe: "Stripe",
  tap: "Tap Payments",
  paddle: "Paddle",
  google_oauth: "Google OAuth",
};

function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds || 0));
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  if (days > 0) return `${days}d ${hours}h ${minutes}m`;
  if (hours > 0) return `${hours}h ${minutes}m ${secs}s`;
  if (minutes > 0) return `${minutes}m ${secs}s`;
  return `${secs}s`;
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString();
}

export default function AdminSystemMonitorPage() {
  const router = useRouter();
  const [currentUser, setCurrentUser] = useState<UserResponse | null>(null);
  const [snapshot, setSnapshot] = useState<AdminSystemMonitorSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyErrorId, setBusyErrorId] = useState<string | null>(null);
  const [clearingResolved, setClearingResolved] = useState(false);

  const loadMonitor = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await api.adminGetSystemMonitor();
      setSnapshot(data);
      setLastUpdated(new Date().toLocaleTimeString());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load system monitor.");
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    let cancelled = false;

    async function bootstrap() {
      try {
        const me = await api.getMe();
        if (cancelled) return;
        if (!me.is_admin && !me.is_super_admin && me.role !== "admin") {
          router.replace("/dashboard");
          return;
        }
        setCurrentUser(me);
        await loadMonitor();
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Admin verification failed.");
        }
      }
    }

    bootstrap();
    return () => {
      cancelled = true;
    };
  }, [router, loadMonitor]);

  useEffect(() => {
    if (!currentUser || !autoRefresh) return;
    const timer = window.setInterval(() => {
      loadMonitor(true);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [currentUser, autoRefresh, loadMonitor]);

  const handleToggleResolved = async (item: AdminSystemMonitorError) => {
    setBusyErrorId(item.id);
    setError(null);
    try {
      await api.adminResolveSystemMonitorError(item.id, !item.resolved);
      await loadMonitor(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the error status.");
    } finally {
      setBusyErrorId(null);
    }
  };

  const handleClearResolved = async () => {
    setClearingResolved(true);
    setError(null);
    try {
      await api.adminClearResolvedSystemMonitorErrors();
      await loadMonitor(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not clear resolved errors.");
    } finally {
      setClearingResolved(false);
    }
  };

  const openErrors = snapshot?.errors.items.filter((item) => !item.resolved) || [];
  const resolvedErrors = snapshot?.errors.items.filter((item) => item.resolved) || [];
  const orderedErrors = [...openErrors, ...resolvedErrors];
  const connectors = snapshot ? Object.entries(snapshot.connectors) : [];
  const hasSpike =
    Boolean(snapshot?.spikes.heavy_traffic) || Boolean(snapshot?.spikes.error_burst);
  const isHealthy = snapshot?.database.status === "connected" && !hasSpike && openErrors.length === 0;

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-16 overflow-x-hidden max-w-full">
      <header className="bg-gray-900 text-white border-b border-gray-800 sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-3 sm:px-4 py-3 flex flex-wrap items-center justify-between gap-2.5 min-w-0">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <Logo size="md" variant="light" />
            <span className="text-[10px] sm:text-xs bg-red-500/20 text-red-400 border border-red-500/30 px-2.5 py-0.5 rounded-full font-bold uppercase tracking-wider flex items-center gap-1.5">
              <span
                className={`w-2 h-2 rounded-full ${
                  isHealthy ? "bg-emerald-400" : "bg-red-500 animate-pulse"
                }`}
              />
              System Health &amp; Bug Monitor
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => loadMonitor(false)}
              disabled={loading}
              className="px-3 py-1.5 rounded-xl bg-gray-800 hover:bg-gray-700 disabled:opacity-60 text-xs font-bold text-gray-100 border border-gray-700 transition-colors cursor-pointer"
            >
              {loading ? "Refreshing..." : "Refresh Now"}
            </button>
            <label className="flex items-center gap-1.5 text-xs font-semibold text-gray-300 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={autoRefresh}
                onChange={(event) => setAutoRefresh(event.target.checked)}
                className="accent-red-500 cursor-pointer"
              />
              Auto-refresh 15s
            </label>
            <Link
              href="/admin"
              className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-xs font-bold text-white transition-colors whitespace-nowrap"
            >
              &larr; Back to Admin
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-3 sm:px-4 py-6 sm:py-8 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <h1 className="text-2xl font-black text-gray-900 tracking-tight">
              Live System Health &amp; Bug Monitor
            </h1>
            <p className="text-xs text-gray-500">
              Real-time backend telemetry, integration readiness, traffic spikes and error triage.
            </p>
          </div>
          <p className="text-[11px] text-gray-500">
            {lastUpdated ? `Last updated: ${lastUpdated}` : "Waiting for first snapshot..."}
            {snapshot ? ` · Server time: ${formatTimestamp(snapshot.timestamp)}` : ""}
          </p>
        </div>

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-red-700">
            {error}
          </div>
        )}

        {!snapshot && loading && (
          <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center text-sm text-gray-500">
            Loading live telemetry...
          </div>
        )}

        {snapshot && (
          <>
            <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-2xs">
                <p className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
                  Database
                </p>
                <div className="mt-2 flex items-center gap-2">
                  <span
                    className={`w-2.5 h-2.5 rounded-full ${
                      snapshot.database.status === "connected" ? "bg-emerald-500" : "bg-red-500"
                    }`}
                  />
                  <p className="text-lg font-black capitalize text-gray-900">
                    {snapshot.database.status}
                  </p>
                </div>
                <p className="mt-1 text-xs text-gray-500">
                  Query latency: {snapshot.database.latency_ms} ms
                </p>
                {snapshot.database.error && (
                  <p className="mt-1 text-[11px] text-red-600 break-words">{snapshot.database.error}</p>
                )}
              </div>

              <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-2xs">
                <p className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
                  Uptime
                </p>
                <p className="mt-2 text-lg font-black text-gray-900">
                  {formatDuration(snapshot.uptime_seconds)}
                </p>
                <p className="mt-1 text-xs text-gray-500">
                  PID {snapshot.process.pid} · {snapshot.process.threads} threads
                </p>
              </div>

              <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-2xs">
                <p className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
                  Memory &amp; CPU
                </p>
                <p className="mt-2 text-lg font-black text-gray-900">
                  {snapshot.process.memory_mb !== null ? `${snapshot.process.memory_mb} MB` : "N/A"}
                </p>
                <p className="mt-1 text-xs text-gray-500">
                  CPU:{" "}
                  {snapshot.process.cpu_percent !== null
                    ? `${snapshot.process.cpu_percent}%`
                    : "N/A"}{" "}
                  · Python {snapshot.process.python_version}
                </p>
              </div>

              <div
                className={`rounded-2xl border p-4 shadow-2xs ${
                  hasSpike ? "border-amber-300 bg-amber-50" : "border-gray-200 bg-white"
                }`}
              >
                <p className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
                  Traffic &amp; Slow Requests
                </p>
                <p className="mt-2 text-lg font-black text-gray-900">
                  {snapshot.traffic.slow_requests} slow
                </p>
                <p className="mt-1 text-xs text-gray-500">
                  {snapshot.traffic.total_requests} requests ·{" "}
                  {snapshot.traffic.avg_latency_ms} ms avg
                </p>
                <p className="mt-1 text-[11px] font-semibold text-gray-600">
                  Last 5m: {snapshot.spikes.slow_requests_last_5m} slow ·{" "}
                  {snapshot.spikes.errors_last_5m} errors
                </p>
                {hasSpike && (
                  <p className="mt-2 text-[11px] font-bold text-amber-700">
                    ⚠ Spike detected: {snapshot.spikes.heavy_traffic ? "heavy traffic" : ""}
                    {snapshot.spikes.heavy_traffic && snapshot.spikes.error_burst ? " + " : ""}
                    {snapshot.spikes.error_burst ? "error burst" : ""}
                  </p>
                )}
              </div>
            </section>

            <section className="rounded-2xl border border-gray-200 bg-white p-4 sm:p-5 shadow-2xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-black text-gray-900 uppercase tracking-wider">
                  Integration Connectors
                </h2>
                <span className="text-[11px] text-gray-500">
                  {connectors.filter(([, ok]) => ok).length}/{connectors.length} ready
                </span>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {connectors.map(([name, ok]) => (
                  <span
                    key={name}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold border ${
                      ok
                        ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                        : "bg-gray-100 text-gray-500 border-gray-200"
                    }`}
                  >
                    <span
                      className={`w-1.5 h-1.5 rounded-full ${ok ? "bg-emerald-500" : "bg-gray-400"}`}
                    />
                    {CONNECTOR_LABELS[name] || name}
                    <span className="font-medium opacity-75">{ok ? "Ready" : "Off"}</span>
                  </span>
                ))}
              </div>
            </section>

            <section className="rounded-2xl border border-gray-200 bg-white shadow-2xs overflow-hidden">
              <div className="p-4 sm:p-5 flex flex-wrap items-center justify-between gap-3 border-b border-gray-200">
                <div>
                  <h2 className="text-sm font-black text-gray-900 uppercase tracking-wider">
                    Recent Errors &amp; Slow Requests
                  </h2>
                  <p className="mt-1 text-xs text-gray-500">
                    Open: <span className="font-bold text-red-600">{openErrors.length}</span> · Fixed:{" "}
                    <span className="font-bold text-emerald-600">{resolvedErrors.length}</span> · Buffer
                    capacity: {snapshot.errors.capacity}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleClearResolved}
                  disabled={clearingResolved || resolvedErrors.length === 0}
                  className="px-3 py-1.5 rounded-xl bg-gray-900 hover:bg-gray-800 disabled:opacity-40 disabled:cursor-not-allowed text-xs font-bold text-white transition-colors cursor-pointer"
                >
                  {clearingResolved ? "Clearing..." : `Clear Resolved (${resolvedErrors.length})`}
                </button>
              </div>

              {orderedErrors.length === 0 ? (
                <div className="p-8 text-center text-sm text-gray-500">
                  No errors or slow requests captured. All clear.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs min-w-[820px]">
                    <thead className="bg-gray-50 text-[10px] uppercase tracking-wider text-gray-500">
                      <tr>
                        <th className="px-4 py-2.5 font-bold">Status</th>
                        <th className="px-4 py-2.5 font-bold">Time</th>
                        <th className="px-4 py-2.5 font-bold">Type</th>
                        <th className="px-4 py-2.5 font-bold">Route</th>
                        <th className="px-4 py-2.5 font-bold">HTTP</th>
                        <th className="px-4 py-2.5 font-bold">Details</th>
                        <th className="px-4 py-2.5 font-bold text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {orderedErrors.map((item) => (
                        <tr
                          key={item.id}
                          className={item.resolved ? "bg-gray-50/60 text-gray-500" : "bg-white"}
                        >
                          <td className="px-4 py-2.5 whitespace-nowrap">
                            <span
                              className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-black uppercase ${
                                item.resolved
                                  ? "bg-emerald-100 text-emerald-700"
                                  : "bg-red-100 text-red-700"
                              }`}
                            >
                              {item.resolved ? "Fixed" : "Open"}
                            </span>
                          </td>
                          <td className="px-4 py-2.5 whitespace-nowrap">
                            {formatTimestamp(item.timestamp)}
                          </td>
                          <td className="px-4 py-2.5 whitespace-nowrap font-semibold">
                            {item.error_type}
                          </td>
                          <td className="px-4 py-2.5 max-w-[220px] truncate" title={item.route}>
                            <span className="font-mono text-[11px]">{item.method}</span> {item.route}
                          </td>
                          <td className="px-4 py-2.5 whitespace-nowrap font-mono">
                            {item.status_code}
                            {item.duration_ms !== null ? ` · ${item.duration_ms} ms` : ""}
                          </td>
                          <td className="px-4 py-2.5 max-w-[280px]">
                            <p className="break-words">{item.message}</p>
                            {item.resolved && item.resolved_at && (
                              <p className="mt-1 text-[10px] text-gray-400">
                                Fixed: {formatTimestamp(item.resolved_at)}
                              </p>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-right whitespace-nowrap">
                            <button
                              type="button"
                              onClick={() => handleToggleResolved(item)}
                              disabled={busyErrorId === item.id}
                              className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-colors cursor-pointer disabled:opacity-50 ${
                                item.resolved
                                  ? "bg-gray-200 hover:bg-gray-300 text-gray-700"
                                  : "bg-red-600 hover:bg-red-500 text-white"
                              }`}
                            >
                              {busyErrorId === item.id
                                ? "Saving..."
                                : item.resolved
                                  ? "Reopen"
                                  : "Mark Fixed"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
