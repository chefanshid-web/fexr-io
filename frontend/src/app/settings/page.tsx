// frontend/src/app/settings/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import { api, UserResponse } from "@/lib/api";

export default function SettingsPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserResponse | null>(null);
  const [loading, setLoading] = useState(true);

  // Notification Preferences checkboxes
  const [emailOnReady, setEmailOnReady] = useState(true);
  const [productUpdates, setProductUpdates] = useState(false);
  const [gccMarketAlerts, setGccMarketAlerts] = useState(true);

  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [savedToast, setSavedToast] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        const [me, prefs] = await Promise.all([
          api.getMe(),
          api.getPreferences(),
        ]);
        setUser(me);
        if (prefs) {
          setEmailOnReady(Boolean(prefs.generation_complete_email));
          setProductUpdates(Boolean(prefs.product_updates_email));
          setGccMarketAlerts(Boolean(prefs.gcc_market_alerts));
        }
      } catch (err: any) {
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.includes("credentials") || msg.includes("token expired") || msg.includes("401")) {
          api.clearToken();
          router.replace("/login?expired=true");
          return;
        }
        setError(msg || "Failed to load user settings.");
      } finally {
        setLoading(false);
      }
    }

    loadData();
  }, [router]);

  const handleSavePreferences = async () => {
    setSaving(true);
    setError("");

    try {
      await api.updatePreferences({
        generation_complete_email: emailOnReady,
        product_updates_email: productUpdates,
        gcc_market_alerts: gccMarketAlerts,
      });
      setSavedToast(true);
      setTimeout(() => setSavedToast(false), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save preferences.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteAccount = async () => {
    setDeleting(true);
    setError("");
    try {
      await api.deleteAccount();
      api.clearToken();
      router.replace("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete your account right now.");
      setDeleting(false);
    }
  };

  const handleSignOut = () => {
    api.logout();
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center text-xs text-gray-500">
        Loading settings...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-16">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-20">
        <div className="max-w-3xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="flex items-center hover:opacity-95 transition-opacity"
            >
              <Logo size="md" />
            </Link>
            <span className="text-xs bg-gray-100 text-gray-600 px-2.5 py-0.5 rounded-full font-semibold">
              ⚙️ Account Settings
            </span>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="text-xs font-semibold text-gray-600 hover:text-gray-900 transition-colors"
            >
              ← Back to Dashboard
            </Link>
            <button
              type="button"
              onClick={handleSignOut}
              className="px-3 py-1.5 bg-red-50 hover:bg-red-100 text-red-700 rounded-lg text-xs font-bold transition-all border border-red-200"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-4 py-8 space-y-6 animate-in fade-in duration-300">
        <div className="space-y-1">
          <h1 className="text-2xl font-black text-gray-900 tracking-tight">Account Settings</h1>
          <p className="text-xs text-gray-500">
            Manage your verified email identity, notification preferences, and session.
          </p>
        </div>

        {error && (
          <div role="alert" className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-xs flex justify-between items-center">
            <span>{error}</span>
            <button type="button" aria-label="Dismiss error" onClick={() => setError("")} className="font-bold ml-2">✕</button>
          </div>
        )}

        {/* User Identity / Verified Email Card */}
        <section className="bg-white p-6 rounded-3xl border border-gray-200 shadow-sm space-y-4">
          <h2 className="text-sm font-bold uppercase tracking-wider text-gray-500">
            Account Identity
          </h2>

          <div className="flex items-center justify-between p-4 bg-gray-50 rounded-2xl border border-gray-200">
            <div>
              <span className="text-[11px] font-medium text-gray-500 block">Verified Email Address</span>
              <span className="text-sm font-bold text-gray-900">{user?.email || "candidate@flexir.ai"}</span>
            </div>
            <div className="flex items-center gap-1.5 px-3 py-1 bg-emerald-50 border border-emerald-200 rounded-full">
              <span className="text-xs text-emerald-700 font-bold">✓ Verified</span>
            </div>
          </div>
        </section>

        {/* Notification Preferences Card */}
        <section className="bg-white p-6 rounded-3xl border border-gray-200 shadow-sm space-y-6">
          <div className="space-y-1">
            <h2 className="text-base font-bold text-gray-900">Notification Preferences</h2>
            <p className="text-xs text-gray-500">
              Select which emails you would like to receive from FLEXIR.AI.
            </p>
          </div>

          <div className="space-y-4">
            {/* Checkbox 1: Email me when my package is ready */}
            <label className="flex items-start gap-3 p-3.5 rounded-2xl border border-gray-200 hover:border-blue-400 hover:bg-blue-50/20 transition-all cursor-pointer">
              <input
                type="checkbox"
                checked={emailOnReady}
                onChange={(e) => setEmailOnReady(e.target.checked)}
                className="mt-0.5 w-4 h-4 text-blue-600 rounded border-gray-300 focus:ring-blue-500 cursor-pointer"
              />
              <div className="space-y-0.5">
                <span className="text-xs font-bold text-gray-900 block">
                  Email me when my package is ready
                </span>
                <span className="text-[11px] text-gray-500 block">
                  Receive an immediate notification once Bot 4 finishes synthesizing your ATS CV, cover letter, prep pack, and brief.
                </span>
              </div>
            </label>

            {/* Checkbox 2: Product updates */}
            <label className="flex items-start gap-3 p-3.5 rounded-2xl border border-gray-200 hover:border-blue-400 hover:bg-blue-50/20 transition-all cursor-pointer">
              <input
                type="checkbox"
                checked={productUpdates}
                onChange={(e) => setProductUpdates(e.target.checked)}
                className="mt-0.5 w-4 h-4 text-blue-600 rounded border-gray-300 focus:ring-blue-500 cursor-pointer"
              />
              <div className="space-y-0.5">
                <span className="text-xs font-bold text-gray-900 block">
                  Product updates
                </span>
                <span className="text-[11px] text-gray-500 block">
                  Get notified about new features, interview simulation updates, and GCC career intelligence datasets.
                </span>
              </div>
            </label>
            {/* Checkbox 3: GCC Market Alerts */}
            <label className="flex items-start gap-3 p-3.5 rounded-2xl border border-gray-200 hover:border-blue-400 hover:bg-blue-50/20 transition-all cursor-pointer">
              <input
                type="checkbox"
                checked={gccMarketAlerts}
                onChange={(e) => setGccMarketAlerts(e.target.checked)}
                className="mt-0.5 w-4 h-4 text-blue-600 rounded border-gray-300 focus:ring-blue-500 cursor-pointer"
              />
              <div className="space-y-0.5">
                <span className="text-xs font-bold text-gray-900 block">
                  GCC market &amp; hiring alerts
                </span>
                <span className="text-[11px] text-gray-500 block">
                  Receive curated UAE/GCC role market updates relevant to your saved career target.
                </span>
              </div>
            </label>
          </div>

          {/* Action buttons */}
          <div className="pt-2 border-t border-gray-100 flex items-center justify-between">
            <button
              type="button"
              onClick={handleSavePreferences}
              disabled={saving}
              className="px-6 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-2 cursor-pointer"
            >
              {saving ? (
                <>
                  <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  <span>Saving...</span>
                </>
              ) : (
                <span>Save Preferences</span>
              )}
            </button>

            {savedToast && (
              <span className="text-xs font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-xl animate-in fade-in duration-200">
                ✓ Preferences Saved Successfully
              </span>
            )}
          </div>
        </section>

        {/* Sign Out Card */}
        <section className="bg-white p-6 rounded-3xl border border-gray-200 shadow-sm flex items-center justify-between">
          <div className="space-y-0.5">
            <h3 className="text-xs font-bold text-gray-900">Session Management</h3>
            <p className="text-[11px] text-gray-500">Sign out of your active session on this device.</p>
          </div>
          <button
            type="button"
            onClick={handleSignOut}
            className="px-5 py-2.5 bg-gray-100 hover:bg-gray-200 text-gray-800 rounded-xl text-xs font-bold transition-all hover:scale-105 active:scale-95 cursor-pointer"
          >
            Sign Out
          </button>
        </section>

        <section className="bg-white p-6 rounded-3xl border border-red-200 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <h3 className="text-xs font-bold text-red-900">Delete Account &amp; Data</h3>
              <p className="text-[11px] text-gray-600">
                Deactivate your account and remove access to your stored profile in accordance with UAE PDPL.
              </p>
            </div>
            {!confirmDelete && (
              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                className="px-4 py-2 bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 rounded-xl text-xs font-bold cursor-pointer"
              >
                Delete Account
              </button>
            )}
          </div>
          {confirmDelete && (
            <div className="rounded-2xl border border-red-200 bg-red-50 p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-red-800">
                This action immediately signs you out and deactivates your account. Continue?
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmDelete(false)}
                  disabled={deleting}
                  className="px-3 py-1.5 rounded-lg bg-white border border-gray-300 text-gray-700 font-semibold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleDeleteAccount}
                  disabled={deleting}
                  className="px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 text-white font-bold disabled:opacity-50 cursor-pointer"
                >
                  {deleting ? "Deleting..." : "Confirm Delete"}
                </button>
              </div>
            </div>
          )}
        </section>

        <footer className="pt-2 flex items-center justify-center gap-4 text-[11px] text-gray-500">
          <Link href="/privacy" className="hover:text-gray-800 hover:underline transition-colors">
            Privacy Policy (UAE PDPL)
          </Link>
          <span>•</span>
          <Link href="/terms" className="hover:text-gray-800 hover:underline transition-colors">
            Terms of Service
          </Link>
        </footer>
      </main>
    </div>
  );
}
