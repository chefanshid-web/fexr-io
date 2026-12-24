// frontend/src/app/simulator/page.tsx
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import Logo from "@/components/Logo";
import { api, JobApplication, UserResponse } from "@/lib/api";

interface Scenario {
  id: string;
  title: string;
  department: string;
  difficulty: "medium" | "hard" | "executive";
  description: string;
  targetRole: string;
  companyName: string;
  durationMins: number;
}

interface ResumableInterview {
  id: string;
  role: string;
  company: string;
  answered: number;
  total: number;
  updatedAt: number;
}

const DEFAULT_SCENARIOS: Scenario[] = [
  {
    id: "enterprise-sales",
    title: "Enterprise B2B Revenue & Margin Defense",
    department: "Sales & Commercial",
    difficulty: "executive",
    description:
      "A major UAE/KSA enterprise prospect demands a 35% discount during procurement review. Defend value, protect margins, and structure a winning close.",
    targetRole: "Sales Executive",
    companyName: "Majid Al Futtaim",
    durationMins: 6,
  },
  {
    id: "cloud-incident",
    title: "Peak Traffic Cloud & API Resilience",
    department: "Software, Cloud & AI",
    difficulty: "executive",
    description:
      "A 150k TPS flash sale triggers checkout backpressure and DB pool exhaustion. Walk the hiring VP through live triage, rollback, and SLA recovery.",
    targetRole: "Senior Software Engineer",
    companyName: "Careem",
    durationMins: 7,
  },
  {
    id: "gcc-tax-audit",
    title: "UAE Corporate Tax & ZATCA Compliance",
    department: "Finance & Audit",
    difficulty: "medium",
    description:
      "Demonstrate IFRS governance, Phase 2 ZATCA cryptographic e-invoicing readiness, and clean statutory audit controls across GCC entities.",
    targetRole: "Senior Accountant",
    companyName: "Emirates NBD",
    durationMins: 5,
  },
  {
    id: "project-safety-audit",
    title: "GCC Operations, HSE & Stakeholder Alignment",
    department: "Operations, Healthcare & Engineering",
    difficulty: "hard",
    description:
      "Defend QA/QC governance, regulatory compliance, and cross-functional escalation readiness before a senior GCC leadership panel.",
    targetRole: "Operations Manager",
    companyName: "DP World",
    durationMins: 5,
  },
];

function SimulatorHubContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryAppId = searchParams.get("application_id") || "";
  const autoStart = searchParams.get("autostart") === "1";

  const [user, setUser] = useState<UserResponse | null>(null);
  const [applications, setApplications] = useState<JobApplication[]>([]);
  const [selectedAppId, setSelectedAppId] = useState<string>(queryAppId);
  const [customRole, setCustomRole] = useState("");
  const [customCompany, setCustomCompany] = useState("");
  const [difficulty, setDifficulty] = useState<"medium" | "hard" | "executive">("executive");
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [resumable, setResumable] = useState<ResumableInterview | null>(null);

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login?next=%2Fsimulator");
      return;
    }

    let cancelled = false;

    async function init() {
      try {
        const [me, apps] = await Promise.all([api.getMe(), api.listApplications()]);
        if (cancelled) return;
        setUser(me);
        setApplications(apps);

        const unlockedList = apps.filter(
          (a) => a.is_unlocked || a.status === "package_ready" || a.status === "outreach_sent"
        );
        const visibleList = unlockedList.length > 0 ? unlockedList : apps;
        const initialApp = queryAppId || visibleList[0]?.id || "";
        setSelectedAppId(initialApp);

        try {
          const raw = localStorage.getItem("flexir_last_interview");
          if (raw) {
            const parsed = JSON.parse(raw) as Partial<ResumableInterview>;
            const fresh =
              typeof parsed.updatedAt === "number" &&
              Date.now() - parsed.updatedAt < 30 * 24 * 60 * 60 * 1000;
            if (parsed.id && fresh) {
              setResumable({
                id: String(parsed.id),
                role: String(parsed.role || "Interview"),
                company: String(parsed.company || "GCC employer"),
                answered: Number(parsed.answered) || 0,
                total: Number(parsed.total) || 5,
                updatedAt: Number(parsed.updatedAt) || Date.now(),
              });
            }
          }
        } catch {
          // ignore malformed or unavailable storage
        }

        if (autoStart && queryAppId) {
          setStarting(true);
          const session = await api.startVoiceSimulator({
            application_id: queryAppId,
            difficulty: "executive",
          });
          if (!cancelled) {
            router.replace(`/simulator/chat/${session.session_id}`);
          }
          return;
        }
      } catch (err) {
        if (!cancelled) {
          setStarting(false);
          setErrorMsg(err instanceof Error ? err.message : "Failed to load simulator workspace.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    init();
    return () => {
      cancelled = true;
    };
  }, [router, queryAppId, autoStart]);

  const handleLaunchForApplication = async () => {
    if (!selectedAppId || starting) return;
    setErrorMsg("");
    setStarting(true);
    try {
      const session = await api.startVoiceSimulator({
        application_id: selectedAppId,
        difficulty,
      });
      router.push(`/simulator/chat/${session.session_id}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to start voice interview session.");
      setStarting(false);
    }
  };

  const handleLaunchCustomOrScenario = async (role: string, company: string, desc?: string) => {
    if (!role.trim() || starting) return;
    setErrorMsg("");
    setStarting(true);
    try {
      const session = await api.startVoiceSimulator({
        target_role: role.trim(),
        company_name: company.trim() || "Leading GCC Enterprise",
        job_description: desc || "",
        difficulty,
      });
      router.push(`/simulator/chat/${session.session_id}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to start voice interview session.");
      setStarting(false);
    }
  };

  const credits = user?.credits || 0;
  const unlockedApps = applications.filter((a) => a.is_unlocked || a.status === "package_ready" || a.status === "outreach_sent");
  const selectableApps = unlockedApps.length > 0 ? unlockedApps : applications;

  if (starting && autoStart) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col items-center justify-center p-6 space-y-4">
        <div className="w-12 h-12 rounded-2xl bg-blue-600/20 border border-blue-500/40 flex items-center justify-center">
          <span className="w-5 h-5 border-2 border-blue-400 border-t-transparent rounded-full animate-spin" />
        </div>
        <div className="text-center space-y-1">
          <h1 className="text-base font-bold text-white">Preparing Your Voice Interview Room...</h1>
          <p className="text-xs text-slate-400">
            Generating 5 UAE/GCC interview questions tailored to your job description and CV.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 pb-16">
      {/* Top Navigation */}
      <header className="bg-slate-900/90 border-b border-slate-800 sticky top-0 z-20 backdrop-blur-md">
        <div className="max-w-6xl mx-auto px-4 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link href="/dashboard" className="flex items-center hover:opacity-95 transition-opacity">
              <Logo size="md" variant="light" />
            </Link>
            <span className="text-[11px] bg-blue-950/80 text-blue-300 px-2.5 py-0.5 rounded-full font-bold border border-blue-800/80 inline-flex items-center gap-1.5">
              <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                <line x1="12" x2="12" y1="19" y2="22" />
              </svg>
              Voice Mock Interview
            </span>
          </div>

          <div className="flex items-center gap-4">
            <span className="hidden sm:inline text-[11px] text-emerald-400 font-semibold bg-emerald-950/60 border border-emerald-800/80 px-2.5 py-0.5 rounded-full">
              100% Free Native Voice Practice ({credits} credits preserved)
            </span>
            <Link
              href="/dashboard"
              className="text-xs font-semibold text-slate-300 hover:text-white transition-colors"
            >
              &larr; Back to Dashboard
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-8 space-y-8">
        {errorMsg && (
          <div
            role="alert"
            className="bg-rose-950/60 border border-rose-800 text-rose-200 px-4 py-3 rounded-2xl text-xs flex justify-between items-center"
          >
            <span>{errorMsg}</span>
            <button type="button" onClick={() => setErrorMsg("")} className="font-bold ms-3 text-rose-300 cursor-pointer">
              ×
            </button>
          </div>
        )}

        {resumable ? (
          <section className="bg-slate-900 border border-blue-800/60 rounded-3xl p-5 sm:p-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0 space-y-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-blue-300">
                In progress
              </span>
              <p className="text-sm font-bold text-white truncate">
                {resumable.role} · {resumable.company}
              </p>
              <div className="flex items-center gap-2 pt-1">
                <div className="h-1.5 w-40 max-w-full rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-blue-500"
                    style={{
                      width: `${Math.min(
                        100,
                        Math.round((resumable.answered / Math.max(1, resumable.total)) * 100)
                      )}%`,
                    }}
                  />
                </div>
                <span className="text-[11px] text-slate-400 tabular-nums">
                  {resumable.answered} of {resumable.total} answered
                </span>
              </div>
            </div>
            <Link
              href={`/simulator/chat/${resumable.id}`}
              className="btn-primary rounded-xl px-4 py-2.5 text-xs font-bold text-white shrink-0"
            >
              Resume interview &rarr;
            </Link>
          </section>
        ) : null}

        {/* Hero Launchpad: Job-Linked or Standalone Voice Interview */}
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Card 1: Practice for an Unlocked / Analyzed Job */}
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4 shadow-xl">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400 bg-emerald-950/80 border border-emerald-800/80 px-2.5 py-0.5 rounded-full">
                Tailored to Your Unlocked Job
              </span>
              <span className="text-[11px] text-slate-400">5 Spoken Questions + STAR Coaching</span>
            </div>

            <div>
              <h1 className="text-lg font-extrabold text-white">Practice for an Active Application</h1>
              <p className="text-xs text-slate-400 mt-1">
                AI Recruiter reads each role-specific UAE/GCC question aloud. Speak your answer via microphone and receive instant STAR scoring &amp; model rewrites.
              </p>
            </div>

            {loading ? (
              <div className="text-xs text-slate-400 py-4">Loading your job applications...</div>
            ) : selectableApps.length > 0 ? (
              <div className="space-y-3">
                <label htmlFor="simulator-app-select" className="sr-only">
                  Select job application
                </label>
                <select
                  id="simulator-app-select"
                  name="application_id"
                  value={selectedAppId}
                  onChange={(e) => setSelectedAppId(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs font-semibold text-slate-100 outline-none focus:border-blue-500"
                >
                  {selectableApps.map((app) => {
                    const fitScore = app.job_fit_score ?? app.fit_score;
                    const isScored =
                      app.score_status !== "insufficient_data" &&
                      typeof fitScore === "number" &&
                      Number.isFinite(fitScore);
                    const scoreLabel = isScored
                      ? `${Math.round(fitScore)}% Job Fit`
                      : "Insufficient data";
                    return (
                      <option key={app.id} value={app.id}>
                        {app.job_posting?.job_title || "Role"} at {app.job_posting?.company_name || "Company"} ({scoreLabel})
                      </option>
                    );
                  })}
                </select>

                <div className="flex items-center gap-2">
                  {(["medium", "hard", "executive"] as const).map((lvl) => (
                    <button
                      key={lvl}
                      type="button"
                      onClick={() => setDifficulty(lvl)}
                      className={`px-3 py-1.5 rounded-xl text-[11px] font-bold capitalize border transition-all cursor-pointer ${
                        difficulty === lvl
                          ? "bg-blue-600 text-white border-blue-500"
                          : "bg-slate-950 text-slate-400 border-slate-800 hover:text-white"
                      }`}
                    >
                      {lvl} Panel
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  onClick={handleLaunchForApplication}
                  disabled={!selectedAppId || starting}
                  className="w-full py-3 btn-primary rounded-xl text-xs font-bold text-white flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60"
                >
                  <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                    <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                    <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                    <line x1="12" x2="12" y1="19" y2="22" />
                  </svg>
                  <span>{starting ? "Launching Voice Room..." : "Start Voice Mock Interview"}</span>
                </button>
              </div>
            ) : (
              <div className="bg-slate-950/70 border border-slate-800 rounded-2xl p-4 text-xs text-slate-400">
                No analyzed applications found yet. Unlock any job on your{" "}
                <Link href="/dashboard" className="text-blue-400 hover:underline font-semibold">
                  Dashboard
                </Link>{" "}
                or start a standalone role interview on the right.
              </div>
            )}
          </div>

          {/* Card 2: Standalone Role Practice */}
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4 shadow-xl">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-blue-400 bg-blue-950/80 border border-blue-800/80 px-2.5 py-0.5 rounded-full">
                Custom Role Practice
              </span>
              <span className="text-[11px] text-slate-400">Browser Speech STT + TTS</span>
            </div>

            <div>
              <h2 className="text-lg font-extrabold text-white">Practice Any Target UAE/GCC Role</h2>
              <p className="text-xs text-slate-400 mt-1">
                Enter any target role and employer to generate a fresh 5-question spoken panel tailored to your CV profile.
              </p>
            </div>

            <div className="space-y-3">
              <input
                type="text"
                value={customRole}
                onChange={(e) => setCustomRole(e.target.value)}
                placeholder="Target Role (e.g., Sales Executive, Senior Accountant, Registered Nurse)"
                className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-blue-500"
              />
              <input
                type="text"
                value={customCompany}
                onChange={(e) => setCustomCompany(e.target.value)}
                placeholder="Target Employer (optional, e.g., Majid Al Futtaim, Careem, Emirates NBD)"
                className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-blue-500"
              />
              <button
                type="button"
                onClick={() => handleLaunchCustomOrScenario(customRole, customCompany)}
                disabled={!customRole.trim() || starting}
                className="w-full py-3 bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-800 disabled:text-slate-500 text-white rounded-xl text-xs font-bold transition-all cursor-pointer"
              >
                {starting ? "Generating Questions..." : "Launch Custom Voice Session"}
              </button>
            </div>
          </div>
        </section>

        {/* Quick-Launch GCC Industry Scenarios */}
        <section className="space-y-4">
          <div>
            <h2 className="text-base font-bold text-white">UAE &amp; GCC Executive Scenario Presets</h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Zero paid voice APIs required. Speak naturally into your phone or laptop mic, or type if you are in a noisy space.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {DEFAULT_SCENARIOS.map((sc) => (
              <div
                key={sc.id}
                className="bg-slate-900 rounded-2xl p-6 border border-slate-800 hover:border-blue-500/60 transition-all flex flex-col justify-between space-y-4"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-blue-300 bg-blue-950/70 px-2.5 py-0.5 rounded border border-blue-800/70">
                      {sc.department}
                    </span>
                    <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                      {sc.difficulty}
                    </span>
                  </div>
                  <h3 className="text-base font-bold text-white">{sc.title}</h3>
                  <p className="text-xs text-slate-400 leading-relaxed">{sc.description}</p>
                </div>

                <div className="pt-3 border-t border-slate-800 flex items-center justify-between">
                  <span className="text-[11px] text-slate-400">
                    ~{sc.durationMins} mins • {sc.targetRole} ({sc.companyName})
                  </span>
                  <button
                    type="button"
                    disabled={starting}
                    onClick={() => handleLaunchCustomOrScenario(sc.targetRole, sc.companyName, sc.description)}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-xs font-bold transition-all cursor-pointer disabled:opacity-60"
                  >
                    Start Voice Session
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}

export default function SimulatorHubPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-950 flex items-center justify-center text-xs text-slate-400">
          Loading Voice Simulator...
        </div>
      }
    >
      <SimulatorHubContent />
    </Suspense>
  );
}
