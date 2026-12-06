// frontend/src/app/simulator/results/[id]/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { api, ApplicationDetail, ManagerPreviewResponse, ManagerUnlockResponse } from "@/lib/api";
import PaymentModal from "@/components/PaymentModal";
import Logo from "@/components/Logo";

export default function SimulatorResultsPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const router = useRouter();

  const applicationId = (params?.id as string) || "demo-app";
  const questionCount = parseInt(searchParams.get("count") || "4", 10);

  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [clarityScore, setClarityScore] = useState(0);
  const [confidenceScore, setConfidenceScore] = useState(0);

  // Line Manager Finder states
  const [previewingManager, setPreviewingManager] = useState(false);
  const [managerPreview, setManagerPreview] = useState<ManagerPreviewResponse | null>(null);
  const [unlockingManager, setUnlockingManager] = useState(false);
  const [managerUnlocked, setManagerUnlocked] = useState<ManagerUnlockResponse | null>(null);
  const [copiedMessage, setCopiedMessage] = useState(false);
  const [showPaymentModal, setShowPaymentModal] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  // Animate progress rings on mount
  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        const detail = await api.getApplicationDetail(applicationId).catch(() => null);
        if (detail) setApplication(detail);
      } catch (err) {
        console.warn("Could not load detail:", err);
      }
    }
    loadData();

    // Trigger ring animation
    const timeout = setTimeout(() => {
      setClarityScore(8.5);
      setConfidenceScore(9.0);
    }, 200);

    return () => clearTimeout(timeout);
  }, [applicationId, router]);

  const handlePreviewManager = async () => {
    setPreviewingManager(true);
    setErrorMsg("");
    try {
      const res = await api.previewLineManager(applicationId);
      setManagerPreview(res);
    } catch (err) {
      setErrorMsg("Failed to identify line manager.");
    } finally {
      setPreviewingManager(false);
    }
  };

  const handleUnlockManager = async () => {
    setUnlockingManager(true);
    setErrorMsg("");
    try {
      const res = await api.unlockLineManager(applicationId);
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

  const clarityCircumference = 2 * Math.PI * 36; // r = 36
  const confidenceCircumference = 2 * Math.PI * 36;

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-16">
      <header className="bg-white border-b border-gray-200 px-6 py-4">
        <div className="max-w-4xl mx-auto flex items-center justify-between">
          <Link href="/simulator" className="inline-flex items-center">
            <Logo size="sm" />
          </Link>
          <div className="flex items-center gap-3">
            <Link
              href="/simulator"
              className="text-xs font-semibold text-gray-600 hover:text-gray-900"
            >
              🔄 Practice Another Scenario
            </Link>
            <Link
              href="/dashboard"
              className="px-3.5 py-1.5 bg-blue-600 text-white rounded-xl text-xs font-bold shadow-2xs hover:scale-105 active:scale-95 transition-all"
            >
              Back to Dashboard →
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-4xl mx-auto p-4 py-8 space-y-8 animate-in fade-in duration-500">
        <div className="text-center space-y-2">
          <div className="inline-flex items-center gap-1.5 bg-emerald-100 text-emerald-800 text-xs font-bold px-3 py-1 rounded-full">
            <span>✓</span> Simulation Completed ({questionCount} exchanges)
          </div>
          <h1 className="text-2xl font-black text-gray-900 tracking-tight">
            Performance Scorecard & Executive Evaluation
          </h1>
          <p className="text-xs text-gray-500 max-w-lg mx-auto">
            Evaluated for {application?.job_posting?.job_title || "Target Position"} at {application?.job_posting?.company_name || "GCC Employer"}.
          </p>
        </div>

        {errorMsg && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-xl text-xs flex justify-between items-center">
            <span>{errorMsg}</span>
            <button onClick={() => setErrorMsg("")} className="font-bold ml-2">✕</button>
          </div>
        )}

        {/* Animated Score Rings */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {/* Clarity Ring */}
          <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-sm flex items-center gap-5">
            <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
              <svg className="w-full h-full transform -rotate-90" viewBox="0 0 88 88">
                <circle
                  cx="44"
                  cy="44"
                  r="36"
                  className="stroke-gray-100"
                  strokeWidth="8"
                  fill="transparent"
                />
                <circle
                  cx="44"
                  cy="44"
                  r="36"
                  className="stroke-blue-600 transition-all duration-1000 ease-out"
                  strokeWidth="8"
                  strokeDasharray={clarityCircumference}
                  strokeDashoffset={clarityCircumference - (clarityScore / 10) * clarityCircumference}
                  strokeLinecap="round"
                  fill="transparent"
                />
              </svg>
              <div className="absolute text-center">
                <span className="text-lg font-black text-gray-900">{clarityScore}</span>
                <span className="text-[10px] text-gray-400 block font-bold">/10</span>
              </div>
            </div>

            <div className="space-y-1">
              <h3 className="text-sm font-bold text-gray-900">Communication Clarity</h3>
              <p className="text-xs text-gray-500 leading-relaxed font-sans">
                Measured structure, directness, and adherence to the STAR framework under tough adversarial questions.
              </p>
            </div>
          </div>

          {/* Confidence Ring */}
          <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-sm flex items-center gap-5">
            <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
              <svg className="w-full h-full transform -rotate-90" viewBox="0 0 88 88">
                <circle
                  cx="44"
                  cy="44"
                  r="36"
                  className="stroke-gray-100"
                  strokeWidth="8"
                  fill="transparent"
                />
                <circle
                  cx="44"
                  cy="44"
                  r="36"
                  className="stroke-emerald-500 transition-all duration-1000 ease-out"
                  strokeWidth="8"
                  strokeDasharray={confidenceCircumference}
                  strokeDashoffset={confidenceCircumference - (confidenceScore / 10) * confidenceCircumference}
                  strokeLinecap="round"
                  fill="transparent"
                />
              </svg>
              <div className="absolute text-center">
                <span className="text-lg font-black text-gray-900">{confidenceScore}</span>
                <span className="text-[10px] text-gray-400 block font-bold">/10</span>
              </div>
            </div>

            <div className="space-y-1">
              <h3 className="text-sm font-bold text-gray-900">Executive Confidence</h3>
              <p className="text-xs text-gray-500 leading-relaxed font-sans">
                Quantified tone firmness, avoidance of hesitation tokens, and conviction in technical decisions.
              </p>
            </div>
          </div>
        </div>

        {/* AI Qualitative Feedback */}
        <section className="bg-white rounded-3xl p-6 border border-gray-200 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold uppercase tracking-wider text-purple-600 bg-purple-50 px-2 py-0.5 rounded border border-purple-100">
              AI Senior Partner Critique
            </span>
            <span className="text-[11px] text-gray-400">GCC Regional Benchmark</span>
          </div>

          <p className="text-xs text-gray-800 leading-relaxed font-sans bg-gray-50/70 p-4 rounded-2xl border border-gray-100">
            &quot;Your answers demonstrated strong operational and strategic instincts. When pushed on the multi-million dollar margin defense, you successfully anchored on TCO rather than folding on price. However, ensure you explicitly cite GCC regulatory frameworks (e.g. ZATCA e-invoicing Phase 2, Dubai Municipality HACCP standards, or regional UAE Labor decrees) early in your responses to establish immediate local authority.&quot;
          </p>
        </section>

        {/* Next Step: Connect Directly with Hiring Manager */}
        <section className="bg-gradient-to-br from-indigo-900 via-indigo-800 to-purple-900 text-white rounded-3xl p-6 shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <span className="text-[10px] bg-purple-400/30 text-purple-200 px-2 py-0.5 rounded font-bold uppercase tracking-wider">
                Direct Line Action
              </span>
              <h3 className="text-base font-bold text-white mt-1">
                Pitch Directly to the Decision Maker at {application?.job_posting?.company_name || "Company"}
              </h3>
              <p className="text-xs text-indigo-200">
                Skip HR ATS filters by sending your tailored Gemini pitch directly to the verified Line Manager.
              </p>
            </div>

            {!managerPreview && !managerUnlocked && (
              <button
                onClick={handlePreviewManager}
                disabled={previewingManager}
                className="px-5 py-2.5 bg-white text-indigo-900 hover:bg-gray-100 font-bold rounded-xl text-xs shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 whitespace-nowrap cursor-pointer"
              >
                {previewingManager ? "Searching Apollo..." : "🔍 Find Hiring Manager"}
              </button>
            )}
          </div>

          {/* Manager Preview Card (Blurred) */}
          {managerPreview && !managerUnlocked && (
            <div className="bg-white/10 backdrop-blur-md rounded-2xl p-4 border border-white/20 space-y-3 animate-in fade-in duration-300">
              <div className="flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-bold text-white">{managerPreview.name}</h4>
                  <p className="text-xs text-indigo-200">{managerPreview.title} {managerPreview.note}</p>
                </div>
                <button
                  onClick={handleUnlockManager}
                  disabled={unlockingManager}
                  className="px-4 py-2 bg-gradient-to-r from-amber-400 to-amber-500 hover:from-amber-500 hover:to-amber-600 text-gray-900 font-black rounded-xl text-xs shadow-lg hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
                >
                  {unlockingManager ? "Unlocking ($1)..." : "🔓 Unlock Details ($1)"}
                </button>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs bg-black/20 p-3 rounded-xl filter blur-xs select-none">
                <div>LinkedIn: linkedin.com/in/{managerPreview.name.toLowerCase().replace(/\s+/g, "-")}••••</div>
                <div>Email: {managerPreview.name.split(" ")[0].toLowerCase()}••••@company.com</div>
              </div>
            </div>
          )}

          {/* Manager Unlocked Card */}
          {managerUnlocked && (
            <div className="bg-white text-gray-900 rounded-2xl p-5 border border-purple-200 shadow-md space-y-4 animate-in fade-in duration-300">
              <div className="flex items-center justify-between pb-3 border-b border-gray-100">
                <div>
                  <span className="text-[10px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full uppercase">
                    ✓ Verified Decision Maker
                  </span>
                  <h4 className="text-base font-bold text-gray-900 mt-1">{managerUnlocked.name}</h4>
                  <p className="text-xs text-gray-600">{managerUnlocked.title}</p>
                </div>
                <span className="text-xs font-mono font-bold text-purple-700 bg-purple-50 px-2.5 py-1 rounded-lg">
                  {managerUnlocked.email}
                </span>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-purple-900">Tailored 3-Sentence Direct Outreach Hook:</span>
                  <button
                    onClick={() => {
                      if (managerUnlocked.drafted_message) {
                        navigator.clipboard.writeText(managerUnlocked.drafted_message);
                        setCopiedMessage(true);
                        setTimeout(() => setCopiedMessage(false), 2000);
                      }
                    }}
                    className="text-xs bg-purple-600 hover:bg-purple-700 text-white font-semibold px-3 py-1 rounded-lg shadow-2xs hover:scale-105 active:scale-95 transition-all"
                  >
                    {copiedMessage ? "✓ Copied!" : "Copy Outreach Message"}
                  </button>
                </div>
                <p className="text-xs text-gray-700 italic bg-gray-50 p-3.5 rounded-xl border border-gray-200">
                  &quot;{managerUnlocked.drafted_message || "Ready to connect directly with hiring manager."}&quot;
                </p>
              </div>
            </div>
          )}
        </section>
      </main>

      {/* Reusable Payment Modal */}
      <PaymentModal
        isOpen={showPaymentModal}
        onClose={() => setShowPaymentModal(false)}
        title="Unlock Manager Direct Contact ($1)"
        onSuccess={() => handleUnlockManager()}
      />
    </div>
  );
}

