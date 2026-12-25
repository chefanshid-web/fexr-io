"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { useGSAP } from "@gsap/react";
import Logo from "@/components/Logo";
import { LanguageSwitch, usePublicLanguage } from "@/components/usePublicLanguage";
import SamplePackModal from "@/components/SamplePackModal";
import PublicFooter from "@/components/PublicFooter";
import {
  EDITORIAL_EASE,
  STAGGER_CONTAINER,
  STAGGER_ITEM,
  TACTILE_SPRING,
} from "@/components/motion/MotionSystem";
import {
  SmoothScrollController,
  ScrollTrigger,
  gsap,
} from "@/components/motion/SmoothScroll";
import { api, InstantMatchItem, InstantMatchResponse, PublicReviewsResponse, ScoreStatus } from "@/lib/api";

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
  const { t } = usePublicLanguage();
  const faq = [
    [t("What does it cost?", "ما التكلفة؟"), t("Your first full pack is free. Each additional pack costs 10 AED. Optional Line Manager outreach costs 10 AED when available. No subscription required. Paid AED checkouts add a 1.50 AED fee.", "أول حزمة مجانية ثم ١٠ دراهم لكل حزمة. التواصل الاختياري مع المدير المباشر يكلف ١٠ دراهم عند توفره. لا يلزم اشتراك. تضاف رسوم ١٫٥٠ درهم لكل عملية دفع بالدرهم.")],
    [t("Who sends my application?", "من يرسل طلبي؟"), t("You review and send your own application. We never sell your CV.", "أنت تراجع الطلب وترسله بنفسك. لا نبيع سيرتك الذاتية.")],
    [t("Can I include a photo?", "هل يمكنني إضافة صورة؟"), t("Only on the cover letter. Your ATS CV stays text-only and single-column.", "في خطاب التقديم فقط. تظل سيرتك نصية بعمود واحد.")],
    [t("Which languages can I use?", "ما اللغات المتاحة؟"), t("Choose English, Arabic or bilingual documents.", "اختر الإنجليزية أو العربية أو كلتيهما.")],
  ];
  const router = useRouter();
  const rootRef = useRef<HTMLDivElement>(null);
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
  const [comparisonTab, setComparisonTab] = useState<"flexir" | "generic">("flexir");
  const [referralCode, setReferralCode] = useState<string | null>(null);
  const [isAuthed, setIsAuthed] = useState(false);
  const [showSamplePack, setShowSamplePack] = useState(false);
  const [publicReviews, setPublicReviews] = useState<PublicReviewsResponse | null>(null);

  useEffect(() => {
    setIsAuthed(api.isAuthenticated());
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

  useEffect(() => {
    const id = requestAnimationFrame(() => ScrollTrigger.refresh());
    return () => cancelAnimationFrame(id);
  }, [results, publicReviews]);

  useGSAP(
    () => {
      if (typeof window === "undefined") return;
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (reduced) return;

      const sections = gsap.utils.toArray<HTMLElement>("[data-editorial-reveal]");
      sections.forEach((el) => {
        gsap.from(el, {
          y: 14,
          duration: 0.4,
          ease: "power3.out",
          clearProps: "transform",
          scrollTrigger: {
            trigger: el,
            start: "top 88%",
            once: true,
          },
        });
      });
    },
    { scope: rootRef }
  );

  const runLinkedInMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const parsed = parseLinkedInSlug(linkedinInput);
    if (!parsed.valid || !parsed.normalized) {
      setError(parsed.error || "Invalid LinkedIn URL.");
      return;
    }

    setLoading(true);
    setLoadingLabel(t("Looking for matching roles…", "جارٍ البحث عن وظائف مناسبة…"));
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
    setLoadingLabel(t("Matching your answers…", "جارٍ مطابقة إجاباتك…"));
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
    setLoadingLabel(t("Reading your CV…", "جارٍ قراءة سيرتك…"));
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
      router.push("/");
    } else {
      router.push(referralCode ? `/login?ref=${encodeURIComponent(referralCode)}` : "/login");
    }
  };

  return (
    <div
      ref={rootRef}
      className="public-entry ledger-shell min-h-screen pb-24 sm:pb-16 overflow-x-clip max-w-full"
    >
      <SmoothScrollController />

      {/* ------------------------------------------------------- Top Masthead */}
      <header className="sticky top-0 z-40 border-b hairline bg-[var(--surface-base)]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-4">
            <Link href="/match" className="inline-flex shrink-0 items-center">
              <Logo size="md" variant="light" />
            </Link>
            <span className="hidden border-l hairline pl-4 font-mono text-xs text-[var(--ink-muted)] md:inline-block">
              UAE · KSA · Qatar
            </span>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            {referralCode && (
              <span className="hidden rounded-control border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 px-2.5 py-1 font-mono text-xs text-[var(--accent-brass)] sm:inline-flex">
                REF {referralCode}
              </span>
            )}
            <LanguageSwitch />
            <Link href="/ats-check" className="slate-ghost hidden sm:inline-flex">
              {t("ATS Check", "فحص السيرة")}
            </Link>
            <Link href="/how-it-works" className="slate-ghost hidden md:inline-flex">
              {t("How It Works", "كيف يعمل")}
            </Link>
            <Link href="/tools" className="slate-ghost hidden sm:inline-flex">
              {t("UAE Tools", "أدوات الإمارات")}
            </Link>
            <Link
              href={
                isAuthed
                  ? "/"
                  : referralCode
                    ? `/login?ref=${encodeURIComponent(referralCode)}`
                    : "/login"
              }
              className="brass-cta"
            >
              {isAuthed ? t("Profile", "ملفي") : t("Sign In", "دخول")}
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 pt-6 sm:px-6 sm:pt-10 space-y-8 min-w-0">

        <section className="max-w-4xl space-y-5">
          <h1 className="font-display text-[2.5rem] leading-[1.08] tracking-tight sm:text-6xl">
            {t("Find Gulf jobs that match your CV.", "اعثر على وظائف في الخليج تناسب سيرتك الذاتية.")}
            <span className="block text-[var(--accent-brass)]">{t("Get your first application pack free.", "احصل على أول حزمة تقديم مجانًا.")}</span>
          </h1>
          <p className="max-w-2xl text-base leading-relaxed text-[var(--ink-muted)]">
            {t("Upload your CV to find matching roles across the UAE, Saudi Arabia, Qatar and the GCC. Get a tailored ATS-friendly CV, cover letter and interview preparation for your chosen job.", "ارفع سيرتك للعثور على وظائف في الإمارات والسعودية وقطر ودول الخليج. احصل على سيرة مناسبة لأنظمة التوظيف وخطاب تقديم وتحضير للمقابلة حسب الوظيفة.")}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <a href="#scan" className="brass-cta w-full sm:w-auto">{t("Match My CV Free", "طابق سيرتي مجانًا")}</a>
            <button type="button" onClick={() => setShowSamplePack(true)} className="slate-ghost w-full sm:w-auto">{t("See a Real Sample Pack", "شاهد نموذج حزمة التقديم")}</button>
            <Link className="text-sm underline underline-offset-4" href="/ats-check">{t("Check My CV for ATS", "افحص توافق سيرتي مع أنظمة التوظيف")}</Link>
          </div>
          <p className="text-sm">{t("Takes about 60 seconds · No signup required", "حوالي ٦٠ ثانية · بدون تسجيل")}</p>
          <div className="border-t hairline pt-4 text-sm leading-6">
            <strong className="text-[var(--accent-brass)]">{t("First full application pack — 0 AED", "أول حزمة تقديم كاملة — ٠ درهم")}</strong>
            <p>{t("Additional packs — 10 AED each · No subscription required", "كل حزمة إضافية — ١٠ دراهم · لا يلزم اشتراك")}</p>
            <p>{t("Paid AED checkouts add a 1.50 AED fee (11.50 AED for one pack).", "تضاف رسوم ١٫٥٠ درهم لكل عملية دفع بالدرهم (١١٫٥٠ درهم للحزمة الواحدة).")}</p>
            <p>{t("Optional Line Manager outreach — 10 AED when available", "التواصل الاختياري مع المدير المباشر — ١٠ دراهم عند توفره")}</p>
          </div>
        </section>

        {/* --------------------------------------- Asymmetric Scanner Workbench */}
        <section
          id="scan" style={{ scrollMarginTop: "6rem" }}
          data-editorial-reveal
          className="grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start"
        >
          <div className="lg:col-span-4 space-y-5">
            <h2 className="font-display text-3xl">{t("Find your matches", "ابحث عن وظائف مناسبة")}</h2>
            <p className="text-sm leading-relaxed">{t("Use your public LinkedIn link, upload a PDF or DOCX, or take the short quiz.", "استخدم رابط لينكدإن العام أو ارفع ملف PDF أو DOCX أو أجب عن أسئلة قصيرة.")}</p>
          </div>

          <div className="ledger-panel rounded-panel p-5 sm:p-7 lg:col-span-8">
            {/* Tactile Segmented Switch */}
            <div
              role="tablist"
              aria-label="Match scan mode"
              className="relative grid grid-cols-2 rounded-control border hairline bg-[var(--surface-recessed)] p-1"
            >
              {(
                [
                  { id: "linkedin", label: t("LinkedIn / Upload CV", "لينكدإن / رفع السيرة") },
                  { id: "quiz", label: t("Quick Quiz", "أسئلة قصيرة") },
                ] as const
              ).map((tab) => {
                const active = mode === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => {
                      setMode(tab.id);
                      setError("");
                    }}
                    className={`relative z-10 rounded-[7px] px-3 py-2 text-xs font-bold transition-colors duration-150 ${
                      active
                        ? "text-ink-950"
                        : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="match-mode-pill"
                        transition={TACTILE_SPRING}
                        className="absolute inset-0 -z-10 rounded-[7px] bg-[var(--accent-brass)]"
                      />
                    )}
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {error && (
              <div
                role="alert"
                className="mt-4 flex items-center justify-between rounded-control border border-[var(--status-critical)]/45 bg-[var(--status-critical)]/10 px-4 py-3 text-xs text-[var(--ink-primary)]"
              >
                <span>{error}</span>
                <button
                  type="button"
                  onClick={() => setError("")}
                  className="ml-3 font-mono text-xs font-semibold text-[var(--status-critical)]"
                >
                  {t("Dismiss", "إغلاق")}
                </button>
              </div>
            )}

            {mode === "linkedin" ? (
              <form onSubmit={runLinkedInMatch} className="mt-6 space-y-5">
                <div className="space-y-1.5">
                  <label htmlFor="match-linkedin-url" className="block text-xs font-semibold text-[var(--ink-primary)]">
                    {t("Public LinkedIn profile link", "رابط ملف لينكدإن العام")}
                  </label>
                  <div className="flex flex-col gap-2.5 sm:flex-row">
                    <div className="relative flex-1">
                      <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--ink-muted)]">
                        <LinkIcon />
                      </span>
                      <input
                        id="match-linkedin-url"
                        name="linkedin_url"
                        type="text"
                        value={linkedinInput}
                        onChange={(e) => setLinkedinInput(e.target.value)}
                        placeholder="linkedin.com/in/yourname"
                        className="ledger-input py-3 pl-10 pr-4"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={loading}
                      className="brass-cta whitespace-nowrap px-5 py-3"
                    >
                      {loading ? t("Matching...", "جارٍ البحث...") : t("Find My Matches", "ابحث عن وظائف مناسبة")}
                    </button>
                  </div>
                  <p className="text-xs text-[var(--ink-muted)]">
                    {t("Use your public linkedin.com/in/yourname link rather than /in/me.", "استخدم رابطك العام مثل linkedin.com/in/yourname")}
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor="match-linkedin-role" className="mb-1 block text-xs font-medium text-[var(--ink-muted)]">
                      {t("Target Role (optional — auto-detected)", "الوظيفة المطلوبة (اختياري)")}
                    </label>
                    <input
                      id="match-linkedin-role"
                      name="target_role"
                      type="text"
                      value={linkedInRoleOverride}
                      onChange={(e) => setLinkedInRoleOverride(e.target.value)}
                      placeholder="Leave blank to auto-detect"
                      className="ledger-input"
                    />
                  </div>
                  <div>
                    <label htmlFor="match-linkedin-country" className="mb-1 block text-xs font-medium text-[var(--ink-muted)]">
                      {t("Target Market", "السوق المستهدف")}
                    </label>
                    <select
                      id="match-linkedin-country"
                      name="country"
                      value={country}
                      onChange={(e) => setCountry(e.target.value)}
                      className="ledger-input"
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
                  <div className="flex flex-wrap items-center gap-2.5 text-xs text-[var(--ink-muted)]">
                    <span>{t("Prefer uploading a CV?", "تفضل رفع السيرة؟")}</span>
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => fileInputRef.current?.click()}
                      className="slate-ghost"
                    >
                      {t("Upload PDF / DOCX", "ارفع PDF أو DOCX")}
                    </button>
                    <input
                      id="match-resume-upload"
                      name="resume_file"
                      aria-label="Upload PDF or DOCX resume"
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

                  <span className="font-mono text-xs text-[var(--ink-muted)]">
                    {t("Free preview · No signup", "معاينة مجانية بدون تسجيل")}
                  </span>
                </div>
              </form>
            ) : (
              <form onSubmit={runQuizMatch} className="mt-6 space-y-5">
                <div>
                  <label htmlFor="match-quiz-role" className="mb-2 block text-xs font-semibold text-[var(--ink-primary)]">
                    {t("1. Target role", "١. الوظيفة المطلوبة")}
                  </label>
                  <div className="mb-3 flex flex-wrap gap-1.5">
                    {ROLE_PRESETS.map((preset) => {
                      const selected = targetRole === preset;
                      return (
                        <button
                          key={preset}
                          type="button"
                          onClick={() => setTargetRole(preset)}
                          className={`rounded-control border px-3 py-1.5 text-xs font-semibold transition-colors duration-150 ${
                            selected
                              ? "border-[var(--accent-brass)] bg-[var(--accent-brass)]/15 text-[var(--accent-brass)]"
                              : "hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                          }`}
                        >
                          {preset}
                        </button>
                      );
                    })}
                  </div>
                  <input
                    id="match-quiz-role"
                    name="quiz_target_role"
                    type="text"
                    value={targetRole}
                    onChange={(e) => setTargetRole(e.target.value)}
                    placeholder="Or type exact job title..."
                    className="ledger-input"
                  />
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <label htmlFor="match-quiz-exp" className="mb-1 block text-xs font-medium text-[var(--ink-muted)]">
                      {t("2. Experience", "٢. الخبرة")}
                    </label>
                    <select
                      id="match-quiz-exp"
                      name="experience_level"
                      value={experienceLevel}
                      onChange={(e) => setExperienceLevel(e.target.value)}
                      className="ledger-input"
                    >
                      {EXPERIENCE_LEVELS.map((lv) => (
                        <option key={lv.id} value={lv.id} className="bg-ink-900">
                          {lv.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="match-quiz-workmode" className="mb-1 block text-xs font-medium text-[var(--ink-muted)]">
                      {t("3. Work setup", "٣. نظام العمل")}
                    </label>
                    <select
                      id="match-quiz-workmode"
                      name="work_mode"
                      value={workMode}
                      onChange={(e) => setWorkMode(e.target.value)}
                      className="ledger-input"
                    >
                      {WORK_MODES.map((wm) => (
                        <option key={wm.id} value={wm.id} className="bg-ink-900">
                          {wm.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="match-quiz-country" className="mb-1 block text-xs font-medium text-[var(--ink-muted)]">
                      {t("4. Target market", "٤. السوق المستهدف")}
                    </label>
                    <select
                      id="match-quiz-country"
                      name="quiz_country"
                      value={country}
                      onChange={(e) => setCountry(e.target.value)}
                      className="ledger-input"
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
                  <label htmlFor="match-quiz-skills" className="mb-1 block text-xs font-medium text-[var(--ink-muted)]">
                    {t("Key skills (optional)", "المهارات (اختياري)")}
                  </label>
                  <input
                    id="match-quiz-skills"
                    name="skills"
                    type="text"
                    value={skillsInput}
                    onChange={(e) => setSkillsInput(e.target.value)}
                    placeholder="e.g. Python, FastAPI, IFRS, Guest Relations"
                    className="ledger-input"
                  />
                </div>

                <button type="submit" disabled={loading} className="brass-cta w-full py-3">
                  {loading ? t("Scanning…", "جارٍ البحث…") : t("Find My Matches", "ابحث عن وظائف مناسبة")}
                </button>
              </form>
            )}

            {loading && (
              <div className="mt-5 space-y-2.5 border-t hairline pt-4">
                <div className="h-1 w-full overflow-hidden rounded-full bg-[var(--surface-recessed)]">
                  <div className="h-full w-1/3 animate-loading-sweep rounded-full bg-[var(--accent-brass)]" />
                </div>
                <div className="flex items-center gap-2.5 font-mono text-xs text-[var(--accent-brass)]">
                  <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[var(--accent-brass)] border-t-transparent" />
                  <span>{loadingLabel}</span>
                </div>
              </div>
            )}
          </div>
        </section>

        {/* ------------------------------------------------------ Scan Results */}
        {results && (
          <section aria-label="Matched roles" className="space-y-5">
            <div className="ledger-panel flex flex-col gap-4 rounded-panel p-5 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-xs font-semibold tabular-nums text-[var(--status-verified)]">
                    {results.total_matches} MATCHES READY
                  </span>
                  <span className="text-xs text-[var(--ink-muted)]">
                    Role: <strong className="text-[var(--ink-primary)]">{results.inferred_role}</strong>
                  </span>
                </div>
                {results.inferred_skills.length > 0 && (
                  <p className="mt-1 text-xs text-[var(--ink-muted)]">
                    Detected skills: {results.inferred_skills.slice(0, 5).join(", ")}
                    {results.enrichment_sources && results.enrichment_sources.length > 0 && (
                      <span className="ml-2 font-mono text-[var(--status-verified)]">
                        · Source: {results.enrichment_sources.join(", ")}
                      </span>
                    )}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={() => handleUnlockHandoff()}
                className="brass-cta shrink-0"
              >
                {t("Create my application pack", "أنشئ حزمة التقديم")}
              </button>
            </div>

            <motion.div
              variants={STAGGER_CONTAINER}
              initial="hidden"
              animate="visible"
              className="grid grid-cols-1 gap-4"
            >
              {results.matches.map((m, i) => (
                <motion.article
                  key={`${m.company_name}-${i}`}
                  variants={STAGGER_ITEM}
                  className="ledger-panel flex flex-col gap-5 rounded-panel p-5 sm:flex-row sm:items-stretch"
                >
                  <div className="min-w-0 flex-1 space-y-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <h3 className="text-base font-bold text-[var(--ink-primary)]">
                          {m.job_title}
                        </h3>
                        {(() => {
                          const fitScore = m.job_fit_score ?? m.ats_fit_estimate;
                          const isInsufficient =
                            m.score_status === "insufficient_data" ||
                            m.ats_fit_estimate == null ||
                            typeof fitScore !== "number" ||
                            !Number.isFinite(fitScore);
                          if (isInsufficient) {
                            return (
                              <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--ink-muted)]">
                                Insufficient data
                              </span>
                            );
                          }
                          return (
                            <>
                              <span className="rounded-control border border-[var(--status-verified)]/35 bg-[var(--status-verified)]/10 px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-[var(--status-verified)]">
                                Job Fit: {Math.round(fitScore)}%
                              </span>
                              {typeof m.ats_keyword_coverage === "number" &&
                                Number.isFinite(m.ats_keyword_coverage) && (
                                  <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-[var(--ink-primary)]">
                                    ATS Coverage: {Math.round(m.ats_keyword_coverage)}%
                                  </span>
                                )}
                            </>
                          );
                        })()}
                      </div>
                      <p className="mt-1 text-xs text-[var(--ink-muted)]">
                        {m.company_name} · {m.location} · Target DM:{" "}
                        <strong className="text-[var(--ink-primary)]">
                          {m.decision_maker_preview} ({m.decision_maker_title})
                        </strong>
                      </p>

                      <div className="mt-2.5 flex flex-wrap items-center gap-2 font-mono text-xs">
                        {m.source_board && (
                          <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 text-[var(--ink-primary)]">
                            {m.source_board}
                          </span>
                        )}
                        {m.work_mode && (
                          <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 capitalize text-[var(--ink-muted)]">
                            {m.work_mode}
                          </span>
                        )}
                        {m.posted_date && (
                          <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 tabular-nums text-[var(--ink-muted)]">
                            {m.posted_date}
                          </span>
                        )}
                        {m.salary_range && (
                          <span className="rounded-control border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 px-2 py-0.5 tabular-nums text-[var(--accent-brass)]">
                            {m.salary_range}
                          </span>
                        )}
                      </div>
                    </div>

                    {(m.description_snippet || m.full_description) && (
                      <p className="text-xs leading-relaxed text-[var(--ink-muted)]">
                        {(m.description_snippet || m.full_description || "").slice(0, 220)}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      {m.company_careers_url && (
                        <a
                          href={m.company_careers_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="slate-ghost !py-1 text-xs"
                        >
                          Company Careers Portal ↗
                        </a>
                      )}
                      <span className="font-mono text-xs text-[var(--ink-muted)]">
                        Contact details depend on availability and verification
                      </span>
                    </div>

                    <div className="ledger-recessed rounded-control p-3.5">
                      <div className="font-mono text-xs text-[var(--accent-brass)]">
                        Direct Note Subject: {m.outreach_subject}
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-primary)]">
                        {m.outreach_preview}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-row items-center justify-between gap-3 border-t hairline pt-4 sm:w-44 sm:flex-col sm:justify-center sm:border-l sm:border-t-0 sm:pl-5 sm:pt-0">
                    <FitRing
                      value={m.ats_fit_estimate == null ? null : (m.job_fit_score ?? m.ats_fit_estimate)}
                      status={m.score_status}
                    />
                    <button
                      type="button"
                      onClick={() => handleUnlockHandoff(m)}
                      className="brass-cta sm:w-full"
                    >
                      {t("Create application pack", "إنشاء حزمة تقديم")}
                    </button>
                  </div>
                </motion.article>
              ))}
            </motion.div>
          </section>
        )}

        <section className="space-y-3 border-t hairline pt-6">
          <h2 className="font-display text-3xl">{t("Your documents, your identity.", "مستنداتك بهويتك.")}</h2>
          <p>{t("Single-column, text-only ATS CV. Optional photo on your cover letter only.", "سيرة نصية بعمود واحد. الصورة اختيارية في خطاب التقديم فقط.")}</p>
          <p>{t("English, Arabic or bilingual. PDF and DOCX without watermarks or FLEXIR.AI branding.", "بالإنجليزية أو العربية أو باللغتين. ملفات PDF وDOCX بدون علامات مائية أو شعار المنصة.")}</p>
          <button type="button" className="slate-ghost" onClick={() => setShowSamplePack(true)}>{t("See a Real Sample Pack", "شاهد نموذج حزمة التقديم")}</button>
        </section>

        {/* ------------------------------------- Asymmetric Outreach Comparison */}
        <section
          data-editorial-reveal
          className="grid grid-cols-1 gap-8 border-t hairline pt-14 lg:grid-cols-12 lg:items-start"
        >
          <div className="lg:col-span-5 space-y-5">
            <p className="font-mono text-xs text-[var(--accent-brass)]">
              {t("How it works", "كيف يعمل")}
            </p>
            <h2 className="font-display text-3xl leading-tight text-[var(--ink-primary)] sm:text-4xl">
              {t("You choose what to send.", "أنت تقرر ما ترسله.")}
            </h2>
            <p className="text-sm leading-relaxed text-[var(--ink-muted)]">
              {t("Review your documents and send them yourself. Optional Line Manager outreach is available when contact information can be verified.", "راجع مستنداتك وأرسلها بنفسك. يتوفر التواصل مع المدير المباشر عند التحقق من بيانات الاتصال.")}
            </p>

            <div role="tablist" aria-label="Outreach comparison" className="inline-flex rounded-control border hairline bg-[var(--surface-recessed)] p-1">
              {(
                [
                  { id: "flexir", label: "FLEXIR.AI Note" },
                  { id: "generic", label: "Generic Auto-Apply" },
                ] as const
              ).map((tab) => {
                const active = comparisonTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setComparisonTab(tab.id)}
                    className={`relative z-10 rounded-[7px] px-3.5 py-1.5 text-xs font-bold transition-colors duration-150 ${
                      active
                        ? "text-ink-950"
                        : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="comparison-pill"
                        transition={TACTILE_SPRING}
                        className={`absolute inset-0 -z-10 rounded-[7px] ${
                          tab.id === "flexir"
                            ? "bg-[var(--status-verified)]"
                            : "bg-[var(--status-critical)]"
                        }`}
                      />
                    )}
                    {tab.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="ledger-panel rounded-panel p-6 lg:col-span-7">
            <AnimatePresence mode="wait">
              {comparisonTab === "flexir" ? (
                <motion.div
                  key="flexir-note"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16, ease: EDITORIAL_EASE }}
                  className="space-y-3 text-sm leading-relaxed text-[var(--ink-primary)]"
                >
                  <div className="border-b hairline pb-2.5 font-mono text-xs text-[var(--status-verified)]">
                    Subject: quick note re: backend engineer on payments
                  </div>
                  <p>Hey Maya,</p>
                  <p className="text-[var(--ink-muted)]">
                    Saw your launch last week. At my current team I rebuilt email delivery and cut
                    bounce rates by 40% while keeping throughput predictable under peak load.
                  </p>
                  <p className="text-[var(--ink-muted)]">
                    Would love to bring that same reliability work to your payments infrastructure.
                    Open to a quick 15-minute chat next week?
                  </p>
                  <div className="flex flex-wrap gap-2 border-t hairline pt-3 font-mono text-xs text-[var(--status-verified)]">
                    <span>Opens in your Gmail</span>
                    <span>·</span>
                    <span>Attach your CV yourself</span>
                    <span>·</span>
                    <span>Follow up after three days</span>
                  </div>
                </motion.div>
              ) : (
                <motion.div
                  key="generic-note"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16, ease: EDITORIAL_EASE }}
                  className="space-y-3 text-sm leading-relaxed text-[var(--ink-muted)]"
                >
                  <div className="border-b hairline pb-2.5 font-mono text-xs text-[var(--status-critical)]">
                    Subject: Application for Software Engineer - Expressing Strong Interest
                  </div>
                  <p>Dear Hiring Manager,</p>
                  <p>
                    I hope this email finds you well! I am writing to express my enthusiastic
                    interest in the Software Engineer position at your esteemed organization. Having
                    followed your rapid growth, I believe my specialized expertise closely aligns
                    with your dynamic operational requirements...
                  </p>
                  <div className="border-t hairline pt-3 font-mono text-xs text-[var(--status-critical)]">
                    Flagged as template outreach — skipped in crowded hiring inboxes.
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </section>

        {/* ------------------------------------- Verified GCC Candidate Reviews */}
        <section
          data-editorial-reveal
          className="space-y-6 border-t hairline pt-14"
        >
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="space-y-2">
              <p className="font-mono text-xs text-[var(--accent-brass)]">
                04 / Candidate Ledger
              </p>
              <h2 className="font-display text-3xl text-[var(--ink-primary)] sm:text-4xl">
                Verified interview outcomes across the Gulf
              </h2>
              <p className="text-sm text-[var(--ink-muted)]">
                Moderated candidate notes from professionals applying across Dubai, Abu Dhabi,
                Riyadh, and Doha.
              </p>
            </div>

            {publicReviews && publicReviews.total_reviews > 0 ? (
              <div className="ledger-panel flex items-center gap-4 rounded-panel px-4 py-3">
                <div>
                  <div className="font-mono text-2xl font-semibold leading-none tabular-nums text-[var(--ink-primary)]">
                    {publicReviews.average_rating.toFixed(1)}
                  </div>
                  <div className="mt-1 font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                    {publicReviews.total_reviews}{" "}
                    {publicReviews.total_reviews === 1 ? "review" : "reviews"}
                  </div>
                </div>
                <Stars value={Math.round(publicReviews.average_rating)} />
              </div>
            ) : (
              <span className="font-mono text-xs text-[var(--ink-muted)]">
                Open for verified candidates
              </span>
            )}
          </div>

          {publicReviews && publicReviews.reviews.length > 0 ? (
            <div className="grid grid-cols-1 gap-px overflow-hidden rounded-panel border hairline bg-[var(--border-hairline)] lg:grid-cols-2">
              {publicReviews.reviews.map((rev) => (
                <article
                  key={rev.id}
                  className="flex flex-col justify-between gap-4 bg-[var(--surface-elevated)] p-6"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-bold text-[var(--ink-primary)]">
                          {rev.display_name}
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-xs text-[var(--ink-muted)]">
                          <span className="text-[var(--accent-brass)]">{rev.target_role}</span>
                          <span>·</span>
                          <span>{rev.city}</span>
                        </div>
                      </div>
                      <Stars value={rev.rating} size="sm" />
                    </div>

                    <p className="text-xs leading-relaxed text-[var(--ink-muted)]">
                      &ldquo;{rev.comment_text}&rdquo;
                    </p>
                  </div>

                  <div className="flex items-center justify-between border-t hairline pt-3 font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                    <span>{new Date(rev.created_at).toLocaleDateString()}</span>
                    <span>
                      {rev.comments.length} {rev.comments.length === 1 ? "reply" : "replies"}
                    </span>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="ledger-panel rounded-panel p-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1">
                <p className="text-sm font-bold text-[var(--ink-primary)]">
                  {t("No verified candidate reviews published yet.", "لا توجد تقييمات موثقة بعد.")}
                </p>
                <p className="text-xs text-[var(--ink-muted)]">
                  Sign in and open the Community Board inside your workspace to share interview
                  feedback.
                </p>
              </div>
              <Link href="/login" className="slate-ghost shrink-0">
                {t("Share a review", "شارك تجربتك")}
              </Link>
            </div>
          )}
        </section>
        <section className="border-t hairline pt-6">
          <h2 className="font-display text-3xl">{t("Common questions", "الأسئلة الشائعة")}</h2>
          {faq.map(([question, answer]) => (
            <details key={question} className="border-b hairline py-2">
              <summary className="cursor-pointer py-3 font-semibold">{question}</summary>
              <p className="pb-3 leading-relaxed">{answer}</p>
            </details>
          ))}
          <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify({
            "@context": "https://schema.org", "@type": "FAQPage",
            mainEntity: faq.map(([name, text]) => ({ "@type": "Question", name, acceptedAnswer: { "@type": "Answer", text } })),
          }) }} />
        </section>
      </main>

      <PublicFooter activePath="/match" />

      <SamplePackModal
        isOpen={showSamplePack}
        onClose={() => setShowSamplePack(false)}
        ctaHref="#scan"
        ctaLabel={t("Match My CV Free", "طابق سيرتي مجانًا")}
      />
    </div>
  );
}

function FitRing({ value, status }: { value?: number | null; status?: ScoreStatus }) {
  const isScored =
    status !== "insufficient_data" && typeof value === "number" && Number.isFinite(value);
  const clamped = isScored ? Math.max(0, Math.min(100, Math.round(value))) : 0;
  const radius = 25;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  return (
    <div
      className="relative h-16 w-16 shrink-0"
      aria-label={isScored ? `${clamped}% match` : "Insufficient data"}
    >
      <svg viewBox="0 0 64 64" className="h-full w-full -rotate-90">
        <circle
          cx="32"
          cy="32"
          r={radius}
          fill="none"
          stroke="oklch(0.945 0.011 85 / 0.1)"
          strokeWidth="4.5"
        />
        <circle
          cx="32"
          cy="32"
          r={radius}
          fill="none"
          stroke={isScored ? "var(--status-verified)" : "var(--border-hairline-strong)"}
          strokeWidth="4.5"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={isScored ? offset : 0}
        />
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center">
        <span
          className={`font-mono font-semibold tabular-nums ${
            isScored ? "text-sm text-[var(--ink-primary)]" : "text-xs text-[var(--ink-muted)]"
          }`}
        >
          {isScored ? `${clamped}%` : "N/A"}
        </span>
      </span>
    </div>
  );
}

function Stars({ value, size = "md" }: { value: number; size?: "sm" | "md" }) {
  const dim = size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4";
  return (
    <div
      className="flex items-center gap-0.5 text-[var(--accent-brass)]"
      aria-label={`${value} out of 5 stars`}
    >
      {[1, 2, 3, 4, 5].map((star) => (
        <svg
          key={star}
          className={`${dim} ${
            star <= value ? "fill-[var(--accent-brass)]" : "fill-white/10"
          }`}
          viewBox="0 0 20 20"
          fill="currentColor"
        >
          <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
        </svg>
      ))}
    </div>
  );
}

function LinkIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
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
