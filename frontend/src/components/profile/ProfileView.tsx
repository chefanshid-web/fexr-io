"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { motion } from "motion/react";
import {
  ApplicationDetail,
  DefaultCVDocument,
  JobApplication,
  ManagerUnlockResponse,
  MatchedJobVacancy,
  ScoreStatus,
  UserResponse,
} from "@/lib/api";
import { api } from "@/lib/api";
import PaymentModal from "@/components/PaymentModal";
import AppNavbar from "@/components/AppNavbar";
import {
  STAGGER_CONTAINER,
  STAGGER_ITEM,
  TACTILE_SPRING,
} from "@/components/motion/MotionSystem";

export const CV_DOWNLOAD_TIER = "tier_cv_download_10";

const VISA_LABELS: Record<string, string> = {
  transferable_residence: "Transferable UAE/GCC residence visa",
  inside_uae_visit: "Inside UAE · visit visa (immediate joiner)",
  outside_gcc_needs_sponsorship: "Outside GCC · needs sponsorship",
  golden_visa: "UAE Golden Visa",
  freelance_visa: "Freelance / self-sponsored visa",
};

const AVAILABILITY_LABELS: Record<string, string> = {
  immediate: "Immediate joiner",
  "15_days": "15 days notice",
  "30_days": "30 days notice",
  "60_days": "60+ days notice",
  negotiable: "Negotiable",
};

const labelFor = (value: string | null | undefined, map: Record<string, string>) => {
  if (!value) return "";
  return map[value] || value.replace(/_/g, " ");
};

const initialsOf = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || "")
    .join("") || "F";

export interface ProfileViewProps {
  cv: DefaultCVDocument | null;
  jobs: MatchedJobVacancy[];
  jobsTotal: number;
  user: UserResponse | null;
  applications: JobApplication[];
  applicationDetails: Record<string, ApplicationDetail>;
  expandedApplicationId: string | null;
  loadingApplicationId: string | null;
  managerUnlocks: Record<string, ManagerUnlockResponse>;
  loading: boolean;
  jobsLoading: boolean;
  profileMissing: boolean;
  error: string;
  toast: string;
  downloading: boolean;
  generatingId: string | null;
  showPayment: boolean;
  paymentMode: "cv" | "apply" | "manager";
  onDismissError: () => void;
  onDownload: () => void;
  onApply: (vacancy: MatchedJobVacancy) => void;
  onViewDocuments: (applicationId: string) => void;
  onUnlockManager: (applicationId: string) => void;
  onClosePayment: () => void;
  onPaymentSuccess: () => void;
  onPaymentStart: () => void;
}

export default function ProfileView({
  cv,
  jobs,
  jobsTotal,
  user,
  applications,
  applicationDetails,
  expandedApplicationId,
  loadingApplicationId,
  managerUnlocks,
  loading,
  jobsLoading,
  profileMissing,
  error,
  toast,
  downloading,
  generatingId,
  showPayment,
  paymentMode,
  onDismissError,
  onDownload,
  onApply,
  onViewDocuments,
  onUnlockManager,
  onClosePayment,
  onPaymentSuccess,
  onPaymentStart,
}: ProfileViewProps) {
  const isAdmin = Boolean(user?.is_admin || user?.is_super_admin);
  const isFirstFree = (user?.free_unlocks_used ?? 0) === 0;
  const credits = user?.vacancy_credits ?? user?.credits ?? 0;
  const applyCostLabel = isAdmin || isFirstFree ? "Free" : credits >= 10 ? "10 credits" : "10 AED";
  const visaLabel = labelFor(cv?.visa_status, VISA_LABELS);
  const availabilityLabel = labelFor(cv?.availability, AVAILABILITY_LABELS);
  const unlockedPacksCount = applications.filter((a) => a.is_unlocked).length;
  const packStatusChip = isAdmin
    ? "Unlimited Packs Active"
    : unlockedPacksCount > 0
      ? `${unlockedPacksCount} Unlocked Pack${unlockedPacksCount === 1 ? "" : "s"}`
      : isFirstFree
        ? "1 Free Pack ready"
        : credits >= 10
          ? `${Math.floor(credits / 10)} Pack Credit${Math.floor(credits / 10) === 1 ? "" : "s"} ready`
          : "Pack unlock ready";
  const [activeTab, setActiveTab] = useState<"career" | "packs" | "account">("career");
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState("");
  const [unlockingManagerId, setUnlockingManagerId] = useState<string | null>(null);

  const handleSignOut = async () => {
    if (signingOut) return;
    setSigningOut(true);
    setSignOutError("");
    try {
      await api.logout();
      window.location.href = "/login";
    } catch (err) {
      console.error("Sign out failed:", err);
      setSignOutError("Could not complete sign out. Redirecting to login...");
      api.clearToken();
      window.location.href = "/login";
    } finally {
      setSigningOut(false);
    }
  };

  const handleUnlockManagerClick = async (applicationId: string) => {
    if (unlockingManagerId === applicationId) return;
    setUnlockingManagerId(applicationId);
    try {
      await Promise.resolve(onUnlockManager(applicationId));
    } finally {
      setUnlockingManagerId((current) => (current === applicationId ? null : current));
    }
  };

  return (
    <main className="ledger-shell min-h-screen overflow-x-clip">
      <AppNavbar />

      <div className="relative mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8 space-y-6">
        {error && (
          <div
            role="alert"
            className="flex items-start justify-between gap-3 rounded-panel border border-[var(--status-critical)]/45 bg-[var(--status-critical)]/10 px-4 py-3 text-sm text-[var(--ink-primary)]"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={onDismissError}
              className="shrink-0 font-mono text-xs font-semibold text-[var(--status-critical)]"
              aria-label="Dismiss error"
            >
              Dismiss
            </button>
          </div>
        )}

        {profileMissing ? (
          <section className="ledger-panel mx-auto max-w-xl rounded-panel p-8">
            <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-brass)]">
              Career Vault
            </p>
            <h1 className="mt-2 font-display text-3xl text-[var(--ink-primary)] sm:text-4xl">
              Your lifelong career profile starts here.
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-[var(--ink-muted)]">
              Complete the structured intake once. Your CV, matched GCC roles, and interview prep
              live here privately for as long as you need them.
            </p>
            <Link href="/onboarding" className="brass-cta mt-6">
              Complete onboarding
              <ArrowIcon />
            </Link>
          </section>
        ) : loading || !cv ? (
          <ProfileSkeleton />
        ) : (
          <>
            {/* Identity Header Ledger */}
            <section className="ledger-panel rounded-panel p-5 sm:p-6">
              <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
                <div className="flex min-w-0 flex-1 items-start gap-4 sm:items-center sm:gap-5">
                  <div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-panel border hairline bg-[var(--surface-recessed)] font-mono text-lg font-bold text-[var(--ink-primary)] sm:h-20 sm:w-20">
                    {cv.photo_data ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={cv.photo_data}
                        alt={`${cv.full_name} profile photo`}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      initialsOf(cv.full_name)
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                      <span className="text-[var(--status-verified)]">
                        LIFELONG VAULT · FREE
                      </span>
                    </div>

                    <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
                      <h1 className="break-words font-display text-3xl leading-tight text-[var(--ink-primary)] sm:text-4xl">
                        {cv.full_name}
                      </h1>
                      <span
                        className="inline-flex items-center gap-1 rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 font-mono text-[10px] text-[var(--ink-muted)]"
                        title="Only you can see this profile. It is never public by default."
                      >
                        <LockIcon /> Private to You
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-[var(--ink-muted)]">
                      {cv.headline || cv.target_job_title || "Add a headline in your profile editor"}
                    </p>

                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {cv.location && <Chip>{cv.location}</Chip>}
                      {visaLabel && <Chip>{visaLabel}</Chip>}
                      {availabilityLabel && <Chip>{availabilityLabel}</Chip>}
                      {cv.target_job_title && cv.target_job_title !== cv.headline && (
                        <Chip>Target: {cv.target_job_title}</Chip>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex shrink-0 items-center justify-between gap-5 border-t hairline pt-4 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
                  <FitRing
                    value={cv.completion_percentage}
                    size={84}
                    label="Profile strength"
                  />
                  <div className="flex flex-col gap-2">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-control border hairline bg-[var(--surface-recessed)] px-2.5 py-1.5 font-mono text-[10px] text-[var(--ink-muted)]">
                      <span className="text-[var(--status-verified)]">CV scanned &amp; ATS-ready</span>
                      <span aria-hidden="true">·</span>
                      <span>Restricted roles separated</span>
                      <span aria-hidden="true">·</span>
                      <span className="text-[var(--ink-primary)] font-semibold">{packStatusChip}</span>
                    </div>
                    <Link href="/dashboard" className="brass-cta">
                      Find Matching Jobs
                      <ArrowIcon />
                    </Link>
                    <Link href="/profile/edit" className="slate-ghost">
                      <PenIcon /> Edit Profile
                    </Link>
                  </div>
                </div>
              </div>
            </section>

            {/* High-Density Tab Strip */}
            <div
              role="tablist"
              aria-label="Profile sections"
              className="flex gap-1 overflow-x-auto rounded-panel border hairline bg-[var(--surface-recessed)] p-1"
            >
              {(
                [
                  { id: "career", label: "Career & Skills" },
                  { id: "packs", label: `Saved CVs & Packs (${applications.length})` },
                  { id: "account", label: "Account & Privacy" },
                ] as const
              ).map((tab) => {
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    role="tab"
                    type="button"
                    aria-selected={active}
                    onClick={() => setActiveTab(tab.id)}
                    className={`relative z-10 whitespace-nowrap rounded-control px-4 py-2 text-xs font-semibold transition-colors duration-150 ${
                      active
                        ? "text-[var(--ink-primary)]"
                        : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="profile-tab-indicator"
                        transition={TACTILE_SPRING}
                        className="absolute inset-0 -z-10 rounded-control border hairline bg-[var(--surface-elevated)]"
                      />
                    )}
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {/* CV Sheet + High-Density Telemetry Sidebar */}
            {activeTab === "career" && (
              <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
                <section aria-label="Your CV" className="ledger-panel overflow-hidden rounded-panel">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b hairline px-5 py-3">
                    <span className="flex items-center gap-2 font-mono text-[11px] text-[var(--ink-muted)]">
                      <DocIcon />
                      DEFAULT CV · READ-ONLY PREVIEW
                    </span>
                    <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-[var(--accent-brass)]">
                      <LockIcon /> Watermark-free on export
                    </span>
                  </div>

                  <article className="m-3 rounded-control bg-[var(--paper-surface)] px-5 py-6 text-[var(--paper-ink)] sm:px-8 sm:py-8">
                    <header className="border-b border-stone-300/80 pb-5">
                      <h2 className="font-display text-3xl text-[var(--paper-ink)]">
                        {cv.full_name}
                      </h2>
                      {(cv.headline || cv.target_job_title) && (
                        <p className="mt-1 text-sm font-medium text-stone-600">
                          {cv.headline || cv.target_job_title}
                        </p>
                      )}
                      <p className="mt-2 break-words font-mono text-[11px] text-stone-500">
                        {[cv.location, cv.phone, cv.email, cv.linkedin_url, cv.portfolio_url]
                          .filter(Boolean)
                          .join("  ·  ")}
                      </p>
                    </header>

                    {!cv.has_content && (
                      <div className="mt-6 rounded-control border border-dashed border-stone-300 bg-stone-100 p-4 text-sm text-stone-700">
                        Your CV is still sparse. Add work history, education, and skills to prepare
                        it for GCC recruiters.{" "}
                        <Link href="/profile/edit" className="font-semibold underline">
                          Open the editor →
                        </Link>
                      </div>
                    )}

                    <CvSection title="Professional summary">
                      <p className="text-sm leading-relaxed text-stone-700">{cv.summary}</p>
                    </CvSection>

                    {cv.experience.length > 0 && (
                      <CvSection title="Professional experience">
                        <div className="space-y-5">
                          {cv.experience.map((role, index) => (
                            <div key={`${role.job_title}-${role.company}-${index}`}>
                              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                                <h4 className="text-sm font-semibold text-[var(--paper-ink)]">
                                  {role.job_title}
                                  <span className="font-normal text-stone-500">
                                    {" "}
                                    · {role.company}
                                  </span>
                                </h4>
                                {(role.period || role.city) && (
                                  <span className="font-mono text-[11px] tabular-nums text-stone-500">
                                    {[role.city, role.period].filter(Boolean).join(" · ")}
                                  </span>
                                )}
                              </div>
                              {role.highlights.length > 0 && (
                                <ul className="mt-2 space-y-1.5 pl-4 text-sm leading-relaxed text-stone-700">
                                  {role.highlights.map((highlight, itemIndex) => (
                                    <li
                                      key={`${index}-${itemIndex}`}
                                      className="list-disc marker:text-stone-400"
                                    >
                                      {highlight}
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          ))}
                        </div>
                      </CvSection>
                    )}

                    {cv.education.length > 0 && (
                      <CvSection title="Education & certifications">
                        <div className="space-y-3">
                          {cv.education.map((entry, index) => (
                            <div key={`${entry.degree}-${index}`}>
                              <p className="text-sm font-semibold text-[var(--paper-ink)]">
                                {entry.degree}
                              </p>
                              <p className="text-xs text-stone-600">
                                {[entry.institution, entry.detail].filter(Boolean).join(" · ")}
                              </p>
                            </div>
                          ))}
                        </div>
                      </CvSection>
                    )}

                    {cv.skills.length > 0 && (
                      <CvSection title="Skills">
                        <div className="flex flex-wrap gap-1.5">
                          {cv.skills.map((skill) => (
                            <span
                              key={skill}
                              className="rounded-md border border-stone-300/70 bg-stone-200/60 px-2 py-0.5 text-[11px] font-medium text-stone-800"
                            >
                              {skill}
                            </span>
                          ))}
                        </div>
                      </CvSection>
                    )}

                    {(visaLabel || availabilityLabel || cv.target_job_title || cv.nationality) && (
                      <CvSection title="Additional details">
                        <ul className="space-y-1.5 text-sm text-stone-700">
                          {cv.target_job_title && <li>Target role: {cv.target_job_title}</li>}
                          {cv.nationality && <li>Nationality: {cv.nationality}</li>}
                          {visaLabel && <li>Visa status: {visaLabel}</li>}
                          {availabilityLabel && <li>Availability: {availabilityLabel}</li>}
                        </ul>
                      </CvSection>
                    )}
                  </article>

                  <p className="px-5 pb-4 text-center font-mono text-[11px] text-[var(--ink-muted)] sm:px-7">
                    Reading is always free · unlock once to export the clean PDF.
                  </p>
                </section>

                <aside className="space-y-4 self-start lg:sticky lg:top-20">
                  <section className="ledger-panel rounded-panel p-5">
                    <p className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[var(--ink-muted)]">
                      <DocIcon />
                      CV Export
                    </p>
                    {cv.cv_download_unlocked ? (
                      <>
                        <p className="mt-3 flex items-center gap-2 text-sm font-semibold text-[var(--status-verified)]">
                          <CheckIcon /> Unlocked · unlimited downloads
                        </p>
                        <p className="mt-1 text-xs leading-relaxed text-[var(--ink-muted)]">
                          Your entitlement is stored on your account. Export whenever needed.
                        </p>
                        <button
                          type="button"
                          onClick={onDownload}
                          disabled={downloading}
                          className="brass-cta mt-4 w-full"
                        >
                          {downloading ? "Preparing PDF..." : "Download CV (PDF)"}
                        </button>
                      </>
                    ) : (
                      <>
                        <p className="mt-3 flex items-baseline gap-2">
                          <span className="font-mono text-3xl font-semibold tabular-nums text-[var(--ink-primary)]">
                            {cv.download_price_aed}
                          </span>
                          <span className="font-mono text-xs font-bold text-[var(--accent-brass)]">
                            AED
                          </span>
                          <span className="text-xs text-[var(--ink-muted)]">once · unlimited</span>
                        </p>
                        <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-muted)]">
                          Viewing your CV is free. Unlock once to export a clean, ATS-ready PDF.
                        </p>
                        <button
                          type="button"
                          onClick={onDownload}
                          disabled={downloading}
                          className="brass-cta mt-4 w-full"
                        >
                          <LockIcon />
                          {downloading ? "Checking..." : "Unlock PDF download"}
                        </button>
                      </>
                    )}
                  </section>

                  <section className="ledger-panel rounded-panel p-5">
                    <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--ink-muted)]">
                      Candidate Parameters
                    </p>
                    <dl className="mt-3 divide-y hairline text-xs">
                      <SidebarRow label="Target role" value={cv.target_job_title} />
                      <SidebarRow label="Industry" value={cv.target_industry} />
                      <SidebarRow label="Location" value={cv.location} />
                      <SidebarRow label="Nationality" value={cv.nationality} />
                      <SidebarRow label="Visa" value={visaLabel} />
                      <SidebarRow label="Availability" value={availabilityLabel} />
                      <SidebarRow
                        label="Experience"
                        value={`${cv.experience.length} role${cv.experience.length === 1 ? "" : "s"}`}
                      />
                      <SidebarRow label="Skills" value={`${cv.skills.length} listed`} />
                    </dl>

                    <div className="mt-4 border-t hairline pt-4">
                      <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
                        Contact
                      </p>
                      <ul className="mt-2 space-y-1.5 text-xs text-[var(--ink-primary)]">
                        {cv.email && (
                          <li className="break-all">
                            <a href={`mailto:${cv.email}`} className="hover:text-[var(--accent-brass)]">
                              {cv.email}
                            </a>
                          </li>
                        )}
                        {cv.phone && (
                          <li className="font-mono tabular-nums">
                            <a
                              href={`tel:${cv.phone.replace(/\s+/g, "")}`}
                              className="hover:text-[var(--accent-brass)]"
                            >
                              {cv.phone}
                            </a>
                          </li>
                        )}
                        {cv.linkedin_url && (
                          <li>
                            <a
                              href={
                                /^https?:\/\//.test(cv.linkedin_url)
                                  ? cv.linkedin_url
                                  : `https://${cv.linkedin_url}`
                              }
                              target="_blank"
                              rel="noopener noreferrer"
                              className="hover:text-[var(--accent-brass)]"
                            >
                              LinkedIn ↗
                            </a>
                          </li>
                        )}
                        {cv.portfolio_url && (
                          <li>
                            <a
                              href={
                                /^https?:\/\//.test(cv.portfolio_url)
                                  ? cv.portfolio_url
                                  : `https://${cv.portfolio_url}`
                              }
                              target="_blank"
                              rel="noopener noreferrer"
                              className="hover:text-[var(--accent-brass)]"
                            >
                              Portfolio ↗
                            </a>
                          </li>
                        )}
                      </ul>
                    </div>

                    <div className="mt-4 border-t hairline pt-4">
                      <p className="text-xs leading-relaxed text-[var(--ink-muted)]">
                        Cover letters inherit your profile details automatically.
                      </p>
                      <Link
                        href="/profile/edit"
                        className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-[var(--accent-brass)] hover:underline"
                      >
                        Edit profile details
                        <ArrowIcon />
                      </Link>
                    </div>
                  </section>
                </aside>
              </div>
            )}

            {/* Matched Vacancies */}
            {activeTab === "career" && (
              <section className="pt-4" aria-label="Vacancies matched to your CV">
                <div className="flex flex-wrap items-end justify-between gap-3 border-b hairline pb-4">
                  <div>
                    <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--status-verified)]">
                      Matched to your CV
                    </p>
                    <h2 className="mt-1 font-display text-2xl text-[var(--ink-primary)] sm:text-3xl">
                      Active GCC roles aligned with your profile
                    </h2>
                    <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                      Browsing matches is free. Credits are consumed only when you start an
                      application pack.
                    </p>
                  </div>
                  {jobsTotal > 0 && (
                    <span className="rounded-control border hairline bg-[var(--surface-elevated)] px-3 py-1 font-mono text-xs tabular-nums text-[var(--ink-primary)]">
                      {jobsTotal} match{jobsTotal === 1 ? "" : "es"}
                    </span>
                  )}
                </div>

                {jobsLoading ? (
                  <div className="mt-4 grid gap-4 sm:grid-cols-2">
                    {[0, 1, 2, 3].map((index) => (
                      <div key={index} className="ledger-panel h-44 animate-pulse rounded-panel" />
                    ))}
                  </div>
                ) : jobs.length === 0 ? (
                  <div className="ledger-panel mt-4 rounded-panel p-6 text-sm text-[var(--ink-muted)]">
                    No matches yet. Add your target role and skills in the{" "}
                    <Link href="/profile/edit" className="font-semibold text-[var(--accent-brass)]">
                      profile editor
                    </Link>{" "}
                    to rank active vacancies.
                  </div>
                ) : (
                  <motion.div
                    variants={STAGGER_CONTAINER}
                    initial="hidden"
                    animate="visible"
                    className="mt-4 grid gap-4 sm:grid-cols-2"
                  >
                    {jobs.map((vacancy) => (
                      <JobCard
                        key={vacancy.id || `${vacancy.company_name}-${vacancy.job_title}`}
                        vacancy={vacancy}
                        generating={generatingId === (vacancy.id || vacancy.job_title)}
                        applyCostLabel={applyCostLabel}
                        onApply={() => onApply(vacancy)}
                      />
                    ))}
                  </motion.div>
                )}

                {(visaLabel || availabilityLabel) && (
                  <p className="mt-4 text-xs leading-relaxed text-[var(--ink-muted)]">
                    Matches reflect your target role, location, and skills. Visa and availability
                    details are shared only when you dispatch an application.
                  </p>
                )}
              </section>
            )}

            {/* Saved CVs & Packs */}
            {activeTab === "packs" && (
              <section className="space-y-4" aria-label="Your generated application packs">
                <div className="border-b hairline pb-3">
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-brass)]">
                    Private Document Library
                  </p>
                  <h2 className="mt-1 font-display text-2xl text-[var(--ink-primary)] sm:text-3xl">
                    Your application packs
                  </h2>
                  <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                    Review generated documents and unlock hiring-manager contacts when ready.
                  </p>
                </div>

                {applications.length === 0 ? (
                  <div className="ledger-panel rounded-panel p-6 text-sm text-[var(--ink-muted)]">
                    Your generated CVs, cover letters, and interview packs will appear here.
                  </div>
                ) : (
                  <motion.div
                    variants={STAGGER_CONTAINER}
                    initial="hidden"
                    animate="visible"
                    className="space-y-3"
                  >
                    {applications.map((application) => {
                      const title = application.job_posting?.job_title || "Application pack";
                      const company = application.job_posting?.company_name || "Employer";
                      const manager = managerUnlocks[application.id];
                      const details = applicationDetails[application.id];
                      return (
                        <motion.article
                          key={application.id}
                          variants={STAGGER_ITEM}
                          className="ledger-panel rounded-panel p-4 sm:p-5"
                        >
                          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                            <div>
                              <h3 className="font-semibold text-[var(--ink-primary)]">{title}</h3>
                              <p className="mt-1 font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                                {company} · {application.status.replace(/_/g, " ")} ·{" "}
                                {new Date(application.created_at).toLocaleDateString()}
                              </p>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <button
                                type="button"
                                disabled={loadingApplicationId === application.id}
                                onClick={() => onViewDocuments(application.id)}
                                className="slate-ghost disabled:opacity-60 disabled:cursor-not-allowed"
                              >
                                {loadingApplicationId === application.id
                                  ? "Loading..."
                                  : expandedApplicationId === application.id
                                    ? "Hide documents"
                                    : "Preview documents"}
                              </button>
                              {manager?.email ? (
                                <a
                                  className="brass-cta"
                                  href={`mailto:${encodeURIComponent(manager.email)}?subject=${encodeURIComponent(`Application for ${title} at ${company}`)}&body=${encodeURIComponent(manager.drafted_message)}`}
                                >
                                  Open email draft
                                </a>
                              ) : manager?.linkedin_url ? (
                                <a
                                  className="brass-cta"
                                  href={manager.linkedin_url.startsWith("http") ? manager.linkedin_url : `https://${manager.linkedin_url}`}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                >
                                  Open LinkedIn profile
                                </a>
                              ) : manager ? (
                                <span className="font-mono text-[11px] text-[var(--ink-muted)]">
                                  Direct email unavailable for this contact
                                </span>
                              ) : (
                                <button
                                  type="button"
                                  disabled={unlockingManagerId === application.id}
                                  onClick={() => handleUnlockManagerClick(application.id)}
                                  className="slate-ghost disabled:opacity-60 disabled:cursor-not-allowed"
                                >
                                  {unlockingManagerId === application.id
                                    ? "Loading..."
                                    : application.has_unlocked_manager
                                      ? "Load manager draft"
                                      : "Unlock manager · 10 AED"}
                                </button>
                              )}
                            </div>
                          </div>

                          {manager && (
                            <div className="mt-3 rounded-control border border-[var(--status-verified)]/30 bg-[var(--status-verified)]/10 p-3 text-xs text-[var(--ink-primary)]">
                              <strong>{manager.name}</strong> · {manager.title} ·{" "}
                              <span className="font-mono">{manager.email}</span>
                              <p className="mt-1 text-[var(--ink-muted)]">
                                Opens in your email client as an editable draft.
                              </p>
                            </div>
                          )}

                          {expandedApplicationId === application.id && (
                            <div className="mt-4 border-t hairline pt-4">
                              {!details ? (
                                <p className="text-xs text-[var(--ink-muted)]">
                                  Loading read-only document previews...
                                </p>
                              ) : details.assets.length === 0 ? (
                                <p className="text-xs text-[var(--ink-muted)]">
                                  No generated documents are available yet.
                                </p>
                              ) : (
                                <div className="space-y-2">
                                  {details.assets.map((asset) => {
                                    const content =
                                      asset.content_text ||
                                      (asset.content_json
                                        ? JSON.stringify(asset.content_json, null, 2)
                                        : "");
                                    return (
                                      <details
                                        key={`${asset.asset_type}-${asset.version}`}
                                        className="ledger-recessed rounded-control"
                                      >
                                        <summary className="cursor-pointer px-3 py-2 font-mono text-xs font-semibold text-[var(--accent-brass)]">
                                          {asset.asset_type.replace(/_/g, " ")} · v{asset.version}
                                        </summary>
                                        <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words border-t hairline p-3 font-mono text-[11px] leading-relaxed text-[var(--ink-muted)]">
                                          {content || "No text preview available for this document."}
                                        </pre>
                                      </details>
                                    );
                                  })}
                                </div>
                              )}
                            </div>
                          )}
                        </motion.article>
                      );
                    })}
                  </motion.div>
                )}
              </section>
            )}

            {/* Account & Privacy */}
            {activeTab === "account" && (
              <section className="grid gap-4 sm:grid-cols-2" aria-label="Account and privacy">
                <div className="ledger-panel rounded-panel p-5">
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--ink-muted)]">
                    Credits &amp; Wallet
                  </p>
                  <div className="mt-3 space-y-2 text-sm text-[var(--ink-muted)]">
                    <p>
                      <span className="font-mono font-semibold tabular-nums text-[var(--ink-primary)]">
                        {user?.subscription_tier === "pro_monthly"
                          ? "Unlimited Pro"
                          : `${credits} vacancy credit${credits === 1 ? "" : "s"}`}
                      </span>{" "}
                      {isFirstFree && user && !isAdmin ? "· 1st unlock still free" : ""}
                    </p>
                    {typeof user?.contact_credits === "number" && (
                      <p className="font-mono text-xs tabular-nums">
                        {user.contact_credits} contact credit
                        {user.contact_credits === 1 ? "" : "s"} for Line Manager unlocks
                      </p>
                    )}
                  </div>
                  <Link href="/dashboard" className="slate-ghost mt-4">
                    Buy credits in Find Jobs
                  </Link>
                </div>

                <div className="ledger-panel rounded-panel p-5">
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--ink-muted)]">
                    Privacy &amp; Controls
                  </p>
                  <p className="mt-3 text-xs leading-relaxed text-[var(--ink-muted)]">
                    Your career vault is private to you. Profile cards are never public unless you
                    explicitly enable a shareable link.
                  </p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Link href="/settings" className="slate-ghost">
                      Notification settings
                    </Link>
                    <button
                      type="button"
                      disabled={signingOut}
                      onClick={handleSignOut}
                      className="rounded-control border border-[var(--status-critical)]/35 bg-[var(--status-critical)]/10 px-3.5 py-2 text-xs font-semibold text-[var(--status-critical)] transition-colors duration-150 hover:bg-[var(--status-critical)]/20 disabled:opacity-60 disabled:cursor-not-allowed"
                    >
                      {signingOut ? "Signing out..." : "Sign Out"}
                    </button>
                  </div>
                  {signOutError && (
                    <p role="alert" className="mt-2 text-xs text-[var(--status-critical)]">
                      {signOutError}
                    </p>
                  )}
                </div>
              </section>
            )}
          </>
        )}
      </div>

      <div
        aria-live="polite"
        className={`pointer-events-none fixed inset-x-0 bottom-5 z-40 flex justify-center px-4 transition-opacity duration-200 ${
          toast ? "opacity-100" : "opacity-0"
        }`}
      >
        {toast && (
          <div className="ledger-panel pointer-events-auto max-w-md rounded-control px-4 py-3 text-sm text-[var(--ink-primary)] shadow-ledger">
            {toast}
          </div>
        )}
      </div>

      <PaymentModal
        isOpen={showPayment}
        onClose={onClosePayment}
        defaultTier={
          paymentMode === "cv"
            ? CV_DOWNLOAD_TIER
            : paymentMode === "manager"
              ? "tier_contact_1"
              : "tier_single_unlock_10"
        }
        allowedTiers={
          paymentMode === "cv"
            ? [CV_DOWNLOAD_TIER]
            : paymentMode === "manager"
              ? ["tier_contact_1"]
              : null
        }
        applicationId={null}
        addManager={paymentMode === "manager"}
        title={
          paymentMode === "cv"
            ? "Unlock CV Download"
            : paymentMode === "manager"
              ? "Unlock Hiring Manager Contact"
              : "Unlock Your Application Package"
        }
        returnPath="/profile"
        onSuccess={onPaymentSuccess}
        onPaymentStart={onPaymentStart}
      />
    </main>
  );
}

function Chip({ children }: { children: ReactNode }) {
  return (
    <span className="ledger-recessed rounded-control px-2.5 py-1 text-[11px] font-medium text-[var(--ink-muted)]">
      {children}
    </span>
  );
}

function CvSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6 border-t border-stone-300/75 pt-5 first-of-type:mt-0 first-of-type:border-t-0 first-of-type:pt-0">
      <h3 className="mb-2.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-stone-500">
        {title}
      </h3>
      {children}
    </section>
  );
}

function SidebarRow({ label, value }: { label: string; value?: string | null }) {
  if (!value) return null;
  return (
    <div className="flex items-baseline justify-between gap-3 py-2">
      <dt className="text-[11px] text-[var(--ink-muted)]">{label}</dt>
      <dd className="text-right font-medium text-[var(--ink-primary)]">{value}</dd>
    </div>
  );
}

function JobCard({
  vacancy,
  generating,
  applyCostLabel,
  onApply,
}: {
  vacancy: MatchedJobVacancy;
  generating: boolean;
  applyCostLabel: string;
  onApply: () => void;
}) {
  const skills = vacancy.required_skills?.slice(0, 4) ?? [];
  const extraSkills = Math.max(0, (vacancy.required_skills?.length ?? 0) - skills.length);
  const fitScore =
    vacancy.score_status === "insufficient_data" || vacancy.ats_fit_score == null
      ? null
      : (vacancy.job_fit_score ?? vacancy.ats_fit_score);
  const isScored =
    vacancy.score_status !== "insufficient_data" &&
    typeof fitScore === "number" &&
    Number.isFinite(fitScore);
  const hasCoverage =
    isScored &&
    typeof vacancy.ats_keyword_coverage === "number" &&
    Number.isFinite(vacancy.ats_keyword_coverage);

  return (
    <motion.article
      variants={STAGGER_ITEM}
      className="ledger-panel flex flex-col justify-between rounded-panel p-5"
    >
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="truncate text-base font-bold text-[var(--ink-primary)]">
              {vacancy.job_title}
            </h3>
            <p className="mt-0.5 truncate text-xs text-[var(--ink-muted)]">
              {[vacancy.company_name, vacancy.location].filter(Boolean).join(" · ")}
            </p>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              {isScored ? (
                <>
                  <span className="rounded-control border border-[var(--status-verified)]/30 bg-[var(--status-verified)]/10 px-2 py-0.5 font-mono text-[10px] font-semibold tabular-nums text-[var(--status-verified)]">
                    Job Fit: {Math.round(fitScore)}%
                  </span>
                  {hasCoverage && (
                    <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 font-mono text-[10px] font-semibold tabular-nums text-[var(--ink-primary)]">
                      ATS Coverage: {Math.round(vacancy.ats_keyword_coverage!)}%
                    </span>
                  )}
                </>
              ) : (
                <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 font-mono text-[10px] font-semibold text-[var(--ink-muted)]">
                  Insufficient data
                </span>
              )}
            </div>
          </div>
          <FitRing value={fitScore} status={vacancy.score_status} size={50} stroke={4} />
        </div>

        {vacancy.salary_range && (
          <p className="mt-2 font-mono text-xs font-semibold tabular-nums text-[var(--status-verified)]">
            {vacancy.salary_range}
          </p>
        )}

        {vacancy.description_snippet && (
          <p className="mt-3 line-clamp-3 text-xs leading-relaxed text-[var(--ink-muted)]">
            {vacancy.description_snippet}
          </p>
        )}

        {skills.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {skills.map((skill) => (
              <span
                key={skill}
                className="ledger-recessed rounded-control px-2 py-0.5 text-[10px] font-medium text-[var(--ink-muted)]"
              >
                {skill}
              </span>
            ))}
            {extraSkills > 0 && (
              <span className="px-2 py-0.5 font-mono text-[10px] text-[var(--ink-muted)]">
                +{extraSkills}
              </span>
            )}
          </div>
        )}
      </div>

      <div className="mt-4 flex items-center justify-between gap-3 border-t hairline pt-3">
        {vacancy.source_url ? (
          <a
            href={vacancy.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="font-mono text-[11px] text-[var(--ink-muted)] hover:text-[var(--accent-brass)]"
          >
            View posting ↗
          </a>
        ) : (
          <span className="font-mono text-[11px] text-[var(--ink-muted)]">Discovered match</span>
        )}
        <button
          type="button"
          onClick={onApply}
          disabled={generating}
          className="brass-cta"
        >
          {generating ? "Preparing..." : `Apply · ${applyCostLabel}`}
        </button>
      </div>
    </motion.article>
  );
}

function FitRing({
  value,
  status,
  size = 54,
  stroke = 4.5,
  label,
}: {
  value?: number | null;
  status?: ScoreStatus;
  size?: number;
  stroke?: number;
  label?: string;
}) {
  const isScored =
    status !== "insufficient_data" && typeof value === "number" && Number.isFinite(value);
  const pct = isScored ? Math.min(100, Math.max(0, value)) : 0;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const dash = isScored ? (pct / 100) * circumference : circumference;

  return (
    <div
      className="flex flex-col items-center"
      aria-label={isScored ? `${Math.round(pct)}%` : "Insufficient data"}
    >
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="oklch(0.945 0.011 85 / 0.1)"
            strokeWidth={stroke}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={isScored ? "var(--status-verified)" : "var(--border-hairline-strong)"}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={`${dash} ${circumference}`}
          />
        </svg>
        <span
          className={`absolute inset-0 flex items-center justify-center font-mono font-semibold tabular-nums ${
            isScored ? "text-[var(--ink-primary)]" : "text-[var(--ink-muted)]"
          }`}
          style={{ fontSize: isScored ? (size <= 60 ? 12 : 18) : 10 }}
        >
          {isScored ? `${Math.round(pct)}%` : "N/A"}
        </span>
      </div>
      {label && (
        <span className="mt-1.5 font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
          {label}
        </span>
      )}
    </div>
  );
}

function ProfileSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading profile">
      <div className="ledger-panel h-36 animate-pulse rounded-panel" />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="ledger-panel h-[520px] animate-pulse rounded-panel" />
        <div className="space-y-4">
          <div className="ledger-panel h-44 animate-pulse rounded-panel" />
          <div className="ledger-panel h-56 animate-pulse rounded-panel" />
        </div>
      </div>
    </div>
  );
}

function LockIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="5" y="10" width="14" height="10" rx="2" stroke="currentColor" strokeWidth="1.8" />
      <path d="M8 10V7.5a4 4 0 018 0V10" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M5 12.5l4 4L19 7"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function DocIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M7 3h7l4 4v14a1 1 0 01-1 1H7a1 1 0 01-1-1V4a1 1 0 011-1z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      <path d="M14 3v4h4M9 13h6M9 17h6" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

function PenIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4 20l4.5-1L19 8.5a2.1 2.1 0 00-3-3L5.5 16 4 20z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function ArrowIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M5 12h14M13 6l6 6-6 6"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
