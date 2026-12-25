// frontend/src/app/recruiter/page.tsx
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import PaymentModal from "@/components/PaymentModal";
import {
  api,
  CandidateStage,
  RecruiterCandidate,
  RecruiterJob,
  RecruiterJobDetail,
  RecruiterJobCreate,
  RecruiterJobStatus,
  RecruiterMe,
} from "@/lib/api";

const INPUT_CLASS =
  "w-full rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-xs text-white placeholder-mist-600 outline-none transition-colors focus:border-cyan-400/60 focus:ring-2 focus:ring-cyan-400/20";

const STAGES: { id: CandidateStage; label: string }[] = [
  { id: "new", label: "New" },
  { id: "shortlisted", label: "Shortlisted" },
  { id: "interview", label: "Interview" },
  { id: "offer", label: "Offer" },
  { id: "hired", label: "Hired" },
  { id: "rejected", label: "Rejected" },
];

const STAGE_TONE: Record<CandidateStage, string> = {
  new: "border-cyan-400/30 bg-cyan-400/10 text-cyan-200",
  shortlisted: "border-indigo-400/30 bg-indigo-400/10 text-indigo-200",
  interview: "border-amber-400/30 bg-amber-400/10 text-amber-200",
  offer: "border-fuchsia-400/30 bg-fuchsia-400/10 text-fuchsia-200",
  hired: "border-emerald-400/30 bg-emerald-400/10 text-emerald-200",
  rejected: "border-rose-400/30 bg-rose-400/10 text-rose-200",
};

const STATUS_TONE: Record<RecruiterJobStatus, string> = {
  draft: "border-white/15 bg-white/5 text-mist-300",
  open: "border-emerald-400/30 bg-emerald-400/10 text-emerald-200",
  paused: "border-amber-400/30 bg-amber-400/10 text-amber-200",
  closed: "border-white/15 bg-white/5 text-mist-400",
};

const UNLOCK_TIER = "tier_contact_1";

const EMPTY_JOB: RecruiterJobCreate = {
  title: "",
  location: "",
  work_mode: "onsite",
  employment_type: "full_time",
  seniority: "mid",
  salary_min_aed: null,
  salary_max_aed: null,
  description: "",
  requirements: [],
  status: "open",
};

export default function RecruiterWorkspacePage() {
  const router = useRouter();
  const [me, setMe] = useState<RecruiterMe | null>(null);
  const [contactCredits, setContactCredits] = useState<number | null>(null);
  const [jobs, setJobs] = useState<RecruiterJob[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [detail, setDetail] = useState<RecruiterJobDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");

  // Create-job form
  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [jobForm, setJobForm] = useState<RecruiterJobCreate>(EMPTY_JOB);
  const [requirementsText, setRequirementsText] = useState("");

  // Invite candidate
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviting, setInviting] = useState(false);

  // Stage + unlock actions
  const [stageUpdatingId, setStageUpdatingId] = useState<string | null>(null);
  const [unlockingId, setUnlockingId] = useState<string | null>(null);
  const [updatingStatusId, setUpdatingStatusId] = useState<string | null>(null);
  const [deletingJobId, setDeletingJobId] = useState<string | null>(null);
  const [pendingUnlockId, setPendingUnlockId] = useState<string | null>(null);
  const [showPayment, setShowPayment] = useState(false);
  const toastTimerRef = useRef<number | null>(null);

  const guardError = useCallback(
    (err: any): boolean => {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("credentials") || msg.includes("token expired") || msg.includes("401")) {
        api.clearToken();
        router.replace("/login?expired=true");
        return true;
      }
      return false;
    },
    [router]
  );

  const refreshMe = useCallback(async () => {
    const data = await api.getRecruiterMe();
    setMe(data);
  }, []);

  const loadJobs = useCallback(async () => {
    const list = await api.listRecruiterJobs();
    setJobs(list);
  }, []);

  const loadDetail = useCallback(async (jobId: string) => {
    setDetailLoading(true);
    try {
      const data = await api.getRecruiterJob(jobId);
      setDetail(data);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const flash = useCallback((message: string) => {
    setToast(message);
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setToast("");
      toastTimerRef.current = null;
    }, 3200);
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }
    let cancelled = false;
    async function bootstrap() {
      try {
        const params =
          typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
        const isPaymentSuccess = params?.get("payment") === "success";
        if (isPaymentSuccess) {
          router.replace("/recruiter");
        }

        const [meData, initialUser] = await Promise.all([
          api.getRecruiterMe(),
          api.getMe().catch(() => null),
        ]);
        if (cancelled) return;
        setMe(meData);
        let latestUser = initialUser;
        if (latestUser) setContactCredits(latestUser.contact_credits ?? latestUser.credits ?? 0);

        if (meData.has_profile) {
          try {
            setJobs(await api.listRecruiterJobs());
          } catch (err) {
            if (guardError(err)) return;
          }
        }

        if (isPaymentSuccess && typeof window !== "undefined") {
          flash("Payment pending verification.");
          const settled = await api.confirmPendingCheckout();
          if (cancelled) return;
          if (!settled) {
            setError("Payment unconfirmed. Check your wallet before retrying.");
            return;
          }
          let pendingUnlock: string | null = null;
          let pendingJob: string | null = null;
          try {
            pendingUnlock = sessionStorage.getItem("flexir_recruiter_pending_unlock");
            pendingJob = sessionStorage.getItem("flexir_recruiter_pending_job");
            sessionStorage.removeItem("flexir_recruiter_pending_unlock");
            sessionStorage.removeItem("flexir_recruiter_pending_job");
          } catch {
            /* ignore storage errors */
          }

          let creditsNow = latestUser?.contact_credits ?? latestUser?.credits ?? 0;
          for (let attempt = 0; attempt < 5 && creditsNow < 1 && !cancelled; attempt++) {
            await new Promise((r) => setTimeout(r, 900));
            const polledUser = await api.getMe().catch(() => null);
            if (polledUser) {
              latestUser = polledUser;
              creditsNow = polledUser.contact_credits ?? polledUser.credits ?? 0;
              if (!cancelled) setContactCredits(creditsNow);
            }
          }

          if (pendingJob && !cancelled) {
            setSelectedJobId(pendingJob);
            try {
              const jobDetail = await api.getRecruiterJob(pendingJob);
              if (!cancelled) setDetail(jobDetail);
            } catch (err) {
              if (guardError(err)) return;
            }
          }

          if (pendingUnlock && !cancelled) {
            setUnlockingId(pendingUnlock);
            try {
              const unlockRes = await api.unlockRecruiterCandidate(pendingUnlock);
              if (unlockRes.status === "unlocked" && !cancelled) {
                setDetail((prev) =>
                  prev
                    ? {
                        ...prev,
                        candidates: prev.candidates.map((c) =>
                          c.id === unlockRes.candidate.id ? unlockRes.candidate : c
                        ),
                      }
                    : prev
                );
                const refreshed = await api.getMe().catch(() => null);
                if (refreshed && !cancelled) {
                  setContactCredits(refreshed.contact_credits ?? refreshed.credits ?? 0);
                }
                flash("Payment confirmed and candidate contact unlocked.");
              } else if (!cancelled) {
                flash("Payment received. Click Unlock on the candidate once your credit updates.");
              }
            } catch (err) {
              if (!guardError(err) && !cancelled) {
                setError(err instanceof Error ? err.message : "Could not complete candidate unlock.");
              }
            } finally {
              if (!cancelled) setUnlockingId(null);
            }
          } else if (!cancelled) {
            flash("Payment confirmed. Contact credits updated.");
          }
        }
      } catch (err) {
        if (guardError(err)) return;
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not load your recruiter workspace.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    bootstrap();
    return () => {
      cancelled = true;
    };
  }, [router, guardError, flash]);

  const openJob = async (jobId: string) => {
    setSelectedJobId(jobId);
    setError("");
    try {
      await loadDetail(jobId);
    } catch (err) {
      if (guardError(err)) return;
      setError(err instanceof Error ? err.message : "Could not open this job posting.");
    }
  };

  const handleCreateJob = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (jobForm.title.trim().length < 2 || jobForm.description.trim().length < 10) {
      setError("Add a job title and a description of at least 10 characters.");
      return;
    }
    if (
      (jobForm.salary_min_aed != null && jobForm.salary_min_aed < 0) ||
      (jobForm.salary_max_aed != null && jobForm.salary_max_aed < 0)
    ) {
      setError("Salary values cannot be negative.");
      return;
    }
    if (
      jobForm.salary_min_aed != null &&
      jobForm.salary_max_aed != null &&
      jobForm.salary_min_aed > jobForm.salary_max_aed
    ) {
      setError("Minimum salary cannot exceed maximum salary.");
      return;
    }
    setCreating(true);
    try {
      const requirements = requirementsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await api.createRecruiterJob({
        ...jobForm,
        title: jobForm.title.trim(),
        description: jobForm.description.trim(),
        requirements,
      });
      setJobs((prev) => [created, ...prev]);
      setShowCreate(false);
      setJobForm(EMPTY_JOB);
      setRequirementsText("");
      flash("Job posting created.");
      await refreshMe();
      await openJob(created.id);
    } catch (err) {
      if (guardError(err)) return;
      setError(err instanceof Error ? err.message : "Could not create the job posting.");
    } finally {
      setCreating(false);
    }
  };

  const handleUpdateStatus = async (jobId: string, status: RecruiterJobStatus) => {
    setError("");
    setUpdatingStatusId(jobId);
    try {
      const updated = await api.updateRecruiterJob(jobId, { status });
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
      if (detail && detail.job.id === jobId) {
        setDetail({ ...detail, job: updated });
      }
      await refreshMe();
      flash("Job status updated.");
    } catch (err) {
      if (guardError(err)) return;
      setError(err instanceof Error ? err.message : "Could not update the job.");
    } finally {
      setUpdatingStatusId(null);
    }
  };

  const handleDeleteJob = async (jobId: string) => {
    if (!window.confirm("Delete this job posting and its pipeline? This cannot be undone.")) return;
    setError("");
    setDeletingJobId(jobId);
    try {
      await api.deleteRecruiterJob(jobId);
      setJobs((prev) => prev.filter((j) => j.id !== jobId));
      if (selectedJobId === jobId) {
        setSelectedJobId(null);
        setDetail(null);
      }
      await refreshMe();
      flash("Job posting deleted.");
    } catch (err) {
      if (guardError(err)) return;
      setError(err instanceof Error ? err.message : "Could not delete the job.");
    } finally {
      setDeletingJobId(null);
    }
  };

  const handleInvite = async (e: React.FormEvent, jobId: string) => {
    e.preventDefault();
    setError("");
    const email = inviteEmail.trim().toLowerCase();
    if (!email) return;
    setInviting(true);
    try {
      const candidate = await api.inviteRecruiterCandidate(jobId, { email });
      setDetail((prev) =>
        prev ? { ...prev, candidates: [candidate, ...prev.candidates] } : prev
      );
      setInviteEmail("");
      flash("Candidate added to the pipeline.");
      await refreshMe();
    } catch (err) {
      if (guardError(err)) return;
      setError(err instanceof Error ? err.message : "Could not add that candidate.");
    } finally {
      setInviting(false);
    }
  };

  const applyCandidate = (candidate: RecruiterCandidate) => {
    setDetail((prev) =>
      prev
        ? {
            ...prev,
            candidates: prev.candidates.map((c) => (c.id === candidate.id ? candidate : c)),
          }
        : prev
    );
  };

  const handleStageChange = async (linkId: string, stage: CandidateStage) => {
    setError("");
    setStageUpdatingId(linkId);
    try {
      const candidate = await api.updateRecruiterCandidateStage(linkId, { stage });
      applyCandidate(candidate);
      await refreshMe();
    } catch (err) {
      if (guardError(err)) return;
      setError(err instanceof Error ? err.message : "Could not move this candidate.");
    } finally {
      setStageUpdatingId(null);
    }
  };

  const handleUnlock = useCallback(
    async (linkId: string) => {
      setError("");
      setUnlockingId(linkId);
      try {
        const result = await api.unlockRecruiterCandidate(linkId);
        if (result.status === "unlocked") {
          applyCandidate(result.candidate);
          const refreshed = await api.getMe().catch(() => null);
          if (refreshed) setContactCredits(refreshed.contact_credits ?? refreshed.credits ?? 0);
          flash("Contact unlocked.");
        } else {
          setPendingUnlockId(linkId);
          setShowPayment(true);
        }
      } catch (err) {
        if (guardError(err)) return;
        setError(err instanceof Error ? err.message : "Could not unlock this candidate.");
      } finally {
        setUnlockingId(null);
      }
    },
    [guardError, flash]
  );

  const hasProfile = me?.has_profile ?? false;
  const stats = me?.stats;

  return (
    <main className="aurora-shell font-tech min-h-screen overflow-x-hidden pb-20 selection:bg-cyan-400/30 selection:text-white">
      <header className="sticky top-0 z-30 border-b hairline bg-[#05070d]/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Link href="/recruiter" aria-label="Recruiter workspace">
              <Logo size="sm" variant="light" />
            </Link>
            <span className="hidden items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-mist-300 md:inline-flex">
              <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-aurora-pulse" />
              Recruiter workspace
            </span>
          </div>
          <div className="flex items-center gap-2">
            {contactCredits !== null && (
              <span className="hidden items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] font-semibold text-mist-300 sm:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                {contactCredits} contact {contactCredits === 1 ? "credit" : "credits"}
              </span>
            )}
            {hasProfile && (
              <Link href="/recruiter/onboarding" className="aurora-ghost hidden !px-3.5 !py-2 text-xs sm:inline-flex">
                Company profile
              </Link>
            )}
            <Link href="/dashboard" className="aurora-ghost !px-3.5 !py-2 text-xs">
              Candidate view
            </Link>
          </div>
        </div>
        <div className="h-px w-full bg-gradient-to-r from-transparent via-cyan-400/40 to-transparent" />
      </header>

      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        {error && (
          <div className="mb-6 flex items-center justify-between rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            <span>{error}</span>
            <button type="button" onClick={() => setError("")} className="ml-3 font-bold text-rose-100">
              Close
            </button>
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center gap-2.5 py-24 text-xs font-semibold text-cyan-300">
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-cyan-400 border-t-transparent" />
            Loading your recruiter workspace...
          </div>
        ) : !hasProfile ? (
          <div className="glass mx-auto max-w-xl rounded-3xl p-8 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-400/10 px-3 py-1 text-[10px] font-bold uppercase tracking-[0.16em] text-cyan-200">
              Get started
            </span>
            <h1 className="mt-5 text-2xl font-black tracking-tight text-white">
              Hire GCC talent <span className="aurora-text">faster</span>
            </h1>
            <p className="mx-auto mt-3 max-w-md text-xs leading-relaxed text-mist-400">
              Create your company profile to post jobs and manage a candidate pipeline. Revealing a candidate&apos;s
              contact costs just 1 contact credit — pay only when you want to reach out.
            </p>
            <Link href="/recruiter/onboarding" className="aurora-cta mt-6 inline-flex text-xs shine">
              Set up company profile
            </Link>
          </div>
        ) : (
          <div className="space-y-8">
            {/* company + stats */}
            <section className="space-y-5">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-black tracking-tight text-white sm:text-3xl">
                    {me?.profile?.company_name}
                  </h1>
                  <p className="mt-1 text-xs text-mist-400">
                    {me?.profile?.location || "Location not set"}
                    {me?.profile?.industry ? ` • ${me.profile.industry}` : ""}
                    {me?.profile?.is_verified ? (
                      <span className="ml-2 text-emerald-300">• Verified employer</span>
                    ) : null}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Link href="/recruiter/onboarding" className="aurora-ghost !px-3.5 !py-2 text-xs">
                    Edit profile
                  </Link>
                  <button
                    type="button"
                    onClick={() => setShowCreate((v) => !v)}
                    className="aurora-cta !px-4 !py-2.5 text-xs"
                  >
                    {showCreate ? "Close" : "+ Post a job"}
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <StatCard label="Open jobs" value={stats?.open_jobs ?? 0} accent />
                <StatCard label="Total candidates" value={stats?.total_candidates ?? 0} />
                <StatCard label="New" value={stats?.new_candidates ?? 0} />
                <StatCard label="Hired" value={stats?.hired ?? 0} />
              </div>
            </section>

            {/* create job */}
            {showCreate && (
              <section className="glass rise rounded-3xl p-6">
                <h2 className="mb-5 text-sm font-bold text-white">Post a new job</h2>
                <form onSubmit={handleCreateJob} className="space-y-4">
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <Field label="Job title" required>
                      <input
                        className={INPUT_CLASS}
                        value={jobForm.title}
                        onChange={(e) => setJobForm({ ...jobForm, title: e.target.value })}
                        placeholder="Senior Backend Engineer"
                      />
                    </Field>
                    <Field label="Location">
                      <input
                        className={INPUT_CLASS}
                        value={jobForm.location || ""}
                        onChange={(e) => setJobForm({ ...jobForm, location: e.target.value })}
                        placeholder="Dubai, UAE"
                      />
                    </Field>
                    <Field label="Work mode">
                      <select
                        className={INPUT_CLASS}
                        value={jobForm.work_mode}
                        onChange={(e) => setJobForm({ ...jobForm, work_mode: e.target.value })}
                      >
                        <option value="onsite" className="bg-ink-900">Onsite</option>
                        <option value="hybrid" className="bg-ink-900">Hybrid</option>
                        <option value="remote" className="bg-ink-900">Remote</option>
                      </select>
                    </Field>
                    <Field label="Employment type">
                      <select
                        className={INPUT_CLASS}
                        value={jobForm.employment_type}
                        onChange={(e) => setJobForm({ ...jobForm, employment_type: e.target.value })}
                      >
                        <option value="full_time" className="bg-ink-900">Full-time</option>
                        <option value="part_time" className="bg-ink-900">Part-time</option>
                        <option value="contract" className="bg-ink-900">Contract</option>
                        <option value="internship" className="bg-ink-900">Internship</option>
                      </select>
                    </Field>
                    <Field label="Seniority">
                      <select
                        className={INPUT_CLASS}
                        value={jobForm.seniority}
                        onChange={(e) => setJobForm({ ...jobForm, seniority: e.target.value })}
                      >
                        <option value="intern" className="bg-ink-900">Intern</option>
                        <option value="junior" className="bg-ink-900">Junior</option>
                        <option value="mid" className="bg-ink-900">Mid</option>
                        <option value="senior" className="bg-ink-900">Senior</option>
                        <option value="lead" className="bg-ink-900">Lead</option>
                      </select>
                    </Field>
                    <Field label="Status">
                      <select
                        className={INPUT_CLASS}
                        value={jobForm.status}
                        onChange={(e) =>
                          setJobForm({ ...jobForm, status: e.target.value as RecruiterJobStatus })
                        }
                      >
                        <option value="open" className="bg-ink-900">Open</option>
                        <option value="draft" className="bg-ink-900">Draft</option>
                        <option value="paused" className="bg-ink-900">Paused</option>
                      </select>
                    </Field>
                    <Field label="Salary min (AED)">
                      <input
                        type="number"
                        className={INPUT_CLASS}
                        value={jobForm.salary_min_aed ?? ""}
                        onChange={(e) =>
                          setJobForm({
                            ...jobForm,
                            salary_min_aed: e.target.value ? Number(e.target.value) : null,
                          })
                        }
                        placeholder="12000"
                      />
                    </Field>
                    <Field label="Salary max (AED)">
                      <input
                        type="number"
                        className={INPUT_CLASS}
                        value={jobForm.salary_max_aed ?? ""}
                        onChange={(e) =>
                          setJobForm({
                            ...jobForm,
                            salary_max_aed: e.target.value ? Number(e.target.value) : null,
                          })
                        }
                        placeholder="20000"
                      />
                    </Field>
                  </div>
                  <Field label="Description" required>
                    <textarea
                      rows={4}
                      className={`${INPUT_CLASS} resize-none`}
                      value={jobForm.description}
                      onChange={(e) => setJobForm({ ...jobForm, description: e.target.value })}
                      placeholder="What the role involves, the team, and what success looks like."
                    />
                  </Field>
                  <Field label="Requirements (comma separated)">
                    <input
                      className={INPUT_CLASS}
                      value={requirementsText}
                      onChange={(e) => setRequirementsText(e.target.value)}
                      placeholder="Python, FastAPI, PostgreSQL, Docker"
                    />
                  </Field>
                  <div className="flex justify-end gap-2 border-t hairline pt-4">
                    <button type="button" onClick={() => setShowCreate(false)} className="aurora-ghost text-xs">
                      Cancel
                    </button>
                    <button type="submit" disabled={creating} className="aurora-cta text-xs shine">
                      {creating ? "Publishing..." : "Publish job"}
                    </button>
                  </div>
                </form>
              </section>
            )}

            {/* jobs + detail */}
            <section className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,320px)_1fr]">
              <div className="space-y-3">
                <h2 className="text-xs font-bold uppercase tracking-wider text-mist-400">
                  Your job postings ({jobs.length})
                </h2>
                {jobs.length === 0 ? (
                  <div className="glass-soft rounded-2xl p-5 text-center text-xs text-mist-400">
                    No job postings yet. Post your first role to start building a pipeline.
                  </div>
                ) : (
                  jobs.map((job) => (
                    <button
                      key={job.id}
                      type="button"
                      onClick={() => openJob(job.id)}
                      className={`block w-full rounded-2xl border p-4 text-left transition-all ${
                        selectedJobId === job.id
                          ? "border-cyan-400/50 bg-cyan-400/[0.07]"
                          : "border-white/10 bg-white/[0.03] hover:border-white/20"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-sm font-bold text-white">{job.title}</span>
                        <span
                          className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${STATUS_TONE[job.status]}`}
                        >
                          {job.status}
                        </span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-mist-400">
                        <span>{job.location || "Remote"}</span>
                        <span>•</span>
                        <span>{job.work_mode}</span>
                        <span>•</span>
                        <span className="text-cyan-300">{job.candidate_count} candidates</span>
                      </div>
                    </button>
                  ))
                )}
              </div>

              <div>
                {!selectedJobId ? (
                  <div className="glass-soft flex h-full min-h-[240px] items-center justify-center rounded-3xl p-8 text-center text-xs text-mist-400">
                    Select a job posting to view and manage its candidate pipeline.
                  </div>
                ) : detailLoading || !detail ? (
                  <div className="flex min-h-[240px] items-center justify-center gap-2.5 text-xs font-semibold text-cyan-300">
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-cyan-400 border-t-transparent" />
                    Loading pipeline...
                  </div>
                ) : (
                  <div className="space-y-5">
                    <div className="glass rounded-3xl p-6">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h2 className="text-lg font-black text-white">{detail.job.title}</h2>
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${STATUS_TONE[detail.job.status]}`}
                            >
                              {detail.job.status}
                            </span>
                          </div>
                          <p className="mt-1 text-xs text-mist-400">
                            {detail.job.company_name} • {detail.job.location || "Remote"} •{" "}
                            {detail.job.seniority} • {detail.job.employment_type.replace("_", " ")}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <select
                            aria-label="Job status"
                            disabled={updatingStatusId === detail.job.id || deletingJobId === detail.job.id}
                            className="rounded-lg border border-white/10 bg-black/40 px-2.5 py-1.5 text-xs text-white outline-none focus:border-cyan-400/60 disabled:opacity-50"
                            value={detail.job.status}
                            onChange={(e) =>
                              handleUpdateStatus(detail.job.id, e.target.value as RecruiterJobStatus)
                            }
                          >
                            <option value="open" className="bg-ink-900">Open</option>
                            <option value="draft" className="bg-ink-900">Draft</option>
                            <option value="paused" className="bg-ink-900">Paused</option>
                            <option value="closed" className="bg-ink-900">Closed</option>
                          </select>
                          <button
                            type="button"
                            disabled={deletingJobId === detail.job.id}
                            onClick={() => handleDeleteJob(detail.job.id)}
                            className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-xs font-bold text-rose-200 transition-colors hover:bg-rose-500/20 disabled:opacity-50"
                          >
                            {deletingJobId === detail.job.id ? "Deleting..." : "Delete"}
                          </button>
                        </div>
                      </div>
                      <p className="mt-3 whitespace-pre-line text-xs leading-relaxed text-mist-300">
                        {detail.job.description}
                      </p>
                      {detail.job.requirements.length > 0 && (
                        <div className="mt-3 flex flex-wrap gap-1.5">
                          {detail.job.requirements.map((req) => (
                            <span
                              key={req}
                              className="rounded-full border border-white/10 bg-white/5 px-2.5 py-0.5 text-[11px] font-semibold text-mist-300"
                            >
                              {req}
                            </span>
                          ))}
                        </div>
                      )}

                      <form
                        onSubmit={(e) => handleInvite(e, detail.job.id)}
                        className="mt-5 flex flex-col gap-2 border-t hairline pt-4 sm:flex-row"
                      >
                        <input
                          type="email"
                          className={INPUT_CLASS}
                          value={inviteEmail}
                          onChange={(e) => setInviteEmail(e.target.value)}
                          placeholder="Invite a FLEXIR candidate by email"
                        />
                        <button
                          type="submit"
                          disabled={inviting || !inviteEmail.trim()}
                          className="aurora-ghost whitespace-nowrap text-xs"
                        >
                          {inviting ? "Adding..." : "Add to pipeline"}
                        </button>
                      </form>
                    </div>

                    {/* pipeline */}
                    <div className="space-y-3">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-mist-400">
                        Pipeline ({detail.candidates.length})
                      </h3>
                      {detail.candidates.length === 0 ? (
                        <div className="glass-soft rounded-2xl p-5 text-center text-xs text-mist-400">
                          No candidates yet. Invite someone by email or wait for applications.
                        </div>
                      ) : (
                        detail.candidates.map((cand) => (
                          <CandidateRow
                            key={cand.id}
                            candidate={cand}
                            stageUpdating={stageUpdatingId === cand.id}
                            unlocking={unlockingId === cand.id}
                            onStageChange={handleStageChange}
                            onUnlock={handleUnlock}
                          />
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>
            </section>
          </div>
        )}
      </div>

      {toast && (
        <div className="fixed bottom-6 left-1/2 z-50 -translate-x-1/2 rounded-xl border border-emerald-400/40 bg-emerald-500/15 px-4 py-2.5 text-xs font-semibold text-emerald-100 backdrop-blur-md">
          {toast}
        </div>
      )}

      <PaymentModal
        isOpen={showPayment}
        onClose={() => setShowPayment(false)}
        defaultTier={UNLOCK_TIER}
        allowedTiers={[UNLOCK_TIER]}
        returnPath="/recruiter"
        title="Unlock candidate contact"
        onPaymentStart={() => {
          try {
            if (pendingUnlockId) {
              sessionStorage.setItem("flexir_recruiter_pending_unlock", pendingUnlockId);
            }
            if (selectedJobId) {
              sessionStorage.setItem("flexir_recruiter_pending_job", selectedJobId);
            }
          } catch {
            /* ignore storage errors */
          }
        }}
      />
    </main>
  );
}

function CandidateRow({
  candidate,
  stageUpdating,
  unlocking,
  onStageChange,
  onUnlock,
}: {
  candidate: RecruiterCandidate;
  stageUpdating: boolean;
  unlocking: boolean;
  onStageChange: (linkId: string, stage: CandidateStage) => void;
  onUnlock: (linkId: string) => void;
}) {
  const contact = candidate.contact;
  const displayName =
    contact?.full_name || (candidate.contact_locked ? "Candidate" : "FLEXIR candidate");

  return (
    <article className="glass-soft rounded-2xl p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="text-sm font-bold text-white">{displayName}</h4>
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${STAGE_TONE[candidate.stage]}`}
            >
              {candidate.stage}
            </span>
            <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-[10px] font-semibold text-mist-400">
              {candidate.source}
            </span>
          </div>
          {contact?.headline || contact?.target_job_title ? (
            <p className="mt-1 text-xs text-mist-400">
              {contact?.headline || contact?.target_job_title}
            </p>
          ) : (
            <p className="mt-1 text-xs text-mist-500">
              Contact details are locked until you unlock this candidate.
            </p>
          )}
        </div>

        <div className="flex items-center gap-2">
          <div className="flex flex-col items-center rounded-xl border border-white/10 bg-black/30 px-3 py-1.5">
            <span className="text-sm font-black text-cyan-300">{candidate.match_score}%</span>
            <span className="text-[9px] font-semibold uppercase tracking-wide text-mist-500">match</span>
          </div>
          <select
            className="rounded-lg border border-white/10 bg-black/40 px-2.5 py-1.5 text-xs text-white outline-none focus:border-cyan-400/60 disabled:opacity-50"
            value={candidate.stage}
            disabled={stageUpdating}
            onChange={(e) => onStageChange(candidate.id, e.target.value as CandidateStage)}
          >
            {STAGES.map((s) => (
              <option key={s.id} value={s.id} className="bg-ink-900">
                {s.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {candidate.contact_locked || !contact ? (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/10 bg-black/25 px-4 py-3">
          <div className="flex items-center gap-2 text-xs text-mist-400">
            <LockIcon />
            <span>Reveal name, email, phone &amp; LinkedIn</span>
          </div>
          <button
            type="button"
            onClick={() => onUnlock(candidate.id)}
            disabled={unlocking}
            className="aurora-cta !px-4 !py-2 text-xs"
          >
            {unlocking ? "Unlocking..." : "Unlock · 1 credit"}
          </button>
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-2 rounded-xl border border-emerald-400/20 bg-emerald-400/[0.05] p-4 sm:grid-cols-2">
          <ContactLine label="Email" value={contact.email} href={contact.email ? `mailto:${contact.email}` : undefined} />
          <ContactLine label="Phone" value={contact.phone} href={contact.phone ? `tel:${contact.phone}` : undefined} />
          <ContactLine
            label="LinkedIn"
            value={contact.linkedin_url}
            href={
              contact.linkedin_url
                ? /^https?:\/\//i.test(contact.linkedin_url)
                  ? contact.linkedin_url
                  : `https://${contact.linkedin_url}`
                : undefined
            }
          />
          <ContactLine label="Location" value={contact.location} />
          {contact.skills.length > 0 && (
            <div className="sm:col-span-2">
              <span className="text-[10px] font-bold uppercase tracking-wide text-mist-500">Skills</span>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {contact.skills.map((skill) => (
                  <span
                    key={skill}
                    className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-[11px] font-semibold text-mist-300"
                  >
                    {skill}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

function ContactLine({
  label,
  value,
  href,
}: {
  label: string;
  value?: string | null;
  href?: string;
}) {
  return (
    <div className="min-w-0">
      <span className="block text-[10px] font-bold uppercase tracking-wide text-mist-500">{label}</span>
      {value ? (
        href ? (
          <a
            href={href}
            target="_blank"
            rel="noreferrer"
            className="block truncate text-xs font-semibold text-cyan-300 transition-colors hover:text-cyan-200"
          >
            {value}
          </a>
        ) : (
          <span className="block truncate text-xs font-semibold text-mist-100">{value}</span>
        )
      ) : (
        <span className="block text-xs text-mist-600">Not provided</span>
      )}
    </div>
  );
}

function StatCard({ label, value, accent }: { label: string; value: number; accent?: boolean }) {
  return (
    <div className="glass-soft rounded-2xl px-4 py-3.5">
      <div className={`text-xl font-black ${accent ? "text-cyan-300" : "text-white"}`}>{value}</div>
      <div className="mt-0.5 text-[11px] font-semibold uppercase tracking-wide text-mist-500">{label}</div>
    </div>
  );
}

function Field({
  label,
  required,
  children,
}: {
  label: string;
  required?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label className="block text-[11px] font-bold uppercase tracking-wide text-mist-400">
        {label}
        {required && <span className="ml-1 text-cyan-300">*</span>}
      </label>
      {children}
    </div>
  );
}

function LockIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="4" y="10" width="16" height="10" rx="2" stroke="currentColor" strokeWidth="1.8" />
      <path d="M8 10V7a4 4 0 018 0v3" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}
