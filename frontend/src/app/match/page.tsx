"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import JourneyStepper from "@/components/JourneyStepper";
import SamplePackModal from "@/components/SamplePackModal";
import { api, InstantMatchItem, InstantMatchResponse, PublicReviewsResponse } from "@/lib/api";

const ROLE_PRESETS = [
  "Software Engineer",
  "Product Manager",
  "Financial Accountant",
  "Registered Nurse",
  "Civil / MEP Engineer",
  "Sales & Growth",
  "Supply Chain & Operations",
  "HR & Talent",
  "Hospitality & Culinary",
];

const EXPERIENCE_LEVELS = [
  { id: "early", label: "0-2 yrs" },
  { id: "mid", label: "2-5 yrs" },
  { id: "senior", label: "5+ yrs" },
];

const WORK_MODES = [
  { id: "either", label: "Any (Hybrid / Onsite / Remote)" },
  { id: "remote", label: "Remote Only" },
  { id: "office", label: "Onsite / GCC Relocate" },
];

const GCC_MARKETS = [
  { id: "ae", label: "UAE (Dubai / Abu Dhabi)" },
  { id: "sa", label: "Saudi Arabia (Riyadh)" },
  { id: "qa", label: "Qatar (Doha)" },
];

const parseLinkedInSlug = (raw: string): { valid: boolean; normalized?: string; error?: string } => {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { valid: false, error: "Paste your LinkedIn link, like linkedin.com/in/yourname" };
  }
  const hasLinkedIn = /linkedin\.com/i.test(trimmed);
  if (!hasLinkedIn) {
    return { valid: false, error: "That doesn't look like a LinkedIn profile link (expected linkedin.com/in/yourname)." };
  }
  const match = trimmed.match(/linkedin\.com\/(?:mwlite\/)?(?:in|pub)\/([^/?#]+)/i);
  if (!match || !match[1]) {
    return { valid: false, error: "Please paste a profile link like linkedin.com/in/yourname." };
  }
  const slug = decodeURIComponent(match[1]).trim().toLowerCase();
  if (slug === "me") {
    return {
      valid: false,
      error: "That link opens whoever is signed in, not you. Copy your public linkedin.com/in/yourname URL.",
    };
  }
  return { valid: true, normalized: `https://www.linkedin.com/in/${slug}` };
};

export default function InstantMatchPage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [mode, setMode] = useState<"linkedin" | "quiz">("linkedin");
  const [linkedinInput, setLinkedinInput] = useState("");
  const [linkedInRoleOverride, setLinkedInRoleOverride] = useState("");
  const [targetRole, setTargetRole] = useState("Software Engineer");
  const [experienceLevel, setExperienceLevel] = useState("mid");
  const [workMode, setWorkMode] = useState("either");
  const [country, setCountry] = useState("ae");
  const [skillsInput, setSkillsInput] = useState("");

  const [loading, setLoading] = useState(false);
  const [loadingLabel, setLoadingLabel] = useState("Finding hiring teams & decision makers...");
  const [error, setError] = useState("");
  const [results, setResults] = useState<InstantMatchResponse | null>(null);
  const [comparisonTab, setComparisonTab] = useState<"flexir" | "ai_slop">("flexir");
  const [referralCode, setReferralCode] = useState<string | null>(null);
  const [showSamplePack, setShowSamplePack] = useState(false);
  const [publicReviews, setPublicReviews] = useState<PublicReviewsResponse | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const ref = (params.get("ref") || "").trim().toUpperCase();
      if (ref) {
        localStorage.setItem("flexir_referral_code", ref);
        setReferralCode(ref);
      } else {
        const stored = (localStorage.getItem("flexir_referral_code") || "").trim().toUpperCase();
        if (stored) setReferralCode(stored);
      }
    }
    api.getPublicReviews(6).then((data) => setPublicReviews(data)).catch(() => null);
  }, []);

  const runLinkedInMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const parsed = parseLinkedInSlug(linkedinInput);
    if (!parsed.valid || !parsed.normalized) {
      setError(parsed.error || "Invalid LinkedIn URL.");
      return;
    }

    setLoading(true);
    setLoadingLabel("Resolving LinkedIn ID via Apify/Apollo & matching hiring decision makers...");
    try {
      const res = await api.publicInstantMatch({
        linkedin_url: parsed.normalized,
        target_role: linkedInRoleOverride.trim() || undefined,
        work_mode: workMode,
        country,
        skills: skillsInput
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setResults(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate instant matches.");
    } finally {
      setLoading(false);
    }
  };

  const runQuizMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!targetRole.trim()) {
      setError("Please select or enter your target role.");
      return;
    }
    setLoading(true);
    setLoadingLabel("Scanning active GCC & growth companies hiring now...");
    try {
      const res = await api.publicInstantMatch({
        target_role: targetRole.trim(),
        experience_level: experienceLevel,
        work_mode: workMode,
        country,
        skills: skillsInput
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setResults(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate instant matches.");
    } finally {
      setLoading(false);
    }
  };

  const handleResumeUpload = async (file?: File) => {
    if (!file) return;
    setError("");
    if (!/\.(pdf|docx|doc|txt)$/i.test(file.name)) {
      setError("Please drop a PDF or DOCX resume.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError("That file is over 10 MB. Please upload a smaller copy.");
      return;
    }

    setLoading(true);
    setLoadingLabel("Extracting your resume & drafting personalized manager hooks...");
    try {
      const res = await api.publicInstantMatchFromResume(file, country, workMode);
      setResults(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to inspect resume.");
    } finally {
      setLoading(false);
    }
  };

  const handleUnlockHandoff = (selectedMatch?: InstantMatchItem) => {
    if (typeof window !== "undefined" && results) {
      sessionStorage.setItem(
        "flexir_match_handoff",
        JSON.stringify({
          candidate_name: results.candidate_name || "",
          target_job_title: selectedMatch?.job_title || results.inferred_role,
          linkedin_url: results.linkedin_url || "",
          skills: results.inferred_skills || [],
          company_name: selectedMatch?.company_name || "",
        })
      );
    }
    if (api.isAuthenticated()) {
      router.push("/dashboard");
    } else {
      router.push(referralCode ? `/login?ref=${encodeURIComponent(referralCode)}` : "/login");
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 selection:bg-emerald-500 selection:text-white pb-24 sm:pb-12 overflow-x-hidden max-w-full">
      {/* Top Navbar */}
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-5xl mx-auto px-3 sm:px-4 py-3 flex flex-wrap items-center justify-between gap-2 min-w-0">
          <Link href="/match" className="inline-flex items-center gap-2.5 shrink-0">
            <Logo size="md" variant="light" />
          </Link>

          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            {referralCode && (
              <span className="hidden sm:inline-flex items-center gap-1.5 text-[11px] font-semibold text-blue-300 bg-blue-950/60 border border-blue-800/80 px-2.5 py-1 rounded-full">
                Referral Applied ({referralCode})
              </span>
            )}
            <span className="hidden sm:inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-400 bg-emerald-950/60 border border-emerald-800/80 px-2.5 py-1 rounded-full">
              1st Job Application FREE
            </span>
            <Link
              href="/tools"
              className="hidden sm:inline-flex px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-bold text-emerald-300 transition-colors"
            >
              UAE Tools
            </Link>
            <Link
              href={
                api.isAuthenticated()
                  ? "/dashboard"
                  : referralCode
                  ? `/login?ref=${encodeURIComponent(referralCode)}`
                  : "/login"
              }
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-bold text-white transition-colors"
            >
              {api.isAuthenticated() ? "Open Workspace" : "Sign In"}
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-3 sm:px-4 py-6 sm:py-12 space-y-8 sm:space-y-10 min-w-0">
        <div className="max-w-3xl mx-auto">
          <JourneyStepper currentStep={1} variant="dark" />
        </div>

        {/* Zero-Signup Hero Hook */}
        <section className="text-center space-y-5 max-w-3xl mx-auto">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-950/70 border border-blue-800/80 text-blue-300 text-[11px] font-bold tracking-wide">
            <span>No signup required to preview matches</span>
            <span className="text-slate-500">•</span>
            <span className="text-emerald-400">60-second scan</span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-black tracking-tight text-white leading-[1.08]">
            See who&apos;s hiring for your role{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 to-blue-500">
              and who to email directly.
            </span>
          </h1>

          <p className="text-sm sm:text-base text-slate-400 max-w-2xl mx-auto leading-relaxed">
            A job post gets 1,000+ applicants. Decision makers still read concise direct notes. Check your CV match score,
            verified HR email guidance, and watermark-free tailored pack in 60 seconds.
          </p>

          <div className="flex items-center justify-center gap-3 pt-1">
            <button
              type="button"
              onClick={() => setShowSamplePack(true)}
              className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-emerald-500/50 text-emerald-300 text-xs font-bold shadow-md cursor-pointer transition-all"
            >
              See a Real Sample Pack
            </button>
          </div>
        </section>

        {/* Zero-Signup Input Card */}
        <section className="max-w-2xl mx-auto bg-slate-900/90 border border-slate-800 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6">
          {/* Switcher: LinkedIn/Resume vs 60-Second Quiz */}
          <div className="flex items-center justify-between gap-2 bg-slate-950 p-1.5 rounded-2xl border border-slate-800">
            <button
              type="button"
              onClick={() => {
                setMode("linkedin");
                setError("");
              }}
              className={`flex-1 py-2 px-3 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                mode === "linkedin"
                  ? "bg-gradient-to-r from-emerald-600 to-blue-600 text-white shadow-md"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              LinkedIn / Drop Resume
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("quiz");
                setError("");
              }}
              className={`flex-1 py-2 px-3 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                mode === "quiz"
                  ? "bg-gradient-to-r from-emerald-600 to-blue-600 text-white shadow-md"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              60-Second Quick Quiz
            </button>
          </div>

          {error && (
            <div className="bg-rose-950/60 border border-rose-800 text-rose-200 px-4 py-3 rounded-xl text-xs flex items-center justify-between">
              <span>{error}</span>
              <button type="button" onClick={() => setError("")} className="font-bold ml-3 cursor-pointer">
                Close
              </button>
            </div>
          )}

          {mode === "linkedin" ? (
            <form onSubmit={runLinkedInMatch} className="space-y-4">
              <div className="space-y-1.5">
                <label className="block text-xs font-bold text-slate-300">
                  Your LinkedIn profile link
                </label>
                <div className="flex flex-col sm:flex-row gap-2.5">
                  <input
                    type="text"
                    value={linkedinInput}
                    onChange={(e) => setLinkedinInput(e.target.value)}
                    placeholder="linkedin.com/in/yourname"
                    className="flex-1 px-4 py-3 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 outline-none"
                  />
                  <button
                    type="submit"
                    disabled={loading}
                    className="px-6 py-3 rounded-xl bg-gradient-to-r from-emerald-500 to-blue-600 hover:from-emerald-400 hover:to-blue-500 text-white text-xs font-black shadow-lg disabled:opacity-60 cursor-pointer whitespace-nowrap"
                  >
                    {loading ? "Matching..." : "Find My Matches"}
                  </button>
                </div>
                <p className="text-[11px] text-slate-500">
                  Open your LinkedIn profile and copy its public address (not /in/me).
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    Target Role (optional — auto-detected from LinkedIn ID)
                  </label>
                  <input
                    type="text"
                    value={linkedInRoleOverride}
                    onChange={(e) => setLinkedInRoleOverride(e.target.value)}
                    placeholder="Leave blank to auto-detect from LinkedIn ID"
                    className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    Market
                  </label>
                  <select
                    value={country}
                    onChange={(e) => setCountry(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white outline-none focus:border-blue-500"
                  >
                    {GCC_MARKETS.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Instant Drop Resume Bar */}
              <div className="pt-2 border-t border-slate-800 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <span>No LinkedIn handy?</span>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => fileInputRef.current?.click()}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-emerald-400 font-bold text-xs cursor-pointer transition-colors"
                  >
                    Check My CV (PDF / DOCX)
                  </button>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.doc,.docx,.txt"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) handleResumeUpload(f);
                      e.target.value = "";
                    }}
                  />
                </div>

                <div className="flex items-center gap-3 text-[11px] text-slate-400">
                  <span>100% free preview</span>
                  <span>•</span>
                  <span>No signup</span>
                </div>
              </div>
            </form>
          ) : (
            <form onSubmit={runQuizMatch} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-300 mb-2">
                  1. What role are you targeting?
                </label>
                <div className="flex flex-wrap gap-2 mb-2.5">
                  {ROLE_PRESETS.map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => setTargetRole(preset)}
                      className={`px-3 py-1.5 rounded-full text-[11px] font-bold border transition-all cursor-pointer ${
                        targetRole === preset
                          ? "bg-emerald-600/20 border-emerald-500 text-emerald-300"
                          : "bg-slate-950 border-slate-800 text-slate-400 hover:text-white"
                      }`}
                    >
                      {preset}
                    </button>
                  ))}
                </div>
                <input
                  type="text"
                  value={targetRole}
                  onChange={(e) => setTargetRole(e.target.value)}
                  placeholder="Or type exact job title..."
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white outline-none focus:border-emerald-500"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    2. Experience
                  </label>
                  <select
                    value={experienceLevel}
                    onChange={(e) => setExperienceLevel(e.target.value)}
                    className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white outline-none"
                  >
                    {EXPERIENCE_LEVELS.map((lv) => (
                      <option key={lv.id} value={lv.id}>
                        {lv.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    3. Work Setup
                  </label>
                  <select
                    value={workMode}
                    onChange={(e) => setWorkMode(e.target.value)}
                    className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white outline-none"
                  >
                    {WORK_MODES.map((wm) => (
                      <option key={wm.id} value={wm.id}>
                        {wm.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    4. Target Market
                  </label>
                  <select
                    value={country}
                    onChange={(e) => setCountry(e.target.value)}
                    className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white outline-none"
                  >
                    {GCC_MARKETS.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                  Top 2-3 Key Skills (optional)
                </label>
                <input
                  type="text"
                  value={skillsInput}
                  onChange={(e) => setSkillsInput(e.target.value)}
                  placeholder="e.g. Python, FastAPI, Guest Relations, Specialty Coffee"
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white outline-none focus:border-blue-500"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-3 rounded-xl bg-gradient-to-r from-emerald-500 to-blue-600 hover:from-emerald-400 hover:to-blue-500 text-white text-xs font-black shadow-lg disabled:opacity-60 cursor-pointer"
              >
                {loading ? "Generating Matches..." : "Show Hiring Teams & Decision Makers"}
              </button>
            </form>
          )}

          {loading && (
            <div className="flex items-center justify-center gap-2.5 py-2 text-xs text-emerald-400 font-semibold">
              <span className="w-4 h-4 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin" />
              <span>{loadingLabel}</span>
            </div>
          )}
        </section>

        {/* Live Zero-Signup Results */}
        {results && (
          <section className="space-y-5 animate-in fade-in duration-300">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-900 border border-emerald-800/60 rounded-2xl p-5">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-black uppercase tracking-wider bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 px-2.5 py-0.5 rounded-full">
                    {results.total_matches} Instant Matches Ready
                  </span>
                  <span className="text-xs text-slate-400">
                    Role: <strong className="text-white">{results.inferred_role}</strong>
                  </span>
                </div>
                {results.inferred_skills.length > 0 && (
                  <p className="text-[11px] text-slate-400 mt-1">
                    Detected skills: {results.inferred_skills.slice(0, 5).join(", ")}
                    {results.enrichment_sources && results.enrichment_sources.length > 0 && (
                      <span className="ml-2 text-emerald-400">
                        • Source: {results.enrichment_sources.join(", ")}
                      </span>
                    )}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={() => handleUnlockHandoff()}
                className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-black shadow-md cursor-pointer shrink-0"
              >
                Unlock Full CVs & Direct Contacts Free
              </button>
            </div>

            <div className="grid grid-cols-1 gap-4">
              {results.matches.map((m, i) => (
                <div
                  key={`${m.company_name}-${i}`}
                  className="bg-slate-900/90 border border-slate-800 hover:border-slate-700 rounded-2xl p-5 space-y-3"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <h3 className="text-base font-extrabold text-white">{m.job_title}</h3>
                        <span className="text-[11px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800 px-2 py-0.5 rounded-full">
                          {m.ats_fit_estimate}% Fit
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">
                        {m.company_name} • {m.location} • Target DM: <strong className="text-slate-200">{m.decision_maker_preview} ({m.decision_maker_title})</strong>
                      </p>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleUnlockHandoff(m)}
                      className="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold cursor-pointer shrink-0"
                    >
                      Generate White-Label CV & Email
                    </button>
                  </div>

                  <div className="bg-slate-950 border border-slate-800 rounded-xl p-3.5 space-y-1.5">
                    <div className="text-[11px] font-semibold text-blue-400">
                      Humanized Direct Note Preview — Subject: {m.outreach_subject}
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed">{m.outreach_preview}</p>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Anti-AI-Slop Comparison Section */}
        <section className="max-w-3xl mx-auto space-y-5 pt-4">
          <div className="text-center space-y-2">
            <h2 className="text-2xl sm:text-3xl font-black text-white tracking-tight">
              Humanized emails. Not AI slop.
            </h2>
            <p className="text-xs sm:text-sm text-slate-400">
              Sent directly from your Gmail. Nothing goes out until you approve it, with Day-3 follow-ups built in.
            </p>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4">
            <div className="flex gap-2 bg-slate-950 p-1 rounded-xl border border-slate-800 w-fit mx-auto">
              <button
                type="button"
                onClick={() => setComparisonTab("flexir")}
                className={`px-4 py-1.5 rounded-lg text-xs font-bold cursor-pointer transition-all ${
                  comparisonTab === "flexir"
                    ? "bg-emerald-600 text-white"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                FLEXIR.AI Note
              </button>
              <button
                type="button"
                onClick={() => setComparisonTab("ai_slop")}
                className={`px-4 py-1.5 rounded-lg text-xs font-bold cursor-pointer transition-all ${
                  comparisonTab === "ai_slop"
                    ? "bg-rose-900/80 text-rose-100"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Generic ChatGPT / Auto-Apply
              </button>
            </div>

            {comparisonTab === "flexir" ? (
              <div className="bg-slate-950 border border-emerald-900/60 rounded-2xl p-5 space-y-3 text-xs sm:text-sm text-slate-200 leading-relaxed">
                <div className="text-[11px] font-mono text-emerald-400">
                  Subject: quick note re: backend engineer on payments
                </div>
                <p>Hey Maya,</p>
                <p>
                  Saw your launch last week. At my current team I rebuilt email delivery and cut bounce rates by 40% while
                  keeping throughput predictable under peak load.
                </p>
                <p>
                  Would love to bring that same reliability work to your payments infrastructure. Open to a quick 15-minute chat next week?
                </p>
                <div className="pt-2 flex flex-wrap gap-2 text-[11px] text-emerald-300">
                  <span className="bg-emerald-950/70 border border-emerald-800 px-2.5 py-0.5 rounded-full">Opens directly in your Gmail</span>
                  <span className="bg-emerald-950/70 border border-emerald-800 px-2.5 py-0.5 rounded-full">100% white-label CV attached by you</span>
                  <span className="bg-emerald-950/70 border border-emerald-800 px-2.5 py-0.5 rounded-full">Day-3 follow-up ready</span>
                </div>
              </div>
            ) : (
              <div className="bg-slate-950 border border-rose-900/50 rounded-2xl p-5 space-y-3 text-xs sm:text-sm text-slate-400 leading-relaxed">
                <div className="text-[11px] font-mono text-rose-400">
                  Subject: Application for Software Engineer - Expressing Strong Interest
                </div>
                <p>Dear Hiring Manager,</p>
                <p>
                  I hope this email finds you well! I am writing to express my enthusiastic interest in the Software Engineer
                  position at your esteemed organization. Having followed your rapid growth, I believe my specialized expertise
                  closely aligns with your dynamic synergy and operational requirements...
                </p>
                <div className="text-[11px] text-rose-400 font-semibold">
                  Flagged as generic AI outreach — ignored in crowded inboxes.
                </div>
              </div>
            )}
          </div>
        </section>

        {/* Verified UAE & GCC Candidate Reviews */}
        <section className="space-y-5 pt-4">
          <div className="bg-slate-900/75 border border-slate-800 rounded-3xl p-6 sm:p-8 backdrop-blur-xl shadow-2xl space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800/80 pb-5">
              <div className="space-y-1.5">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wider bg-amber-500/15 text-amber-300 border border-amber-500/30">
                  Verified UAE &amp; GCC Candidate Reviews
                </span>
                <h2 className="text-xl sm:text-2xl font-black text-white tracking-tight">
                  Real Interview &amp; Career-Pivot Outcomes Across the Gulf
                </h2>
                <p className="text-xs text-slate-400">
                  Moderated candidate feedback from professionals applying across Dubai, Abu Dhabi, Riyadh, and Doha.
                </p>
              </div>

              <div className="flex items-center gap-4 shrink-0">
                {publicReviews && publicReviews.total_reviews > 0 ? (
                  <div className="px-4 py-2.5 rounded-2xl bg-slate-950/90 border border-slate-800 flex items-center gap-3">
                    <div>
                      <div className="text-2xl font-black text-white leading-none">
                        {publicReviews.average_rating.toFixed(1)}
                      </div>
                      <div className="text-[11px] text-slate-400 font-semibold mt-0.5">
                        {publicReviews.total_reviews} {publicReviews.total_reviews === 1 ? "review" : "reviews"}
                      </div>
                    </div>
                    <div className="flex items-center gap-0.5 text-amber-400" aria-label={`Rated ${publicReviews.average_rating.toFixed(1)} out of 5`}>
                      {[1, 2, 3, 4, 5].map((star) => (
                        <svg
                          key={star}
                          className={`w-4 h-4 ${
                            star <= Math.round(publicReviews.average_rating)
                              ? "fill-amber-400 text-amber-400"
                              : "fill-slate-800 text-slate-700"
                          }`}
                          viewBox="0 0 20 20"
                          fill="currentColor"
                        >
                          <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                        </svg>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="px-4 py-2 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-semibold text-slate-300">
                    Open for Verified Candidates
                  </div>
                )}
              </div>
            </div>

            {publicReviews && publicReviews.reviews.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {publicReviews.reviews.map((rev) => (
                  <article
                    key={rev.id}
                    className="p-5 rounded-2xl bg-slate-950/75 border border-slate-800 hover:border-blue-500/40 transition-all flex flex-col justify-between gap-4"
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-sm font-bold text-white truncate">
                            {rev.display_name}
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5 mt-1">
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-500/15 text-blue-300 border border-blue-500/30">
                              {rev.target_role}
                            </span>
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-800 text-slate-300">
                              {rev.city}
                            </span>
                          </div>
                        </div>
                        {rev.is_featured && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 shrink-0">
                            Featured
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-0.5" aria-label={`${rev.rating} out of 5 stars`}>
                        {[1, 2, 3, 4, 5].map((star) => (
                          <svg
                            key={star}
                            className={`w-3.5 h-3.5 ${
                              star <= rev.rating
                                ? "fill-amber-400 text-amber-400"
                                : "fill-slate-800 text-slate-700"
                            }`}
                            viewBox="0 0 20 20"
                            fill="currentColor"
                          >
                            <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                          </svg>
                        ))}
                      </div>

                      <p className="text-xs text-slate-300 leading-relaxed">
                        &ldquo;{rev.comment_text}&rdquo;
                      </p>
                    </div>

                    <div className="pt-2 border-t border-slate-800/70 flex items-center justify-between text-[11px] text-slate-500">
                      <span>{new Date(rev.created_at).toLocaleDateString()}</span>
                      <span>
                        {rev.comments.length} {rev.comments.length === 1 ? "reply" : "replies"}
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="p-6 rounded-2xl bg-slate-950/60 border border-dashed border-slate-800 text-center space-y-2">
                <p className="text-sm font-bold text-slate-200">
                  No verified candidate reviews published yet.
                </p>
                <p className="text-xs text-slate-400 max-w-lg mx-auto">
                  Sign in and open your Dashboard Community Board to share your GCC application experience and interview insights.
                </p>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <p className="text-[11px] text-slate-400">
                Note: Community guidelines require constructive role and interview feedback without defaming specific employers.
              </p>
              <Link
                href="/login"
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-bold text-white transition-all"
              >
                Share Your Review in Dashboard
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-6 mt-12 text-xs text-slate-500">
        <div className="max-w-5xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <span>FLEXIR.AI • UAE &amp; GCC AI Career Co-Pilot</span>
          <div className="flex items-center gap-4">
            <Link href="/tools" className="hover:text-slate-300 transition-colors">
              UAE Gratuity &amp; Salary Tools
            </Link>
            <Link href="/login" className="hover:text-slate-300 transition-colors">
              Sign In
            </Link>
            <Link href="/privacy" className="hover:text-slate-300 transition-colors">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-slate-300 transition-colors">
              Terms of Service
            </Link>
            <Link href="/refund" className="hover:text-slate-300 transition-colors">
              Refund Policy
            </Link>
          </div>
        </div>
      </footer>

      <SamplePackModal
        isOpen={showSamplePack}
        onClose={() => setShowSamplePack(false)}
        ctaHref={referralCode ? `/login?ref=${encodeURIComponent(referralCode)}` : "/login"}
        ctaLabel="Start Free & Claim 1st Pack"
      />
    </div>
  );
}
