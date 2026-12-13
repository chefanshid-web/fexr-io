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

const SIGNAL_TICKER = [
  "Dubai · Senior Backend Engineer hiring now",
  "Abu Dhabi · Finance Manager · AED 28k",
  "Riyadh · Product Lead · Hybrid",
  "Doha · Supply Chain Analyst · Urgent",
  "Sharjah · MEP Engineer · Immediate",
  "Dubai · Guest Relations Supervisor · 5★",
  "Riyadh · Data Analyst · Visa sponsored",
  "Abu Dhabi · Registered Nurse · DHA ready",
];

const TRUST_STATS = [
  { value: "60s", label: "Match scan" },
  { value: "0", label: "Signup needed" },
  { value: "10 AED", label: "Per application" },
  { value: "Free", label: "Lifelong profile" },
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
    <div className="aurora-shell font-tech min-h-screen selection:bg-cyan-400/30 selection:text-white pb-24 sm:pb-12 overflow-x-hidden max-w-full">
      {/* ---------------------------------------------------------------- nav */}
      <header className="sticky top-0 z-40 border-b hairline bg-[#05070d]/75 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-3 py-3 sm:px-5">
          <Link href="/match" className="inline-flex shrink-0 items-center gap-2.5">
            <Logo size="md" variant="light" />
          </Link>

          <div className="flex flex-wrap items-center gap-2 sm:gap-2.5">
            {referralCode && (
              <span className="hidden items-center gap-1.5 rounded-full border border-indigo-400/30 bg-indigo-500/10 px-2.5 py-1 text-[11px] font-semibold text-indigo-200 sm:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-indigo-300" />
                Referral {referralCode}
              </span>
            )}
            <span className="hidden items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold text-emerald-300 sm:inline-flex">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
              1st application FREE
            </span>
            <Link href="/tools" className="aurora-ghost hidden !px-3.5 !py-2 text-xs sm:inline-flex">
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
              className="aurora-cta !px-4 !py-2 text-xs"
            >
              {api.isAuthenticated() ? "Open Workspace" : "Sign In"}
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-10 px-3 py-8 sm:px-5 sm:py-14 min-w-0">
        <div className="mx-auto max-w-3xl">
          <JourneyStepper currentStep={1} variant="dark" />
        </div>

        {/* ------------------------------------------------------------- hero */}
        <section className="relative mx-auto max-w-3xl text-center">
          <div className="rise inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3.5 py-1.5 text-[11px] font-bold tracking-wide text-mist-300 backdrop-blur-md">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan-400/70" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-cyan-400" />
            </span>
            No signup required to preview matches
            <span className="text-mist-600">•</span>
            <span className="text-emerald-300">60-second scan</span>
          </div>

          <h1
            className="rise mt-6 text-4xl font-black leading-[1.05] tracking-tight text-white sm:text-6xl"
            style={{ animationDelay: "60ms" }}
          >
            See who&apos;s hiring for your role{" "}
            <span className="aurora-text">and who to email directly.</span>
          </h1>

          <p
            className="rise mx-auto mt-5 max-w-2xl text-sm leading-relaxed text-mist-300 sm:text-base"
            style={{ animationDelay: "120ms" }}
          >
            A job post gets 1,000+ applicants. Decision makers still read concise direct notes. Check your
            CV match score, verified HR email guidance, and a watermark-free tailored pack in 60 seconds.
          </p>

          <div
            className="rise mt-7 flex flex-wrap items-center justify-center gap-3"
            style={{ animationDelay: "180ms" }}
          >
            <button type="button" onClick={() => setShowSamplePack(true)} className="aurora-ghost text-xs shine">
              See a Real Sample Pack
            </button>
            <a href="#scan" className="aurora-cta text-xs shine">
              Run my free scan
              <ArrowIcon />
            </a>
          </div>

          <dl
            className="rise mx-auto mt-9 grid max-w-2xl grid-cols-2 gap-3 sm:grid-cols-4"
            style={{ animationDelay: "240ms" }}
          >
            {TRUST_STATS.map((stat) => (
              <div key={stat.label} className="glass-soft rounded-2xl px-3 py-3.5">
                <dt className="text-lg font-black text-white sm:text-xl">{stat.value}</dt>
                <dd className="mt-0.5 text-[11px] font-semibold uppercase tracking-wide text-mist-500">
                  {stat.label}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        {/* ----------------------------------------------------- live ticker */}
        <div className="relative overflow-hidden rounded-2xl border hairline bg-white/[0.03] py-2.5">
          <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-16 bg-gradient-to-r from-[#05070d] to-transparent" />
          <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-16 bg-gradient-to-l from-[#05070d] to-transparent" />
          <div className="flex w-max animate-aurora-marquee items-center gap-3">
            {[...SIGNAL_TICKER, ...SIGNAL_TICKER].map((signal, index) => (
              <span
                key={`${signal}-${index}`}
                className="inline-flex shrink-0 items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3.5 py-1 text-[11px] font-semibold text-mist-300"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                {signal}
              </span>
            ))}
          </div>
        </div>

        {/* ------------------------------------------------------ input card */}
        <section id="scan" className="glass mx-auto max-w-2xl rounded-3xl p-6 sm:p-8">
          {/* animated segmented switch */}
          <div className="relative flex rounded-2xl border hairline bg-black/30 p-1">
            <span
              aria-hidden="true"
              className={`absolute bottom-1 left-1 top-1 w-[calc(50%-0.25rem)] rounded-xl bg-gradient-to-r from-emerald-500 via-cyan-500 to-indigo-500 shadow-glow transition-transform duration-300 ease-room ${
                mode === "linkedin" ? "translate-x-0" : "translate-x-[calc(100%+0.5rem)]"
              }`}
            />
            <button
              type="button"
              onClick={() => {
                setMode("linkedin");
                setError("");
              }}
              className={`relative z-10 flex-1 rounded-xl px-3 py-2 text-xs font-bold transition-colors ${
                mode === "linkedin" ? "text-ink-950" : "text-mist-400 hover:text-white"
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
              className={`relative z-10 flex-1 rounded-xl px-3 py-2 text-xs font-bold transition-colors ${
                mode === "quiz" ? "text-ink-950" : "text-mist-400 hover:text-white"
              }`}
            >
              60-Second Quick Quiz
            </button>
          </div>

          {error && (
            <div className="mt-5 flex items-center justify-between rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
              <span>{error}</span>
              <button type="button" onClick={() => setError("")} className="ml-3 font-bold text-rose-100">
                Close
              </button>
            </div>
          )}

          {mode === "linkedin" ? (
            <form onSubmit={runLinkedInMatch} className="mt-6 space-y-5">
              <div className="space-y-1.5">
                <label className="block text-[11px] font-bold uppercase tracking-wide text-mist-400">
                  Your LinkedIn profile link
                </label>
                <div className="flex flex-col gap-2.5 sm:flex-row">
                  <div className="relative flex-1">
                    <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-mist-600">
                      <LinkIcon />
                    </span>
                    <input
                      type="text"
                      value={linkedinInput}
                      onChange={(e) => setLinkedinInput(e.target.value)}
                      placeholder="linkedin.com/in/yourname"
                      className="w-full rounded-xl border border-white/10 bg-black/30 py-3 pl-10 pr-4 text-xs text-white placeholder-mist-600 outline-none transition-colors focus:border-cyan-400/60 focus:ring-2 focus:ring-cyan-400/20"
                    />
                  </div>
                  <button type="submit" disabled={loading} className="aurora-cta whitespace-nowrap text-xs shine">
                    {loading ? "Matching..." : "Find My Matches"}
                  </button>
                </div>
                <p className="text-[11px] text-mist-500">
                  Open your LinkedIn profile and copy its public address (not /in/me).
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-mist-400">
                    Target Role (optional — auto-detected)
                  </label>
                  <input
                    type="text"
                    value={linkedInRoleOverride}
                    onChange={(e) => setLinkedInRoleOverride(e.target.value)}
                    placeholder="Leave blank to auto-detect"
                    className="w-full rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-xs text-white placeholder-mist-600 outline-none focus:border-cyan-400/60"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-mist-400">Market</label>
                  <select
                    value={country}
                    onChange={(e) => setCountry(e.target.value)}
                    className="w-full rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-xs text-white outline-none focus:border-cyan-400/60"
                  >
                    {GCC_MARKETS.map((m) => (
                      <option key={m.id} value={m.id} className="bg-ink-900">
                        {m.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t hairline pt-4">
                <div className="flex items-center gap-2 text-xs text-mist-400">
                  <span>No LinkedIn handy?</span>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => fileInputRef.current?.click()}
                    className="rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-bold text-cyan-300 transition-colors hover:bg-white/10"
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

                <div className="flex items-center gap-3 text-[11px] text-mist-500">
                  <span>100% free preview</span>
                  <span>•</span>
                  <span>No signup</span>
                </div>
              </div>
            </form>
          ) : (
            <form onSubmit={runQuizMatch} className="mt-6 space-y-5">
              <div>
                <label className="mb-2 block text-xs font-bold text-mist-300">
                  1. What role are you targeting?
                </label>
                <div className="mb-3 flex flex-wrap gap-2">
                  {ROLE_PRESETS.map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => setTargetRole(preset)}
                      className={`rounded-full border px-3 py-1.5 text-[11px] font-bold transition-all ${
                        targetRole === preset
                          ? "border-cyan-400/60 bg-cyan-400/15 text-cyan-200 shadow-glow"
                          : "border-white/10 bg-white/5 text-mist-400 hover:text-white"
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
                  className="w-full rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-xs text-white placeholder-mist-600 outline-none focus:border-cyan-400/60"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-mist-400">2. Experience</label>
                  <select
                    value={experienceLevel}
                    onChange={(e) => setExperienceLevel(e.target.value)}
                    className="w-full rounded-xl border border-white/10 bg-black/30 px-3 py-2.5 text-xs text-white outline-none focus:border-cyan-400/60"
                  >
                    {EXPERIENCE_LEVELS.map((lv) => (
                      <option key={lv.id} value={lv.id} className="bg-ink-900">
                        {lv.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-mist-400">3. Work Setup</label>
                  <select
                    value={workMode}
                    onChange={(e) => setWorkMode(e.target.value)}
                    className="w-full rounded-xl border border-white/10 bg-black/30 px-3 py-2.5 text-xs text-white outline-none focus:border-cyan-400/60"
                  >
                    {WORK_MODES.map((wm) => (
                      <option key={wm.id} value={wm.id} className="bg-ink-900">
                        {wm.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-mist-400">4. Target Market</label>
                  <select
                    value={country}
                    onChange={(e) => setCountry(e.target.value)}
                    className="w-full rounded-xl border border-white/10 bg-black/30 px-3 py-2.5 text-xs text-white outline-none focus:border-cyan-400/60"
                  >
                    {GCC_MARKETS.map((m) => (
                      <option key={m.id} value={m.id} className="bg-ink-900">
                        {m.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-mist-400">
                  Top 2-3 Key Skills (optional)
                </label>
                <input
                  type="text"
                  value={skillsInput}
                  onChange={(e) => setSkillsInput(e.target.value)}
                  placeholder="e.g. Python, FastAPI, Guest Relations, Specialty Coffee"
                  className="w-full rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-xs text-white placeholder-mist-600 outline-none focus:border-cyan-400/60"
                />
              </div>

              <button type="submit" disabled={loading} className="aurora-cta w-full text-xs shine">
                {loading ? "Generating Matches..." : "Show Hiring Teams & Decision Makers"}
              </button>
            </form>
          )}

          {loading && (
            <div className="mt-5 space-y-3">
              <div className="h-1 w-full overflow-hidden rounded-full bg-white/10">
                <div className="h-full w-1/3 animate-aurora-marquee rounded-full bg-gradient-to-r from-emerald-400 via-cyan-400 to-indigo-400" />
              </div>
              <div className="flex items-center justify-center gap-2.5 text-xs font-semibold text-cyan-300">
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-cyan-400 border-t-transparent" />
                <span>{loadingLabel}</span>
              </div>
            </div>
          )}
        </section>

        {/* ---------------------------------------------------------- results */}
        {results && (
          <section className="space-y-5">
            <div className="glass flex flex-col gap-3 rounded-2xl p-5 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-black uppercase tracking-wider text-emerald-300">
                    {results.total_matches} Instant Matches Ready
                  </span>
                  <span className="text-xs text-mist-400">
                    Role: <strong className="text-white">{results.inferred_role}</strong>
                  </span>
                </div>
                {results.inferred_skills.length > 0 && (
                  <p className="mt-1 text-[11px] text-mist-500">
                    Detected skills: {results.inferred_skills.slice(0, 5).join(", ")}
                    {results.enrichment_sources && results.enrichment_sources.length > 0 && (
                      <span className="ml-2 text-emerald-300">• Source: {results.enrichment_sources.join(", ")}</span>
                    )}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={() => handleUnlockHandoff()}
                className="aurora-cta shrink-0 text-xs shine"
              >
                Unlock Full CVs & Direct Contacts Free
              </button>
            </div>

            <div className="grid grid-cols-1 gap-4">
              {results.matches.map((m, i) => (
                <div
                  key={`${m.company_name}-${i}`}
                  style={{ animationDelay: `${i * 70}ms` }}
                  className="rise glass shine hover-lift group flex flex-col gap-4 rounded-2xl p-5 sm:flex-row sm:items-stretch"
                >
                  <div className="min-w-0 flex-1 space-y-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-base font-extrabold text-white">{m.job_title}</h3>
                        <span className="rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2 py-0.5 text-[11px] font-bold text-emerald-300">
                          {m.ats_fit_estimate}% Fit
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-mist-400">
                        {m.company_name} • {m.location} • Target DM:{" "}
                        <strong className="text-mist-100">
                          {m.decision_maker_preview} ({m.decision_maker_title})
                        </strong>
                      </p>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                        {m.source_board && (
                          <span className="rounded-full border border-cyan-400/25 bg-cyan-500/10 px-2 py-0.5 font-semibold text-cyan-200">
                            {m.source_board}
                          </span>
                        )}
                        {m.work_mode && (
                          <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 font-semibold capitalize text-mist-300">
                            {m.work_mode}
                          </span>
                        )}
                        {m.posted_date && (
                          <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-mist-400">
                            {m.posted_date}
                          </span>
                        )}
                        {m.salary_range && (
                          <span className="rounded-full border border-amber-400/25 bg-amber-500/10 px-2 py-0.5 font-semibold text-amber-200">
                            {m.salary_range}
                          </span>
                        )}
                      </div>
                    </div>

                    {(m.description_snippet || m.full_description) && (
                      <p className="text-xs leading-relaxed text-mist-400">
                        {(m.description_snippet || m.full_description || "").slice(0, 220)}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center gap-2 text-[11px]">
                      {m.company_careers_url && (
                        <a
                          href={m.company_careers_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-1 font-semibold text-emerald-200 transition hover:bg-emerald-500/20"
                        >
                          Company Careers Portal ↗
                        </a>
                      )}
                      <span className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-mist-400">
                        Apply link + line manager unlocked in dashboard
                      </span>
                    </div>

                    <div className="rounded-xl border border-white/10 bg-black/35 p-3.5">
                      <div className="text-[11px] font-semibold text-cyan-300">
                        Humanized Direct Note — Subject: {m.outreach_subject}
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-mist-300">{m.outreach_preview}</p>
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-row items-center justify-between gap-3 sm:w-44 sm:flex-col sm:justify-center">
                    <FitRing value={m.ats_fit_estimate} />
                    <button
                      type="button"
                      onClick={() => handleUnlockHandoff(m)}
                      className="aurora-cta !px-4 !py-2.5 text-xs sm:w-full"
                    >
                      Generate CV & Email
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* ------------------------------------------------------- comparison */}
        <section className="mx-auto max-w-3xl space-y-5 pt-4">
          <div className="space-y-2 text-center">
            <h2 className="text-2xl font-black tracking-tight text-white sm:text-3xl">
              Humanized emails. <span className="aurora-text">Not AI slop.</span>
            </h2>
            <p className="text-xs text-mist-400 sm:text-sm">
              Sent directly from your Gmail. Nothing goes out until you approve it, with Day-3 follow-ups built in.
            </p>
          </div>

          <div className="glass space-y-4 rounded-3xl p-6">
            <div className="mx-auto flex w-fit rounded-xl border hairline bg-black/30 p-1">
              <button
                type="button"
                onClick={() => setComparisonTab("flexir")}
                className={`rounded-lg px-4 py-1.5 text-xs font-bold transition-all ${
                  comparisonTab === "flexir" ? "bg-emerald-500 text-ink-950" : "text-mist-400 hover:text-white"
                }`}
              >
                FLEXIR.AI Note
              </button>
              <button
                type="button"
                onClick={() => setComparisonTab("ai_slop")}
                className={`rounded-lg px-4 py-1.5 text-xs font-bold transition-all ${
                  comparisonTab === "ai_slop" ? "bg-rose-500/80 text-white" : "text-mist-400 hover:text-white"
                }`}
              >
                Generic ChatGPT / Auto-Apply
              </button>
            </div>

            {comparisonTab === "flexir" ? (
              <div className="rise space-y-3 rounded-2xl border border-emerald-500/30 bg-emerald-500/[0.06] p-5 text-xs leading-relaxed text-mist-200 sm:text-sm">
                <div className="font-mono text-[11px] text-emerald-300">
                  Subject: quick note re: backend engineer on payments
                </div>
                <p>Hey Maya,</p>
                <p>
                  Saw your launch last week. At my current team I rebuilt email delivery and cut bounce rates by 40%
                  while keeping throughput predictable under peak load.
                </p>
                <p>
                  Would love to bring that same reliability work to your payments infrastructure. Open to a quick
                  15-minute chat next week?
                </p>
                <div className="flex flex-wrap gap-2 pt-2 text-[11px] text-emerald-200">
                  <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5">
                    Opens directly in your Gmail
                  </span>
                  <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5">
                    100% white-label CV attached by you
                  </span>
                  <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5">
                    Day-3 follow-up ready
                  </span>
                </div>
              </div>
            ) : (
              <div className="rise space-y-3 rounded-2xl border border-rose-500/30 bg-rose-500/[0.06] p-5 text-xs leading-relaxed text-mist-400 sm:text-sm">
                <div className="font-mono text-[11px] text-rose-300">
                  Subject: Application for Software Engineer - Expressing Strong Interest
                </div>
                <p>Dear Hiring Manager,</p>
                <p>
                  I hope this email finds you well! I am writing to express my enthusiastic interest in the Software
                  Engineer position at your esteemed organization. Having followed your rapid growth, I believe my
                  specialized expertise closely aligns with your dynamic synergy and operational requirements...
                </p>
                <div className="text-[11px] font-semibold text-rose-300">
                  Flagged as generic AI outreach — ignored in crowded inboxes.
                </div>
              </div>
            )}
          </div>
        </section>

        {/* --------------------------------------------------------- reviews */}
        <section className="space-y-5 pt-4">
          <div className="glass space-y-6 rounded-3xl p-6 sm:p-8">
            <div className="flex flex-col justify-between gap-4 border-b hairline pb-5 sm:flex-row sm:items-center">
              <div className="space-y-1.5">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                  Verified UAE &amp; GCC Candidate Reviews
                </span>
                <h2 className="text-xl font-black tracking-tight text-white sm:text-2xl">
                  Real Interview &amp; Career-Pivot Outcomes Across the Gulf
                </h2>
                <p className="text-xs text-mist-400">
                  Moderated candidate feedback from professionals applying across Dubai, Abu Dhabi, Riyadh, and Doha.
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-4">
                {publicReviews && publicReviews.total_reviews > 0 ? (
                  <div className="flex items-center gap-3 rounded-2xl border hairline bg-black/40 px-4 py-2.5">
                    <div>
                      <div className="text-2xl font-black leading-none text-white">
                        {publicReviews.average_rating.toFixed(1)}
                      </div>
                      <div className="mt-0.5 text-[11px] font-semibold text-mist-400">
                        {publicReviews.total_reviews} {publicReviews.total_reviews === 1 ? "review" : "reviews"}
                      </div>
                    </div>
                    <Stars value={Math.round(publicReviews.average_rating)} />
                  </div>
                ) : (
                  <div className="rounded-2xl border hairline bg-black/30 px-4 py-2 text-xs font-semibold text-mist-300">
                    Open for Verified Candidates
                  </div>
                )}
              </div>
            </div>

            {publicReviews && publicReviews.reviews.length > 0 ? (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                {publicReviews.reviews.map((rev) => (
                  <article
                    key={rev.id}
                    className="glass-soft hover-lift flex flex-col justify-between gap-4 rounded-2xl p-5"
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="truncate text-sm font-bold text-white">{rev.display_name}</div>
                          <div className="mt-1 flex flex-wrap items-center gap-1.5">
                            <span className="rounded-full border border-cyan-400/30 bg-cyan-400/10 px-2 py-0.5 text-[10px] font-bold text-cyan-200">
                              {rev.target_role}
                            </span>
                            <span className="rounded-full bg-white/5 px-2 py-0.5 text-[10px] font-semibold text-mist-300">
                              {rev.city}
                            </span>
                          </div>
                        </div>
                        {rev.is_featured && (
                          <span className="shrink-0 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                            Featured
                          </span>
                        )}
                      </div>

                      <Stars value={rev.rating} size="sm" />

                      <p className="text-xs leading-relaxed text-mist-300">&ldquo;{rev.comment_text}&rdquo;</p>
                    </div>

                    <div className="flex items-center justify-between border-t hairline pt-2 text-[11px] text-mist-500">
                      <span>{new Date(rev.created_at).toLocaleDateString()}</span>
                      <span>
                        {rev.comments.length} {rev.comments.length === 1 ? "reply" : "replies"}
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="space-y-2 rounded-2xl border border-dashed border-white/12 bg-black/20 p-6 text-center">
                <p className="text-sm font-bold text-mist-200">No verified candidate reviews published yet.</p>
                <p className="mx-auto max-w-lg text-xs text-mist-400">
                  Sign in and open your Dashboard Community Board to share your GCC application experience and
                  interview insights.
                </p>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <p className="text-[11px] text-mist-500">
                Community guidelines require constructive role and interview feedback without defaming specific
                employers.
              </p>
              <Link href="/login" className="aurora-ghost text-xs">
                Share Your Review in Dashboard
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t hairline py-6 text-xs text-mist-500">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 sm:flex-row">
          <span>FLEXIR.AI • UAE &amp; GCC AI Career Co-Pilot</span>
          <div className="flex items-center gap-4">
            <Link href="/tools" className="transition-colors hover:text-mist-200">
              UAE Gratuity &amp; Salary Tools
            </Link>
            <Link href="/login" className="transition-colors hover:text-mist-200">
              Sign In
            </Link>
            <Link href="/privacy" className="transition-colors hover:text-mist-200">
              Privacy Policy
            </Link>
            <Link href="/terms" className="transition-colors hover:text-mist-200">
              Terms of Service
            </Link>
            <Link href="/refund" className="transition-colors hover:text-mist-200">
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

// ---------------------------------------------------------------- helpers

function FitRing({ value }: { value: number }) {
  const clamped = Math.max(0, Math.min(100, Math.round(value)));
  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  return (
    <div className="relative h-[68px] w-[68px] shrink-0" aria-label={`${clamped}% match`}>
      <svg viewBox="0 0 68 68" className="h-full w-full -rotate-90">
        <defs>
          <linearGradient id="fit-ring-grad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#34d399" />
            <stop offset="55%" stopColor="#22d3ee" />
            <stop offset="100%" stopColor="#818cf8" />
          </linearGradient>
        </defs>
        <circle cx="34" cy="34" r={radius} fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth="5" />
        <circle
          cx="34"
          cy="34"
          r={radius}
          fill="none"
          stroke="url(#fit-ring-grad)"
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
        />
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-sm font-black text-white">{clamped}%</span>
        <span className="text-[9px] font-semibold uppercase tracking-wide text-mist-500">fit</span>
      </span>
    </div>
  );
}

function Stars({ value, size = "md" }: { value: number; size?: "sm" | "md" }) {
  const dim = size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4";
  return (
    <div className="flex items-center gap-0.5 text-amber-400" aria-label={`${value} out of 5 stars`}>
      {[1, 2, 3, 4, 5].map((star) => (
        <svg
          key={star}
          className={`${dim} ${star <= value ? "fill-amber-400 text-amber-400" : "fill-white/10 text-white/10"}`}
          viewBox="0 0 20 20"
          fill="currentColor"
        >
          <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
        </svg>
      ))}
    </div>
  );
}

function ArrowIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M5 12h13M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function LinkIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M10 13a5 5 0 007.07 0l1.41-1.41a5 5 0 00-7.07-7.07L10 5.93M14 11a5 5 0 00-7.07 0L5.52 12.4a5 5 0 007.07 7.07L14 18.07"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
