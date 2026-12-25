// frontend/src/app/simulator/results/[id]/page.tsx
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import PaymentModal from "@/components/PaymentModal";
import ScorecardReport from "@/components/simulator/ScorecardReport";
import {
  AlertIcon,
  ArrowLeftIcon,
  SparkIcon,
} from "@/components/simulator/Icons";
import {
  api,
  ApplicationDetail,
  ManagerPreviewResponse,
  ManagerUnlockResponse,
  SimulatorSessionResponse,
} from "@/lib/api";
import { useSpeechSynthesis } from "@/lib/simulator/useSpeechSynthesis";

function SimulatorResultsContent() {
  const params = useParams();
  const router = useRouter();

  const routeId = (params?.id as string) || "";

  const [session, setSession] = useState<SimulatorSessionResponse | null>(null);
  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [restarting, setRestarting] = useState(false);
  const [loadError, setLoadError] = useState("");

  // Optional Hiring Manager outreach card when linked to an application
  const [previewingManager, setPreviewingManager] = useState(false);
  const [managerPreview, setManagerPreview] = useState<ManagerPreviewResponse | null>(null);
  const [unlockingManager, setUnlockingManager] = useState(false);
  const [managerUnlocked, setManagerUnlocked] = useState<ManagerUnlockResponse | null>(null);
  const [showPaymentModal, setShowPaymentModal] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const speech = useSpeechSynthesis({ language: "en-US", muted: false });

  useEffect(() => {
    const returnTo = `/simulator/results/${routeId}`;
    if (!api.isAuthenticated()) {
      router.replace(`/login?next=${encodeURIComponent(returnTo)}`);
      return;
    }

    let cancelled = false;

    async function loadResults() {
      try {
        const sess = await api.getSimulatorSession(routeId).catch(() => null);
        if (cancelled) return;

        if (sess) {
          setSession(sess);
          if (sess.application_id) {
            const appDetail = await api.getApplicationDetail(sess.application_id).catch(() => null);
            if (!cancelled && appDetail) {
              setApplication(appDetail);
              if (appDetail.has_unlocked_manager && appDetail.line_manager_info) {
                const lm = appDetail.line_manager_info as any;
                setManagerUnlocked({
                  name: lm.name || "Hiring Manager",
                  title: lm.title || "Direct Manager",
                  linkedin_url: lm.linkedin_url,
                  email: lm.email,
                  drafted_message: lm.drafted_message || "",
                  is_fallback: Boolean(lm.is_fallback),
                });
              }
            }
          }
          return;
        }

        // Legacy links may point at an application rather than a session.
        const appDetail = await api.getApplicationDetail(routeId).catch(() => null);
        if (cancelled) return;
        if (appDetail) {
          setApplication(appDetail);
          if (appDetail.has_unlocked_manager && appDetail.line_manager_info) {
            const lm = appDetail.line_manager_info as any;
            setManagerUnlocked({
              name: lm.name || "Hiring Manager",
              title: lm.title || "Direct Manager",
              linkedin_url: lm.linkedin_url,
              email: lm.email,
              drafted_message: lm.drafted_message || "",
              is_fallback: Boolean(lm.is_fallback),
            });
          }
        } else {
          setLoadError("This scorecard could not be found, or it belongs to another account.");
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(
            err instanceof Error ? err.message : "Failed to load the interview scorecard."
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadResults();
    return () => {
      cancelled = true;
      speech.stop();
    };
    // `speech` is stable; reloading on speech state would refetch the session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routeId, router]);

  const handlePracticeAgain = async () => {
    if (restarting) return;
    setRestarting(true);
    setErrorMsg("");
    try {
      const started = await api.startVoiceSimulator({
        application_id: session?.application_id || application?.id || undefined,
        target_role: session?.target_role || application?.job_posting?.job_title || undefined,
        company_name: session?.company_name || application?.job_posting?.company_name || undefined,
        difficulty: session?.difficulty || "executive",
      });
      router.push(`/simulator/chat/${started.session_id}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not start a new practice session.");
      setRestarting(false);
    }
  };

  const linkedAppId = session?.application_id || application?.id;

  const handlePreviewManager = async () => {
    if (!linkedAppId) return;
    setPreviewingManager(true);
    setErrorMsg("");
    try {
      const res = await api.previewLineManager(linkedAppId);
      setManagerPreview(res);
    } catch {
      setErrorMsg("Could not identify the hiring manager for this role.");
    } finally {
      setPreviewingManager(false);
    }
  };

  const handleUnlockManager = async () => {
    if (!linkedAppId) return;
    setUnlockingManager(true);
    setErrorMsg("");
    try {
      const res = await api.unlockLineManager(linkedAppId);
      setManagerUnlocked(res);
    } catch (err: any) {
      const msg = err instanceof Error ? err.message : "Could not unlock the manager details.";
      if (msg.includes("402") || msg.toLowerCase().includes("insufficient credits")) {
        setShowPaymentModal(true);
      } else {
        setErrorMsg(msg);
      }
    } finally {
      setUnlockingManager(false);
    }
  };

  useEffect(() => {
    if (loading || !linkedAppId || typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    if (params.get("payment") !== "success") return;
    window.history.replaceState({}, "", `/simulator/results/${routeId}`);
    void (async () => {
      setErrorMsg("Payment pending verification.");
      if (!(await api.confirmPendingCheckout())) {
        setErrorMsg("Payment unconfirmed. Check your wallet before retrying.");
        return;
      }
      for (let i = 0; i < 6; i += 1) {
        const me = await api.getMe().catch(() => null);
        if (me && (me.contact_credits ?? me.credits ?? 0) >= 1) break;
        await new Promise((r) => setTimeout(r, 1500));
      }
      await handleUnlockManager();
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, linkedAppId]);

  const evaluations = session?.summary?.evaluations || session?.evaluations || [];
  const role =
    session?.target_role || application?.job_posting?.job_title || "Target role";
  const company =
    session?.company_name || application?.job_posting?.company_name || "GCC employer";

  if (loading) {
    return (
      <div className="room-shell min-h-screen">
        <div className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
          <div className="h-32 animate-pulse rounded-panel bg-white/5" />
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="h-24 animate-pulse rounded-panel bg-white/5" />
            <div className="h-24 animate-pulse rounded-panel bg-white/5" />
            <div className="h-24 animate-pulse rounded-panel bg-white/5" />
          </div>
          <div className="h-48 animate-pulse rounded-panel bg-white/5" />
        </div>
      </div>
    );
  }

  if (loadError || (!session && !application)) {
    return (
      <div className="room-shell flex min-h-screen items-center justify-center px-4">
        <div className="room-panel w-full max-w-md p-6 text-center">
          <span className="mx-auto grid h-11 w-11 place-items-center rounded-full border border-caution/30 bg-caution/10 text-caution">
            <AlertIcon size={20} />
          </span>
          <h1 className="mt-4 text-[18px] font-semibold text-mist-100">
            This scorecard is unavailable
          </h1>
          <p className="mt-2 text-[13px] leading-relaxed text-mist-300">
            {loadError ||
              "We could not find this interview. Start a new session from the simulator."}
          </p>
          <button
            type="button"
            onClick={() => router.push("/simulator")}
            className="room-action mt-6"
          >
            Back to simulator
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="room-shell min-h-screen">
      <header className="no-print sticky top-0 z-30 border-b border-white/10 bg-ink-950/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-4xl items-center gap-3 px-4 sm:px-6">
          <Link
            href="/simulator"
            className="inline-flex items-center gap-1.5 rounded-control px-2.5 py-2 text-[12px] font-medium text-mist-500 transition-colors hover:bg-white/5 hover:text-mist-100"
          >
            <ArrowLeftIcon size={16} />
            <span className="hidden sm:inline">Simulator</span>
          </Link>

          <span aria-hidden="true" className="h-6 w-px bg-white/10" />

          <Link href="/dashboard" className="shrink-0" aria-label="FLEXIR.AI dashboard">
            <Logo size="sm" variant="light" showText={false} />
          </Link>

          <div className="min-w-0 flex-1">
            <p className="truncate text-[13px] font-semibold text-mist-100">Interview scorecard</p>
            <p className="truncate text-[11px] text-mist-600">
              {role} · {company}
            </p>
          </div>

          <Link href="/dashboard" className="room-ghost !px-3 !py-1.5 !text-[12px]">
            Dashboard
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
        {errorMsg ? (
          <div
            role="alert"
            className="no-print mb-6 flex items-start justify-between gap-3 rounded-control border border-critical/30 bg-critical/10 px-4 py-3 text-[12.5px] text-critical"
          >
            <span className="flex items-start gap-2">
              <AlertIcon size={14} className="mt-0.5 shrink-0" />
              {errorMsg}
            </span>
            <button
              type="button"
              onClick={() => setErrorMsg("")}
              className="font-semibold underline-offset-2 hover:underline"
            >
              Dismiss
            </button>
          </div>
        ) : null}

        <ScorecardReport
          sessionId={session?.session_id || routeId}
          role={role}
          company={company}
          status={session?.status || (evaluations.length ? "completed" : "in_progress")}
          totalQuestions={session?.total_questions || evaluations.length || 5}
          evaluations={evaluations}
          summary={session?.summary}
          sessionOverall={session?.overall_score}
          restarting={restarting}
          speaking={speech.speaking}
          onPracticeAgain={() => void handlePracticeAgain()}
          onSpeak={(text) => speech.speak(text, { force: true })}
        />

        {linkedAppId ? (
          <section className="no-print room-panel mt-8 space-y-4 border-signal/20 p-5 sm:p-6">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="inline-flex items-center gap-2 text-[11px] font-semibold text-signal-400">
                  <SparkIcon size={14} /> Next step
                </p>
                <h2 className="mt-1 text-[16px] font-semibold text-mist-100">
                  Ready to pitch {company}?
                </h2>
                <p className="mt-1 text-[12.5px] text-mist-500">
                  Find the decision maker and send a tailored note that references this practice
                  run.
                </p>
              </div>
              {!managerPreview && !managerUnlocked ? (
                <button
                  type="button"
                  onClick={() => void handlePreviewManager()}
                  disabled={previewingManager}
                  className="room-action shrink-0 !py-2.5 !text-[12.5px]"
                >
                  {previewingManager ? "Searching…" : "Find hiring manager"}
                </button>
              ) : null}
            </div>

            {managerPreview && !managerUnlocked ? (
              <div className="flex flex-col gap-3 rounded-control border border-white/10 bg-white/[0.03] p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="text-[13px] font-semibold text-mist-100">{managerPreview.name}</p>
                  <p className="text-[12px] text-mist-500">{managerPreview.title}</p>
                </div>
                <button
                  type="button"
                  onClick={() => void handleUnlockManager()}
                  disabled={unlockingManager}
                  className="room-action shrink-0 !py-2 !text-[12px]"
                >
                  {unlockingManager ? "Unlocking…" : "Unlock direct contact"}
                </button>
              </div>
            ) : null}

            {managerUnlocked ? (
              <div className="space-y-2 rounded-control border border-positive/25 bg-positive/5 p-4 text-[12.5px]">
                <p className="font-semibold text-positive">
                  {managerUnlocked.name}
                  {managerUnlocked.title ? ` · ${managerUnlocked.title}` : ""}
                </p>
                {managerUnlocked.email ? (
                  <p className="text-mist-200">Email: {managerUnlocked.email}</p>
                ) : null}
                <p className="italic leading-relaxed text-mist-300">
                  {managerUnlocked.drafted_message}
                </p>
              </div>
            ) : null}
          </section>
        ) : null}
      </main>

      <PaymentModal
        isOpen={showPaymentModal}
        onClose={() => setShowPaymentModal(false)}
        defaultTier="tier_contact_1"
        allowedTiers={["tier_contact_1"]}
        applicationId={linkedAppId || null}
        addManager
        returnPath={`/simulator/results/${routeId}`}
      />
    </div>
  );
}

export default function SimulatorResultsPage() {
  return (
    <Suspense
      fallback={
        <div className="room-shell flex min-h-screen items-center justify-center text-[13px] text-mist-500">
          Loading scorecard…
        </div>
      }
    >
      <SimulatorResultsContent />
    </Suspense>
  );
}
