"use client";

import Link from "next/link";
import { useId, useState, type ReactNode } from "react";
import {
  ApplicationDetail,
  DefaultCVDocument,
  JobApplication,
  ManagerUnlockResponse,
  MatchedJobVacancy,
  UserResponse,
} from "@/lib/api";
import { api } from "@/lib/api";
import PaymentModal from "@/components/PaymentModal";
import AppNavbar from "@/components/AppNavbar";
import Logo from "@/components/Logo";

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
  const [activeTab, setActiveTab] = useState<"career" | "packs" | "account">("career");

  return (
    <main className="aurora-shell font-tech min-h-screen overflow-x-hidden selection:bg-cyan-400/30 selection:text-white">
      <AppNavbar />

      <div className="relative mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-10">
        {error && (
          <div
            role="alert"
            className="glass mb-6 flex items-start justify-between gap-3 rounded-2xl border-critical/40 bg-critical/10 px-4 py-3 text-sm text-critical"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={onDismissError}
              className="shrink-0 font-bold"
              aria-label="Dismiss error"
            >
              ✕
            </button>
          </div>
        )}

        {profileMissing ? (
          <section className="glass rise mx-auto max-w-xl rounded-3xl p-8 text-center">
            <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-400/25 to-indigo-500/25 text-emerald-300 shadow-glow">
              <SparkIcon />
            </span>
            <p className="mt-5 text-[11px] font-semibold uppercase tracking-[0.22em] text-cyan-300/80">
              Career vault
            </p>
            <h1 className="mt-2 text-3xl font-extrabold text-mist-100">
              Your <span className="aurora-text">lifelong profile</span> starts here
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-mist-300">
              Complete the short onboarding once. Your CV, matched vacancies and interview
              practice all live here, free, for as long as you need them.
            </p>
            <Link href="/onboarding" className="aurora-cta mt-6">
              Complete onboarding
            </Link>
          </section>
        ) : loading || !cv ? (
          <ProfileSkeleton />
        ) : (
          <>
            {/* Identity */}
            <section className="rise glass shine relative overflow-hidden rounded-3xl p-1">
              <div className="rounded-[22px] bg-gradient-to-br from-white/[0.04] to-transparent p-5 sm:p-7">
                <div className="flex flex-col gap-6 lg:flex-row lg:items-center">
                  <div className="flex min-w-0 flex-1 items-center gap-5">
                    <div className="relative h-20 w-20 shrink-0">
                      <span
                        className="spin-slow absolute -inset-[3px] rounded-[22px] opacity-80"
                        style={{
                          background:
                            "conic-gradient(from 0deg, #6ee7b7, #22d3ee, #a78bfa, #6ee7b7)",
                        }}
                        aria-hidden="true"
                      />
                      <div className="absolute inset-0 flex items-center justify-center overflow-hidden rounded-[19px] border border-white/10 bg-ink-800 text-2xl font-bold text-mist-300">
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
                    </div>

                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-300">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-aurora-pulse" />
                        Lifelong career profile · free forever
                      </p>
                      <span
                        className="ms-2 inline-flex items-center gap-1 rounded-full border border-cyan-300/25 bg-cyan-300/10 px-2 py-0.5 align-middle text-[10px] font-bold uppercase tracking-wide text-cyan-200"
                        title="Only you can see this profile. It is never public by default."
                      >
                        <LockIcon /> Private to You
                      </span>
                      <h1 className="mt-1.5 break-words text-3xl font-extrabold leading-tight text-mist-100 sm:text-4xl">
                        {cv.full_name}
                      </h1>
                      <p className="mt-1.5 text-sm text-mist-300">
                        {cv.headline ||
                          cv.target_job_title ||
                          "Add a headline in your profile editor"}
                      </p>
                      <div className="mt-3 flex flex-wrap gap-2">
                        {cv.location && <Chip>{cv.location}</Chip>}
                        {visaLabel && <Chip>{visaLabel}</Chip>}
                        {availabilityLabel && <Chip>{availabilityLabel}</Chip>}
                        {cv.target_job_title && cv.target_job_title !== cv.headline && (
                          <Chip>Target: {cv.target_job_title}</Chip>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-5 lg:flex-col lg:items-end">
                    <FitRing
                      value={cv.completion_percentage}
                      size={104}
                      label="Profile strength"
                    />
                    <Link
                      href="/profile/edit"
                      className="aurora-ghost text-xs"
                    >
                      Improve profile
                      <ArrowIcon />
                    </Link>
                  </div>
                </div>
              </div>
            </section>

            {/* Primary action + progressive-disclosure tabs */}
            <div className="mt-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <Link href="/dashboard" className="aurora-cta sm:w-auto">
                Find Matching Jobs →
              </Link>
              <Link href="/profile/edit" className="aurora-ghost sm:w-auto">
                <PenIcon /> Edit Profile
              </Link>
            </div>

            <div
              role="tablist"
              aria-label="Profile sections"
              className="mt-6 flex gap-1.5 overflow-x-auto rounded-2xl border border-white/10 bg-white/5 p-1.5"
            >
              {(
                [
                  { id: "career", label: "Career & Skills" },
                  { id: "packs", label: "Saved CVs & Packs" },
                  { id: "account", label: "Account & Privacy" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  role="tab"
                  type="button"
                  aria-selected={activeTab === tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`whitespace-nowrap rounded-xl px-3.5 py-2 text-xs font-bold transition-all ${
                    activeTab === tab.id
                      ? "bg-white/10 text-mist-100"
                      : "text-mist-400 hover:text-mist-200"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {/* CV + sidebar */}
            {activeTab === "career" && (
            <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
              <section
                aria-label="Your CV"
                className="glass hover-lift overflow-hidden rounded-3xl"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b hairline px-5 py-3.5 sm:px-7">
                  <span className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-300/90">
                    <span className="flex h-6 w-6 items-center justify-center rounded-lg border border-white/10 bg-white/5 text-mist-300">
                      <DocIcon />
                    </span>
                    Default CV · read-only
                  </span>
                  <span className="flex items-center gap-1.5 rounded-full border border-amber-300/25 bg-amber-300/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-amber-200">
                    <LockIcon /> Preview
                  </span>
                </div>

                <article className="m-3 rounded-2xl bg-white px-5 py-6 text-ink-950 shadow-[0_30px_80px_-40px_rgba(0,0,0,0.9)] sm:px-8 sm:py-8">
                  <header className="border-b border-slate-200 pb-5">
                    <h2 className="font-display text-2xl font-semibold text-ink-950 sm:text-3xl">
                      {cv.full_name}
                    </h2>
                    {(cv.headline || cv.target_job_title) && (
                      <p className="mt-1 text-sm font-medium text-slate-600">
                        {cv.headline || cv.target_job_title}
                      </p>
                    )}
                    <p className="mt-2 break-words text-xs text-slate-500">
                      {[cv.location, cv.phone, cv.email, cv.linkedin_url, cv.portfolio_url]
                        .filter(Boolean)
                        .join("  ·  ")}
                    </p>
                  </header>

                  {!cv.has_content && (
                    <div className="mt-6 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-600">
                      Your CV is still thin. Add work history, education and skills to make it
                      recruiter-ready.{" "}
                      <Link href="/profile/edit" className="font-semibold text-signal-600">
                        Open the editor →
                      </Link>
                    </div>
                  )}

                  <CvSection title="Professional summary">
                    <p className="text-sm leading-relaxed text-slate-700">{cv.summary}</p>
                  </CvSection>

                  {cv.experience.length > 0 && (
                    <CvSection title="Professional experience">
                      <div className="space-y-5">
                        {cv.experience.map((role, index) => (
                          <div key={`${role.job_title}-${role.company}-${index}`}>
                            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                              <h4 className="text-sm font-semibold text-ink-950">
                                {role.job_title}
                                <span className="font-normal text-slate-500"> · {role.company}</span>
                              </h4>
                              {(role.period || role.city) && (
                                <span className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                                  {[role.city, role.period].filter(Boolean).join(" · ")}
                                </span>
                              )}
                            </div>
                            {role.highlights.length > 0 && (
                              <ul className="mt-2 space-y-1.5 pl-4 text-sm leading-relaxed text-slate-600">
                                {role.highlights.map((highlight, itemIndex) => (
                                  <li
                                    key={`${index}-${itemIndex}`}
                                    className="list-disc marker:text-slate-400"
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
                            <p className="text-sm font-semibold text-ink-950">{entry.degree}</p>
                            <p className="text-xs text-slate-500">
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
                            className="rounded-md bg-slate-100 px-2 py-1 text-[11px] font-medium text-slate-700"
                          >
                            {skill}
                          </span>
                        ))}
                      </div>
                    </CvSection>
                  )}

                  {(visaLabel || availabilityLabel || cv.target_job_title || cv.nationality) && (
                    <CvSection title="Additional details">
                      <ul className="space-y-1.5 text-sm text-slate-700">
                        {cv.target_job_title && <li>Target role: {cv.target_job_title}</li>}
                        {cv.nationality && <li>Nationality: {cv.nationality}</li>}
                        {visaLabel && <li>Visa status: {visaLabel}</li>}
                        {availabilityLabel && <li>Availability: {availabilityLabel}</li>}
                      </ul>
                    </CvSection>
                  )}
                </article>

                <p className="px-5 pb-4 pt-0 text-center text-[11px] text-mist-500 sm:px-7">
                  Reading is always free · unlock once to export the clean PDF.
                </p>
              </section>

              <aside className="space-y-4 self-start lg:sticky lg:top-24">
                <section className="glass shine relative overflow-hidden rounded-2xl p-5">
                  <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-mist-500">
                    <span className="flex h-6 w-6 items-center justify-center rounded-lg border border-white/10 bg-white/5 text-cyan-300">
                      <DocIcon />
                    </span>
                    CV export
                  </p>
                  {cv.cv_download_unlocked ? (
                    <>
                      <p className="mt-3 flex items-center gap-2 text-sm font-semibold text-positive">
                        <CheckIcon /> Unlocked · unlimited downloads
                      </p>
                      <p className="mt-1 text-xs leading-relaxed text-mist-500">
                        Your entitlement is stored on your account. Download as often as you like.
                      </p>
                      <button
                        type="button"
                        onClick={onDownload}
                        disabled={downloading}
                        className="aurora-cta mt-4 w-full"
                      >
                        {downloading ? "Preparing PDF…" : "Download CV (PDF)"}
                      </button>
                    </>
                  ) : (
                    <>
                      <p className="mt-3 flex items-baseline gap-2">
                        <span className="text-3xl font-extrabold text-mist-100">
                          {cv.download_price_aed}
                        </span>
                        <span className="text-sm font-bold text-cyan-300">AED</span>
                        <span className="text-xs text-mist-500">once · unlimited</span>
                      </p>
                      <p className="mt-1 text-xs leading-relaxed text-mist-500">
                        Viewing your CV is always free. Unlock once to export it as a clean,
                        ATS-friendly PDF.
                      </p>
                      <button
                        type="button"
                        onClick={onDownload}
                        disabled={downloading}
                        className="aurora-cta mt-4 w-full"
                      >
                        <LockIcon />
                        {downloading ? "Checking…" : "Unlock PDF download"}
                      </button>
                    </>
                  )}
                </section>

                <section className="glass rounded-2xl p-5">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-mist-500">
                    At a glance
                  </p>
                  <dl className="mt-3 space-y-3 text-sm">
                    <SidebarRow label="Target role" value={cv.target_job_title} />
                    <SidebarRow label="Target industry" value={cv.target_industry} />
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
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-mist-600">
                      Contact
                    </p>
                    <ul className="mt-2 space-y-1.5 text-xs text-mist-300">
                      {cv.email && (
                        <li className="break-all">
                          <a href={`mailto:${cv.email}`} className="hover:text-cyan-300">
                            {cv.email}
                          </a>
                        </li>
                      )}
                      {cv.phone && (
                        <li>
                          <a href={`tel:${cv.phone.replace(/\s+/g, "")}`} className="hover:text-cyan-300">
                            {cv.phone}
                          </a>
                        </li>
                      )}
                      {cv.linkedin_url && (
                        <li className="break-all">
                          <a
                            href={/^https?:\/\//.test(cv.linkedin_url) ? cv.linkedin_url : `https://${cv.linkedin_url}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="hover:text-cyan-300"
                          >
                            LinkedIn
                          </a>
                        </li>
                      )}
                      {cv.portfolio_url && (
                        <li className="break-all">
                          <a
                            href={/^https?:\/\//.test(cv.portfolio_url) ? cv.portfolio_url : `https://${cv.portfolio_url}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="hover:text-cyan-300"
                          >
                            Portfolio
                          </a>
                        </li>
                      )}
                    </ul>
                  </div>
                  <div className="mt-4 border-t hairline pt-4">
                    <p className="text-xs leading-relaxed text-mist-500">
                      Your cover letters use the same profile photo and details automatically.
                    </p>
                    <Link
                      href="/profile/edit"
                      className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-cyan-300 hover:text-cyan-200"
                    >
                      Edit profile details
                      <ArrowIcon />
                    </Link>
                  </div>
                </section>
              </aside>
            </div>
            )}

            {/* Matched vacancies (career tab) */}
            {activeTab === "career" && (
            <section className="mt-12" aria-label="Vacancies matched to your CV">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-300">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-aurora-pulse" />
                    Matched to your CV
                  </p>
                  <h2 className="mt-1.5 text-2xl font-extrabold text-mist-100 sm:text-3xl">
                    Vacancies worth your <span className="aurora-text">next move</span>
                  </h2>
                  <p className="mt-1 text-sm text-mist-500">
                    Browsing is free. You only pay when you start an application.
                  </p>
                </div>
                {jobsTotal > 0 && (
                  <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-semibold text-mist-300">
                    {jobsTotal} match{jobsTotal === 1 ? "" : "es"}
                  </span>
                )}
              </div>

              {jobsLoading ? (
                <div className="mt-5 grid gap-4 sm:grid-cols-2">
                  {[0, 1, 2, 3].map((index) => (
                    <div key={index} className="glass-soft h-48 animate-pulse rounded-2xl" />
                  ))}
                </div>
              ) : jobs.length === 0 ? (
                <div className="glass mt-5 rounded-2xl p-6 text-sm text-mist-300">
                  No matches yet. Add your target role and skills in the{" "}
                  <Link href="/profile/edit" className="font-semibold text-cyan-300">
                    profile editor
                  </Link>{" "}
                  and we will start ranking vacancies for you.
                </div>
              ) : (
                <div className="mt-5 grid gap-4 sm:grid-cols-2">
                  {jobs.map((vacancy, index) => (
                    <JobCard
                      key={vacancy.id || `${vacancy.company_name}-${vacancy.job_title}`}
                      vacancy={vacancy}
                      generating={generatingId === (vacancy.id || vacancy.job_title)}
                      applyCostLabel={applyCostLabel}
                      onApply={() => onApply(vacancy)}
                      index={index}
                    />
                  ))}
                </div>
              )}

              {(visaLabel || availabilityLabel) && (
                <p className="mt-4 text-xs leading-relaxed text-mist-600">
                  Matches consider your target role, location and skills. Visa and availability
                  are shared with employers only when you start an application.
                </p>
              )}
            </section>
            )}

            {/* Saved CVs & Packs tab */}
            {activeTab === "packs" && (
            <section className="mt-12" aria-label="Your generated application packs">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-300/90">
                  Private document library
                </p>
                <h2 className="mt-1.5 text-2xl font-extrabold text-mist-100 sm:text-3xl">
                  Your application packs
                </h2>
                <p className="mt-1 text-sm text-mist-500">
                  Review your generated documents and unlock hiring-manager details when you are ready.
                </p>
              </div>

              {applications.length === 0 ? (
                <div className="glass mt-5 rounded-2xl p-6 text-sm text-mist-300">
                  Your generated CVs, cover letters, and interview packs will appear here.
                </div>
              ) : (
                <div className="mt-5 space-y-3">
                  {applications.map((application) => {
                    const title = application.job_posting?.job_title || "Application pack";
                    const company = application.job_posting?.company_name || "Employer";
                    const manager = managerUnlocks[application.id];
                    const details = applicationDetails[application.id];
                    return (
                      <article key={application.id} className="glass rounded-2xl p-4 sm:p-5">
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <div>
                            <h3 className="font-bold text-mist-100">{title}</h3>
                            <p className="mt-1 text-xs text-mist-400">
                              {company} · {application.status.replace(/_/g, " ")} ·{" "}
                              {new Date(application.created_at).toLocaleDateString()}
                            </p>
                          </div>
                          <div className="flex flex-wrap gap-2">
                            <button
                              type="button"
                              onClick={() => onViewDocuments(application.id)}
                              className="aurora-ghost text-xs"
                            >
                              {loadingApplicationId === application.id
                                ? "Loading documents…"
                                : expandedApplicationId === application.id
                                  ? "Hide documents"
                                  : "Preview documents"}
                            </button>
                            {manager?.email ? (
                              <a
                                className="aurora-cta text-xs"
                                href={`mailto:${encodeURIComponent(manager.email)}?subject=${encodeURIComponent(`Application for ${title} at ${company}`)}&body=${encodeURIComponent(manager.drafted_message)}`}
                              >
                                Open email draft
                              </a>
                            ) : (
                              <button
                                type="button"
                                onClick={() => onUnlockManager(application.id)}
                                className="aurora-ghost text-xs"
                              >
                                {application.has_unlocked_manager ? "Load manager draft" : "Unlock manager · 10 AED"}
                              </button>
                            )}
                          </div>
                        </div>

                        {manager && (
                          <div className="mt-3 rounded-xl border border-emerald-400/20 bg-emerald-400/5 p-3 text-xs text-mist-200">
                            <strong>{manager.name}</strong> · {manager.title} · {manager.email}
                            <p className="mt-1 text-mist-400">
                              The email opens as a draft. Review and send it yourself.
                            </p>
                          </div>
                        )}

                        {expandedApplicationId === application.id && (
                          <div className="mt-4 border-t border-white/10 pt-4">
                            {!details ? (
                              <p className="text-xs text-mist-400">Loading read-only document previews…</p>
                            ) : details.assets.length === 0 ? (
                              <p className="text-xs text-mist-400">No generated documents are available yet.</p>
                            ) : (
                              <div className="space-y-2">
                                {details.assets.map((asset) => {
                                  const content =
                                    asset.content_text ||
                                    (asset.content_json ? JSON.stringify(asset.content_json, null, 2) : "");
                                  return (
                                    <details key={`${asset.asset_type}-${asset.version}`} className="rounded-xl border border-white/10 bg-black/10">
                                      <summary className="cursor-pointer px-3 py-2 text-xs font-semibold text-cyan-200">
                                        {asset.asset_type.replace(/_/g, " ")} · version {asset.version}
                                      </summary>
                                      <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words border-t border-white/10 p-3 text-[11px] leading-relaxed text-mist-300">
                                        {content || "No text preview available for this document."}
                                      </pre>
                                    </details>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
            )}

            {/* Account & Privacy tab */}
            {activeTab === "account" && (
              <section className="mt-10 grid gap-4 sm:grid-cols-2" aria-label="Account and privacy">
                <div className="glass rounded-2xl p-5">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-mist-500">
                    Credits & Wallet
                  </p>
                  <div className="mt-3 space-y-2 text-sm text-mist-300">
                    <p>
                      <span className="font-bold text-mist-100">
                        {user?.subscription_tier === "pro_monthly"
                          ? "Unlimited Pro"
                          : `${credits} vacancy credit${credits === 1 ? "" : "s"}`}
                      </span>{" "}
                      {isFirstFree && user && !isAdmin ? "· 1st unlock still free" : ""}
                    </p>
                    {typeof user?.contact_credits === "number" && (
                      <p>{user.contact_credits} contact credit{user.contact_credits === 1 ? "" : "s"} for Line Manager unlocks</p>
                    )}
                  </div>
                  <Link href="/dashboard" className="aurora-ghost mt-4 text-xs">
                    Buy credits in Find Jobs
                  </Link>
                </div>

                <div className="glass rounded-2xl p-5">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-mist-500">
                    Privacy
                  </p>
                  <p className="mt-3 text-xs leading-relaxed text-mist-400">
                    Your career vault is private to you. Profile cards are never public unless
                    you explicitly enable a shareable link.
                  </p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Link href="/settings" className="aurora-ghost text-xs">
                      Notification settings
                    </Link>
                    <button
                      type="button"
                      onClick={() => api.logout().then(() => {
                        window.location.href = "/login";
                      })}
                      className="rounded-full border border-rose-400/30 bg-rose-500/10 px-3.5 py-2 text-xs font-bold text-rose-300 transition-colors hover:bg-rose-500/20"
                    >
                      Sign Out
                    </button>
                  </div>
                </div>
              </section>
            )}
          </>
        )}
      </div>

      <div
        aria-live="polite"
        className={`pointer-events-none fixed inset-x-0 bottom-5 z-40 flex justify-center px-4 transition-opacity duration-300 ${
          toast ? "opacity-100" : "opacity-0"
        }`}
      >
        {toast && (
          <div className="glass pointer-events-auto max-w-md rounded-xl px-4 py-3 text-sm text-mist-100 shadow-aurora">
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

// ------------------------------------------------------------------ subcomponents

function Chip({ children }: { children: ReactNode }) {
  return (
    <span className="glass-soft rounded-full px-3 py-1 text-[11px] font-medium text-mist-300">
      {children}
    </span>
  );
}

function CvSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6 border-t border-slate-200 pt-5 first-of-type:mt-0 first-of-type:border-t-0 first-of-type:pt-0">
      <h3 className="mb-2.5 text-[11px] font-bold uppercase tracking-[0.16em] text-slate-400">
        {title}
      </h3>
      {children}
    </section>
  );
}

function SidebarRow({ label, value }: { label: string; value?: string | null }) {
  if (!value) return null;
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-wide text-mist-600">{label}</dt>
      <dd className="mt-0.5 text-sm text-mist-300">{value}</dd>
    </div>
  );
}

function JobCard({
  vacancy,
  generating,
  applyCostLabel,
  onApply,
  index,
}: {
  vacancy: MatchedJobVacancy;
  generating: boolean;
  applyCostLabel: string;
  onApply: () => void;
  index: number;
}) {
  const skills = vacancy.required_skills?.slice(0, 4) ?? [];
  const extraSkills = Math.max(0, (vacancy.required_skills?.length ?? 0) - skills.length);

  return (
    <article
      className="rise glass shine hover-lift flex flex-col rounded-2xl p-5"
      style={{ animationDelay: `${Math.min(index, 6) * 70}ms` }}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate text-base font-bold text-mist-100">{vacancy.job_title}</h3>
          <p className="mt-0.5 truncate text-xs text-mist-500">
            {[vacancy.company_name, vacancy.location].filter(Boolean).join(" · ")}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-center">
          <FitRing value={vacancy.ats_fit_score} size={54} stroke={4} />
          <span className="mt-1 text-[9px] font-semibold uppercase tracking-wider text-mist-600">
            fit
          </span>
        </div>
      </div>

      {vacancy.salary_range && (
        <p className="mt-2 text-xs font-semibold text-positive">{vacancy.salary_range}</p>
      )}

      {vacancy.description_snippet && (
        <p className="mt-3 line-clamp-3 text-xs leading-relaxed text-mist-300">
          {vacancy.description_snippet}
        </p>
      )}

      {skills.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {skills.map((skill) => (
            <span
              key={skill}
              className="glass-soft rounded-md px-2 py-0.5 text-[10px] font-medium text-mist-300"
            >
              {skill}
            </span>
          ))}
          {extraSkills > 0 && (
            <span className="rounded-md px-2 py-0.5 text-[10px] text-mist-500">
              +{extraSkills} more
            </span>
          )}
        </div>
      )}

      <div className="mt-4 flex items-center justify-between gap-3 border-t hairline pt-3">
        {vacancy.source_url ? (
          <a
            href={vacancy.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-[11px] font-semibold text-mist-500 hover:text-cyan-300"
          >
            View posting ↗
          </a>
        ) : (
          <span className="text-[11px] text-mist-600">Discovered match</span>
        )}
        <button
          type="button"
          onClick={onApply}
          disabled={generating}
          className="aurora-cta px-4 py-2 text-xs"
        >
          {generating ? "Preparing…" : `Apply · ${applyCostLabel}`}
        </button>
      </div>
    </article>
  );
}

/** Circular gradient gauge used for profile strength and job fit scores. */
function FitRing({
  value,
  size = 54,
  stroke = 5,
  label,
}: {
  value: number;
  size?: number;
  stroke?: number;
  label?: string;
}) {
  const gradientId = useId();
  const pct = Math.min(100, Math.max(0, Number.isFinite(value) ? value : 0));
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const dash = (pct / 100) * circumference;

  return (
    <div className="flex flex-col items-center">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
          <defs>
            <linearGradient id={gradientId} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#6ee7b7" />
              <stop offset="55%" stopColor="#22d3ee" />
              <stop offset="100%" stopColor="#a5b4fc" />
            </linearGradient>
          </defs>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="rgba(255,255,255,0.10)"
            strokeWidth={stroke}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={`url(#${gradientId})`}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={`${dash} ${circumference}`}
            style={{ transition: "stroke-dasharray 600ms cubic-bezier(0.2,0.8,0.2,1)" }}
          />
        </svg>
        <span
          className="absolute inset-0 flex items-center justify-center font-extrabold text-mist-100"
          style={{ fontSize: size <= 60 ? 14 : 22 }}
        >
          {Math.round(pct)}%
        </span>
      </div>
      {label && (
        <span className="mt-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-mist-500">
          {label}
        </span>
      )}
    </div>
  );
}

function ProfileSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading profile">
      <div className="glass h-40 animate-pulse rounded-3xl" />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="h-[560px] animate-pulse rounded-3xl bg-white/10" />
        <div className="space-y-4">
          <div className="glass h-48 animate-pulse rounded-2xl" />
          <div className="glass h-56 animate-pulse rounded-2xl" />
        </div>
      </div>
    </div>
  );
}

function LockIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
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

function SparkIcon() {
  return (
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 3l1.7 4.9L18.6 9.6l-4.9 1.7L12 16.2l-1.7-4.9L5.4 9.6l4.9-1.7L12 3z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path d="M18.5 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8.8-2.2z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
    </svg>
  );
}

function PenIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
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
