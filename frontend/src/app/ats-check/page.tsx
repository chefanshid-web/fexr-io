"use client";

import { LanguageSwitch, usePublicLanguage } from "@/components/usePublicLanguage";
import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import Logo from "@/components/Logo";
import PublicFooter from "@/components/PublicFooter";
import HitlClarificationModal from "@/components/ats/HitlClarificationModal";
import AtsResultsView from "@/components/ats/AtsResultsView";
import { api, CVSessionResponse } from "@/lib/api";

const STORAGE_SESSION_KEY = "flexir_ats_session_id";
const MAX_CLIENT_BYTES = 10 * 1024 * 1024;

function AtsCheckWorkspace() {
  const { t } = usePublicLanguage();
  const router = useRouter();
  const searchParams = useSearchParams();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [session, setSession] = useState<CVSessionResponse | null>(null);
  const [targetRole, setTargetRole] = useState("");
  const [targetMarket, setTargetMarket] = useState("UAE/GCC");
  const [pageMode, setPageMode] = useState<"1-page" | "2-page">("1-page");
  const [jobDescription, setJobDescription] = useState("");

  const [uploading, setUploading] = useState(false);
  const [resuming, setResuming] = useState(false);
  const [submittingHitl, setSubmittingHitl] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [exporting, setExporting] = useState<"pdf" | "docx" | null>(null);
  const [error, setError] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [focusActionId, setFocusActionId] = useState<string | null>(null);

  const persistSessionId = useCallback(
    (id: string | null) => {
      try {
        if (id) {
          window.localStorage.setItem(STORAGE_SESSION_KEY, id);
          router.replace(`/ats-check?session_id=${encodeURIComponent(id)}`, { scroll: false });
        } else {
          window.localStorage.removeItem(STORAGE_SESSION_KEY);
          router.replace("/ats-check", { scroll: false });
        }
      } catch {
        // Ignore storage restrictions
      }
    },
    [router]
  );

  // Resume session from URL ?session_id=... or localStorage on mount/refresh
  useEffect(() => {
    const urlId = searchParams.get("session_id");
    let savedId = urlId;
    if (!savedId) {
      try {
        savedId = window.localStorage.getItem(STORAGE_SESSION_KEY);
      } catch {
        savedId = null;
      }
    }
    if (!savedId || session?.session_id === savedId) return;

    let active = true;
    setResuming(true);
    api
      .getAtsSession(savedId)
      .then((res) => {
        if (!active) return;
        setSession(res);
        setPageMode(res.page_mode);
        if (res.status === "AWAITING_USER_INPUT" && res.hitl_questions.length > 0) {
          setModalOpen(true);
        }
      })
      .catch(() => {
        if (active) {
          try {
            window.localStorage.removeItem(STORAGE_SESSION_KEY);
          } catch {
            // ignore
          }
        }
      })
      .finally(() => {
        if (active) setResuming(false);
      });

    return () => {
      active = false;
    };
  }, [searchParams, session?.session_id]);

  const handleFileUpload = async (file?: File | null) => {
    if (!file) return;
    setError("");
    if (file.size > MAX_CLIENT_BYTES) {
      setError("File exceeds the 10 MB limit. Please upload a smaller PDF or DOCX.");
      return;
    }

    setUploading(true);
    try {
      const res = await api.createAtsSession({
        file,
        targetRole,
        targetMarket,
        pageMode,
        jobDescription,
      });
      setSession(res);
      persistSessionId(res.session_id);
      if (res.hitl_questions.length > 0) {
        setFocusActionId(null);
        setModalOpen(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not scan this CV.");
    } finally {
      setUploading(false);
    }
  };

  const handleClarifySubmit = async (
    answers: Record<string, unknown>,
    actionId?: string | null
  ) => {
    if (!session) return;
    setSubmittingHitl(true);
    setError("");
    try {
      const updated = await api.clarifyAtsSession(session.session_id, {
        answers,
        focus_action_id: actionId || undefined,
        target_role: targetRole.trim() || undefined,
        target_market: targetMarket,
        job_description: jobDescription.trim() || undefined,
        page_mode: pageMode,
      });
      setSession(updated);
      setModalOpen(false);
      setFocusActionId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not apply clarifications.");
    } finally {
      setSubmittingHitl(false);
    }
  };

  const handleTogglePageMode = async (nextMode: "1-page" | "2-page") => {
    if (!session) return;
    setPageMode(nextMode);
    setRegenerating(true);
    setError("");
    try {
      const updated = await api.regenerateAtsSession(session.session_id, {
        page_mode: nextMode,
      });
      setSession(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not regenerate layout.");
    } finally {
      setRegenerating(false);
    }
  };

  const handleExport = async (format: "pdf" | "docx") => {
    if (!session) return;
    setExporting(format);
    setError("");
    try {
      await api.downloadAtsExport(session.session_id, format, session.page_mode);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setExporting(null);
    }
  };

  const handleReset = () => {
    setSession(null);
    setModalOpen(false);
    setFocusActionId(null);
    setError("");
    persistSessionId(null);
  };

  return (
    <div className="public-entry ledger-shell min-h-screen pb-24">
      <header className="sticky top-0 z-30 border-b hairline bg-[var(--surface-base)]/92 backdrop-blur-md">
        <div className="mx-auto flex flex-wrap max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/match" className="flex items-center gap-2.5">
            <Logo size="md" variant="light" />
          </Link>
          <div className="flex flex-wrap items-center gap-3 text-sm font-semibold">
            <LanguageSwitch />
            <Link href="/how-it-works" className="text-[var(--ink-muted)] hover:text-[var(--ink-primary)]">
              {t("How It Works", "كيف يعمل")}
            </Link>
            <Link href="/tools" className="text-[var(--ink-muted)] hover:text-[var(--ink-primary)]">
              {t("UAE Tools", "أدوات الإمارات")}
            </Link>
            <Link href="/match" className="text-[var(--ink-muted)] hover:text-[var(--ink-primary)]">
              {t("Match", "المطابقة")}
            </Link>
            {session && (
              <button type="button" onClick={handleReset} className="slate-ghost">
                {t("Scan Another CV", "افحص سيرة أخرى")}
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6">
        <div className="space-y-2">
          <span className="inline-block rounded-full border border-[var(--status-verified)]/40 bg-[var(--status-verified)]/10 px-3 py-1 font-mono text-xs font-bold text-[var(--status-verified)]">
            {t("Free ATS CV check", "فحص مجاني للسيرة الذاتية")}
          </span>
          <h1 className="font-display text-3xl text-[var(--ink-primary)] sm:text-4xl">
            {t("Is your CV easy for hiring software to read?", "هل تستطيع أنظمة التوظيف قراءة سيرتك بسهولة؟")}
          </h1>
          <p className="max-w-3xl text-xs sm:text-sm text-[var(--ink-muted)]">
            {t("Upload your CV to check its formatting, identify missing information and review suggested improvements. You stay in control of every change.", "ارفع سيرتك لفحص التنسيق والبيانات الناقصة ومراجعة التحسينات المقترحة. أنت تقرر كل تغيير.")}
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-panel border border-[var(--status-critical)]/50 bg-[var(--status-critical)]/10 px-4 py-3 text-xs text-[var(--ink-primary)]"
          >
            {error}
          </div>
        )}

        {(uploading || resuming) && (
          <div
            role="status"
            className="ledger-panel flex items-center gap-3 rounded-panel p-5 text-sm text-[var(--ink-primary)]"
          >
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-[var(--accent-brass)] border-t-transparent" />
            <span>
              {resuming
                ? "Resuming your verified ATS session..."
                : "Scanning document structure... (This may take a few seconds)"}
            </span>
          </div>
        )}

        {!session && !uploading && !resuming && (
          <section className="ledger-panel rounded-panel p-6 space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-[var(--ink-muted)]">
                  {t("Target role (optional)", "الوظيفة المطلوبة (اختياري)")}
                </label>
                <input
                  type="text"
                  placeholder="e.g. Retail Billing & Store Executive"
                  value={targetRole}
                  onChange={(e) => setTargetRole(e.target.value)}
                  className="ledger-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-[var(--ink-muted)]">
                  {t("Target market", "السوق المستهدف")}
                </label>
                <select
                  value={targetMarket}
                  onChange={(e) => setTargetMarket(e.target.value)}
                  className="ledger-input"
                >
                  <option value="UAE/GCC">UAE / GCC</option>
                  <option value="Global">International / Remote</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-[var(--ink-muted)]">
                  {t("Export layout", "تنسيق الملف")}
                </label>
                <select
                  value={pageMode}
                  onChange={(e) =>
                    setPageMode(e.target.value === "2-page" ? "2-page" : "1-page")
                  }
                  className="ledger-input"
                >
                  <option value="1-page">1-Page Compact</option>
                  <option value="2-page">2-Page Detailed</option>
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-[var(--ink-muted)]">
                {t("Job description (optional)", "الوصف الوظيفي (اختياري)")}
              </label>
              <textarea
                rows={3}
                placeholder="Paste job requirements here..."
                value={jobDescription}
                onChange={(e) => setJobDescription(e.target.value)}
                className="ledger-input"
              />
            </div>

            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                handleFileUpload(e.dataTransfer.files?.[0]);
              }}
              className="flex flex-col items-center justify-center gap-3 rounded-panel border-2 border-dashed hairline bg-[var(--surface-recessed)] px-6 py-10 text-center"
            >
              <p className="text-sm font-bold text-[var(--ink-primary)]">
                {t("Upload a PDF or DOCX CV (up to 10 MB and 10 pages)", "ارفع سيرة PDF أو DOCX حتى ١٠ ميغابايت و١٠ صفحات")}
              </p>
              <p className="text-xs text-[var(--ink-muted)]">
                {t("We can read scanned PDFs and multi-column CVs.", "يمكننا قراءة الملفات الممسوحة والسير متعددة الأعمدة.")}
              </p>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt"
                onChange={(e) => handleFileUpload(e.target.files?.[0])}
                className="hidden"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="brass-cta"
              >
                {t("Check My CV Free", "افحص سيرتي مجانًا")}
              </button>
            </div>
          </section>
        )}

        {session && (
          <AtsResultsView
            session={session}
            regenerating={regenerating}
            exporting={exporting}
            onTogglePageMode={handleTogglePageMode}
            onOpenFixModal={(actionId) => {
              setFocusActionId(actionId || null);
              setModalOpen(true);
            }}
            onExport={handleExport}
          />
        )}
      </main>

      {session && (
        <HitlClarificationModal
          open={modalOpen}
          questions={session.hitl_questions}
          initialAnswers={session.user_answers}
          focusQuestionId={focusActionId}
          submitting={submittingHitl}
          baseScore={session.score_breakdown.after_total}
          onClose={() => {
            setModalOpen(false);
            setFocusActionId(null);
          }}
          onSubmit={handleClarifySubmit}
        />
      )}
      <PublicFooter activePath="/ats-check" />
    </div>
  );
}

export default function AtsCheckPage() {
  return (
    <Suspense
      fallback={
        <div className="ledger-shell flex min-h-screen items-center justify-center text-xs text-[var(--ink-muted)]">
          Loading ATS Check...
        </div>
      }
    >
      <AtsCheckWorkspace />
    </Suspense>
  );
}
