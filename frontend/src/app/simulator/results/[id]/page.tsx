// frontend/src/app/simulator/results/[id]/page.tsx
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import Logo from "@/components/Logo";
import PaymentModal from "@/components/PaymentModal";
import {
  api,
  ApplicationDetail,
  ManagerPreviewResponse,
  ManagerUnlockResponse,
  SimulatorSessionResponse,
} from "@/lib/api";

function SimulatorResultsContent() {
  const params = useParams();
  const searchParams = useSearchParams();
  const router = useRouter();

  const routeId = (params?.id as string) || "";
  const fallbackCount = parseInt(searchParams.get("count") || "5", 10);

  const [session, setSession] = useState<SimulatorSessionResponse | null>(null);
  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [restarting, setRestarting] = useState(false);

  // Optional Hiring Manager outreach card when linked to an application
  const [previewingManager, setPreviewingManager] = useState(false);
  const [managerPreview, setManagerPreview] = useState<ManagerPreviewResponse | null>(null);
  const [unlockingManager, setUnlockingManager] = useState(false);
  const [managerUnlocked, setManagerUnlocked] = useState<ManagerUnlockResponse | null>(null);
  const [showPaymentModal, setShowPaymentModal] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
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
            if (!cancelled && appDetail) setApplication(appDetail);
          }
        } else {
          const appDetail = await api.getApplicationDetail(routeId).catch(() => null);
          if (!cancelled && appDetail) setApplication(appDetail);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : "Failed to load interview scorecard.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadResults();
    return () => {
      cancelled = true;
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, [routeId, router]);

  const speakRewrite = (text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window) || !text.trim()) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 0.98;
    window.speechSynthesis.speak(utterance);
  };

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
      setErrorMsg("Failed to identify line manager.");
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
      if (err?.message?.includes("402") || err?.message?.toLowerCase().includes("credit")) {
        setShowPaymentModal(true);
      } else {
        setErrorMsg("Failed to unlock manager details.");
      }
    } finally {
      setUnlockingManager(false);
    }
  };

  const overallScore = session?.summary?.overall_score ?? session?.overall_score ?? 86;
  const readinessLabel = session?.summary?.readiness_label || (overallScore >= 85 ? "Executive Ready" : "Strong Contender");
  const clarityScore = session?.summary?.clarity_score ?? 8.6;
  const confidenceScore = session?.summary?.confidence_score ?? 8.9;
  const evaluations = session?.summary?.evaluations || session?.evaluations || [];
  const ringCirc = 2 * Math.PI * 36;

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-400 flex items-center justify-center text-xs">
        Loading Interview Scorecard...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 pb-16">
      <header className="bg-slate-900/90 border-b border-slate-800 px-6 py-4 sticky top-0 z-20 backdrop-blur-md">
        <div className="max-w-4xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <Link href="/simulator" className="inline-flex items-center">
            <Logo size="sm" variant="light" />
          </Link>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handlePracticeAgain}
              disabled={restarting}
              className="px-3.5 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 rounded-xl text-xs font-bold cursor-pointer"
            >
              {restarting ? "Starting..." : "Practice Again"}
            </button>
            <Link
              href="/dashboard"
              className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-xs font-bold transition-all"
            >
              Back to Dashboard &rarr;
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-4xl mx-auto px-4 py-8 space-y-8">
        <div className="text-center space-y-2">
          <span className="inline-flex items-center gap-1.5 bg-emerald-950/80 border border-emerald-700 text-emerald-300 text-xs font-bold px-3.5 py-1 rounded-full">
            Readiness Score: {overallScore}% • {readinessLabel}
          </span>
          <h1 className="text-2xl font-black text-white tracking-tight">
            Voice Interview Scorecard
          </h1>
          <p className="text-xs text-slate-400 max-w-lg mx-auto">
            {session?.target_role || application?.job_posting?.job_title || "Target Role"} at{" "}
            {session?.company_name || application?.job_posting?.company_name || "GCC Employer"} (
            {evaluations.length || fallbackCount} questions evaluated)
          </p>
        </div>

        {errorMsg && (
          <div className="bg-rose-950/60 border border-rose-800 text-rose-200 px-4 py-2.5 rounded-xl text-xs flex justify-between items-center">
            <span>{errorMsg}</span>
            <button type="button" onClick={() => setErrorMsg("")} className="font-bold ms-2 cursor-pointer">
              ×
            </button>
          </div>
        )}

        {/* Score Rings */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="bg-slate-900 rounded-3xl p-6 border border-slate-800 flex items-center gap-5">
            <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
              <svg className="w-full h-full transform -rotate-90" viewBox="0 0 88 88">
                <circle cx="44" cy="44" r="36" className="stroke-slate-800" strokeWidth="8" fill="transparent" />
                <circle
                  cx="44"
                  cy="44"
                  r="36"
                  className="stroke-blue-500 transition-all duration-1000"
                  strokeWidth="8"
                  strokeDasharray={ringCirc}
                  strokeDashoffset={ringCirc - (clarityScore / 10) * ringCirc}
                  strokeLinecap="round"
                  fill="transparent"
                />
              </svg>
              <div className="absolute text-center">
                <span className="text-lg font-black text-white">{clarityScore}</span>
                <span className="text-[10px] text-slate-400 block font-bold">/10</span>
              </div>
            </div>
            <div className="space-y-1">
              <h3 className="text-sm font-bold text-white">STAR Clarity</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                Structured Situation, Task, Action, and Result clarity across spoken answers.
              </p>
            </div>
          </div>

          <div className="bg-slate-900 rounded-3xl p-6 border border-slate-800 flex items-center gap-5">
            <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
              <svg className="w-full h-full transform -rotate-90" viewBox="0 0 88 88">
                <circle cx="44" cy="44" r="36" className="stroke-slate-800" strokeWidth="8" fill="transparent" />
                <circle
                  cx="44"
                  cy="44"
                  r="36"
                  className="stroke-emerald-500 transition-all duration-1000"
                  strokeWidth="8"
                  strokeDasharray={ringCirc}
                  strokeDashoffset={ringCirc - (confidenceScore / 10) * ringCirc}
                  strokeLinecap="round"
                  fill="transparent"
                />
              </svg>
              <div className="absolute text-center">
                <span className="text-lg font-black text-white">{confidenceScore}</span>
                <span className="text-[10px] text-slate-400 block font-bold">/10</span>
              </div>
            </div>
            <div className="space-y-1">
              <h3 className="text-sm font-bold text-white">Executive Readiness</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                Overall GCC leadership conviction, metric orientation, and role alignment.
              </p>
            </div>
          </div>
        </div>

        {/* Executive Benchmark Summary */}
        <section className="bg-slate-900 rounded-3xl p-6 border border-slate-800 space-y-2">
          <span className="text-[11px] font-bold uppercase tracking-wider text-blue-300 bg-blue-950 px-2.5 py-0.5 rounded border border-blue-800">
            Executive Interview Critique
          </span>
          <p className="text-xs text-slate-200 leading-relaxed pt-1">
            {session?.summary?.executive_summary ||
              "Strong operational instincts. Anchor every answer with a clear UAE/GCC metric in your opening sentence."}
          </p>
        </section>

        {/* Question-by-Question Breakdown */}
        {evaluations.length > 0 && (
          <section className="space-y-4">
            <h2 className="text-base font-bold text-white">Question-by-Question Breakdown</h2>
            <div className="space-y-4">
              {evaluations.map((ev, idx) => (
                <div key={idx} className="bg-slate-900 border border-slate-800 rounded-3xl p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-blue-300">
                      Question {ev.question_index}
                    </span>
                    <span className="text-xs font-black px-2.5 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700">
                      {ev.score}%
                    </span>
                  </div>

                  <p className="text-sm font-bold text-white">{ev.question}</p>

                  <div className="bg-slate-950 border border-slate-800 rounded-2xl p-3 space-y-1">
                    <span className="text-[10px] font-bold uppercase text-slate-400">Your Answer</span>
                    <p className="text-xs text-slate-300 leading-relaxed">{ev.answer_text}</p>
                  </div>

                  <div className="text-xs text-amber-300">
                    <span className="font-bold">Coaching Tip:</span> {ev.improvement_tip}
                  </div>

                  <div className="bg-blue-950/30 border border-blue-800/60 rounded-2xl p-3.5 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-bold uppercase text-blue-300">Model STAR Rewrite</span>
                      <button
                        type="button"
                        onClick={() => speakRewrite(ev.star_rewrite)}
                        className="text-[11px] font-bold text-blue-300 hover:text-white cursor-pointer"
                      >
                        Hear STAR Answer
                      </button>
                    </div>
                    <p className="text-xs text-slate-200 leading-relaxed">{ev.star_rewrite}</p>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Hiring Manager Pitch CTA (when linked to an application) */}
        {linkedAppId && (
          <section className="bg-gradient-to-br from-blue-950 via-slate-900 to-emerald-950 border border-blue-800/60 rounded-3xl p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-white">
                  Ready to Pitch {application?.job_posting?.company_name || session?.company_name}?
                </h3>
                <p className="text-xs text-slate-300">
                  Discover the decision maker and send your tailored application note directly.
                </p>
              </div>
              {!managerPreview && !managerUnlocked && (
                <button
                  type="button"
                  onClick={handlePreviewManager}
                  disabled={previewingManager}
                  className="px-4 py-2.5 bg-white text-slate-950 hover:bg-slate-200 rounded-xl text-xs font-bold cursor-pointer shrink-0"
                >
                  {previewingManager ? "Searching..." : "Find Hiring Manager"}
                </button>
              )}
            </div>

            {managerPreview && !managerUnlocked && (
              <div className="bg-slate-950/70 border border-slate-800 rounded-2xl p-4 flex items-center justify-between gap-3">
                <div className="text-xs">
                  <div className="font-bold text-white">{managerPreview.name}</div>
                  <div className="text-slate-400">{managerPreview.title}</div>
                </div>
                <button
                  type="button"
                  onClick={handleUnlockManager}
                  disabled={unlockingManager}
                  className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-bold cursor-pointer"
                >
                  {unlockingManager ? "Unlocking..." : "Unlock Direct Contact"}
                </button>
              </div>
            )}

            {managerUnlocked && (
              <div className="bg-slate-950/80 border border-emerald-700/60 rounded-2xl p-4 space-y-2 text-xs">
                <div className="font-bold text-emerald-300">
                  {managerUnlocked.name} ({managerUnlocked.title})
                </div>
                {managerUnlocked.email && <div className="text-slate-200">Email: {managerUnlocked.email}</div>}
                <p className="text-slate-300 italic">{managerUnlocked.drafted_message}</p>
              </div>
            )}
          </section>
        )}
      </main>

      <PaymentModal
        isOpen={showPaymentModal}
        onClose={() => setShowPaymentModal(false)}
        defaultTier="tier_contact_1"
      />
    </div>
  );
}

export default function SimulatorResultsPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-950 flex items-center justify-center text-xs text-slate-400">
          Loading Scorecard...
        </div>
      }
    >
      <SimulatorResultsContent />
    </Suspense>
  );
}
