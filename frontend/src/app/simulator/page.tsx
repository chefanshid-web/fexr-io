// frontend/src/app/simulator/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import { api, JobApplication, UserResponse } from "@/lib/api";

interface Scenario {
  id: string;
  title: string;
  department: string;
  difficulty: "Medium" | "Hard" | "Extreme";
  description: string;
  targetRole: string;
  durationMins: number;
}

const DEFAULT_SCENARIOS: Scenario[] = [
  {
    id: "cloud-incident",
    title: "E-Commerce Peak Traffic Cloud Triage",
    department: "Cloud, Software & DevOps",
    difficulty: "Extreme",
    description: "A 150k TPS flash sale causes checkout backpressure and database thread exhaustion. Walk the CTO through real-time remediation.",
    targetRole: "Staff Software / Cloud Architect",
    durationMins: 7,
  },
  {
    id: "enterprise-sales",
    title: "Enterprise B2B Price Negotiation",
    department: "Sales & Commercial",
    difficulty: "Extreme",
    description: "A major Saudi government conglomerate demands a 35% discount during procurement review. Defend your margin and structure value-based terms.",
    targetRole: "Senior Sales Manager / VP",
    durationMins: 6,
  },
  {
    id: "gcc-tax-audit",
    title: "ZATCA E-Invoicing & VAT Compliance",
    department: "Finance & Accounting",
    difficulty: "Medium",
    description: "Demonstrate Phase 2 ZATCA integration compliance, XML cryptographic stamping, and cross-border GCC remittance handling.",
    targetRole: "Senior Accountant / Finance Lead",
    durationMins: 4,
  },
  {
    id: "project-safety-audit",
    title: "Clinical, HSE & Regulatory Compliance Review",
    department: "Healthcare, Engineering & Operations",
    difficulty: "Hard",
    description: "Defend operational QA/QC protocols, regulatory documentation, and incident escalation readiness before a senior GCC compliance panel.",
    targetRole: "Operations / Engineering / Clinical Lead",
    durationMins: 5,
  },
];

export default function SimulatorHubPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserResponse | null>(null);
  const [applications, setApplications] = useState<JobApplication[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedAppId, setSelectedAppId] = useState<string>("");

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        const [me, apps] = await Promise.all([api.getMe(), api.listApplications()]);
        setUser(me);
        setApplications(apps);
        if (apps.length > 0) {
          setSelectedAppId(apps[0].id);
        }
      } catch (err) {
        console.error("Failed to load simulator data:", err);
      } finally {
        setLoading(false);
      }
    }

    loadData();
  }, [router]);

  // Voice Token Health calculation (e.g. 8 mins remaining)
  const credits = user?.credits || 0;
  const arabicVoiceMins = Math.min(15, credits * 3 + 2);
  const isBatteryLow = arabicVoiceMins < 4;

  const handleStart = (scenarioId: string) => {
    const targetId = selectedAppId || applications[0]?.id || scenarioId;
    router.push(`/simulator/chat/${targetId}?scenario=${scenarioId}`);
  };

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-16">
      {/* Top Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link href="/dashboard" className="flex items-center hover:opacity-95 transition-opacity">
              <Logo size="md" />
            </Link>
            <span className="text-xs bg-indigo-50 text-indigo-700 px-2.5 py-0.5 rounded-full font-semibold border border-indigo-100">
              🎙️ Simulator Hub
            </span>
          </div>

          <div className="flex items-center gap-4">
            <Link
              href="/dashboard"
              className="text-xs font-semibold text-gray-600 hover:text-gray-900 transition-colors"
            >
              ← Back to Dashboard
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-8 space-y-8">
        {/* Token Health Battery Bar */}
        <section className="bg-white p-6 rounded-2xl border border-gray-200 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-gray-500">Token Health Bar</span>
              <span className="text-[10px] bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded-full font-bold">
                English: Unlimited Free
              </span>
            </div>
            <h2 className="text-sm font-bold text-gray-900">
              Arabic Voice Token Quota: {arabicVoiceMins} mins
            </h2>
            <p className="text-xs text-gray-500">
              Live browser voice recognition is 100% free. High-precision Arabic phonetic synthesis utilizes quota.
            </p>
          </div>

          {/* Visual Battery Bar */}
          <div className="w-full sm:w-64 space-y-1.5">
            <div className="flex justify-between text-[11px] font-bold">
              <span className={isBatteryLow ? "text-red-600" : "text-emerald-700"}>
                {arabicVoiceMins} mins remaining
              </span>
              <span className="text-gray-400">Max 15m</span>
            </div>
            <div className="w-full h-3.5 bg-gray-100 rounded-full overflow-hidden p-0.5 border border-gray-200">
              <div
                style={{ width: `${Math.min(100, (arabicVoiceMins / 15) * 100)}%` }}
                className={`h-full rounded-full transition-all duration-500 ${
                  isBatteryLow ? "bg-red-500 animate-pulse" : "bg-emerald-500"
                }`}
              />
            </div>
          </div>
        </section>

        {/* Application Selector (if candidate has analyzed jobs) */}
        {applications.length > 0 && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-blue-50/60 border border-blue-100 p-4 rounded-xl">
            <div className="text-xs">
              <span className="font-bold text-blue-900 block">Link to Candidate Application:</span>
              <span className="text-blue-700">The AI will customize scenario questions using your analyzed ATS job description.</span>
            </div>
            <select
              value={selectedAppId}
              onChange={(e) => setSelectedAppId(e.target.value)}
              className="px-3 py-1.5 bg-white border border-blue-200 rounded-lg text-xs font-semibold text-gray-800 outline-none focus:ring-2 focus:ring-blue-600 cursor-pointer"
            >
              {applications.map((app) => (
                <option key={app.id} value={app.id}>
                  {app.job_posting?.job_title} at {app.job_posting?.company_name} ({app.fit_score}% Fit)
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Staggered Scenario Cards Grid */}
        <section className="space-y-4">
          <div>
            <h2 className="text-base font-bold text-gray-900">GCC High-Stakes Interview Scenarios</h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Select an industry simulation below. Read questions on screen, speak answers into the mic, and face live challenges.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {DEFAULT_SCENARIOS.map((sc, idx) => (
              <div
                key={sc.id}
                style={{ animationDelay: `${idx * 100}ms` }}
                className="bg-white rounded-2xl p-6 border border-gray-200 shadow-sm hover:border-blue-500 hover:shadow-md transition-all duration-200 flex flex-col justify-between space-y-4 hover:scale-102 group animate-in fade-in slide-in-from-bottom-4"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-blue-600 bg-blue-50 px-2 py-0.5 rounded border border-blue-100">
                      {sc.department}
                    </span>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                        sc.difficulty === "Extreme"
                          ? "bg-red-100 text-red-800"
                          : sc.difficulty === "Hard"
                          ? "bg-amber-100 text-amber-800"
                          : "bg-green-100 text-green-800"
                      }`}
                    >
                      {sc.difficulty}
                    </span>
                  </div>

                  <h3 className="text-base font-bold text-gray-900 group-hover:text-blue-600 transition-colors">
                    {sc.title}
                  </h3>
                  <p className="text-xs text-gray-600 leading-relaxed font-sans">
                    {sc.description}
                  </p>
                </div>

                <div className="pt-3 border-t border-gray-100 flex items-center justify-between">
                  <span className="text-[11px] text-gray-500">
                    ⏱️ ~{sc.durationMins} mins • {sc.targetRole}
                  </span>
                  <button
                    onClick={() => handleStart(sc.id)}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-sm hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
                  >
                    <span>⚡</span> Start Simulation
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

