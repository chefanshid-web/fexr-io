// frontend/src/app/dashboard/page.tsx
"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "motion/react";
import SimulationChat from "@/components/SimulationChat";
import PaymentModal from "@/components/PaymentModal";
import SupportModal from "@/components/SupportModal";
import AppNavbar from "@/components/AppNavbar";
import JourneyStepper from "@/components/JourneyStepper";
import { TACTILE_SPRING } from "@/components/motion/MotionSystem";
import {
  api,
  ApiStructuredError,
  ApplicationDetail,
  DiscoveryGenerateResponse,
  HunterJob,
  JobApplication,
  ManagerPreviewResponse,
  ManagerUnlockResponse,
  UserResponse,
  UserReviewItem,
} from "@/lib/api";

type MainTab = "analyze" | "community" | "analytics";

const GENERATION_PROGRESS_STEPS = [
  "Scanning UAE job keywords...",
  "Writing your watermark-free CV & Cover Letter...",
  "Preparing your Interview Pack & Gmail delivery...",
];

const POPULAR_UAE_ROLES = [
  "Sales Executive",
  "Customer Service",
  "Hospitality / Barista",
  "Accountant",
  "Operations Coordinator",
];

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserResponse | null>(null);
  const [applications, setApplications] = useState<JobApplication[]>([]);
  const [selectedApp, setSelectedApp] = useState<ApplicationDetail | null>(null);
  const [activeAssetTab, setActiveAssetTab] = useState<string>("cv");
  const [mainTab, setMainTab] = useState<MainTab>("analyze");

  const [copied, setCopied] = useState(false);
  const [copiedDraft, setCopiedDraft] = useState<string | null>(null);
  const [markingOutreach, setMarkingOutreach] = useState(false);
  const [outreachToast, setOutreachToast] = useState<string | null>(null);
  const [emailingPackage, setEmailingPackage] = useState(false);
  const [emailedSuccess, setEmailedSuccess] = useState(false);
  const [emailToast, setEmailToast] = useState<string | null>(null);
  const [refundToast, setRefundToast] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState<string | null>(null);
  const [downloadingDocx, setDownloadingDocx] = useState<string | null>(null);

  const handleDownloadPdf = async (appId: string, assetType: string) => {
    setDownloadingPdf(assetType);
    setError("");
    try {
      await api.downloadAssetPdf(appId, assetType, `${assetType}.pdf`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to download PDF.");
    } finally {
      setDownloadingPdf(null);
    }
  };

  const handleDownloadDocx = async (appId: string, assetType: "cv" | "cover_letter") => {
    setDownloadingDocx(`${appId}:${assetType}`);
    setError("");
    try {
      await api.downloadAssetDocx(appId, assetType, `${assetType}.docx`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to download DOCX.");
    } finally {
      setDownloadingDocx(null);
    }
  };

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [profileGateNotice, setProfileGateNotice] = useState<{
    message: string;
    redirectTo: string;
    suggestedSkills?: string[];
  } | null>(null);
  const [walletPulsing, setWalletPulsing] = useState(false);

  // Line Manager Finder & Unlock
  const [previewingManager, setPreviewingManager] = useState(false);
  const [managerPreview, setManagerPreview] = useState<ManagerPreviewResponse | null>(null);
  const [unlockingManager, setUnlockingManager] = useState(false);
  const [managerUnlocked, setManagerUnlocked] = useState<ManagerUnlockResponse | null>(null);
  const [draftedMessage, setDraftedMessage] = useState<string | null>(null);
  const [copiedLinkedIn, setCopiedLinkedIn] = useState(false);
  const [copiedEmail, setCopiedEmail] = useState(false);
  const [copiedIntro, setCopiedIntro] = useState(false);

  // Modals
  const [showPaymentModal, setShowPaymentModal] = useState(false);
  const [paymentModalTier, setPaymentModalTier] = useState<string>("tier_single_unlock_10");
  const [showSupportModal, setShowSupportModal] = useState(false);

  // Job Form state
  // Hunter Bot (Bot 6) Job Search
  const [targetJobTitle, setTargetJobTitle] = useState("");
  const [proxyCandidate, setProxyCandidate] = useState<{
    candidate_override: import("@/lib/api").CandidateOverridePayload;
    delivery_email?: string;
  } | null>(null);
  const [linkedInSearchId, setLinkedInSearchId] = useState("");
  const [targetCompanyFilter, setTargetCompanyFilter] = useState("");
  const [targetCountry, setTargetCountry] = useState("ae");
  const [sourceTypeFilter, setSourceTypeFilter] = useState<"all" | "direct_careers" | "hiring_posts" | "gulf_boards">("all");
  const [workModeFilter, setWorkModeFilter] = useState<"all" | "onsite" | "remote_hybrid">("all");
  const [hunterJobs, setHunterJobs] = useState<HunterJob[]>([]);
  const [searchingJobs, setSearchingJobs] = useState(false);
  const [generatingJobId, setGeneratingJobId] = useState<string | null>(null);
  const [unlockedHunterApps, setUnlockedHunterApps] = useState<Record<string, DiscoveryGenerateResponse>>({});
  const [docLanguage, setDocLanguage] = useState<"en" | "ar" | "bilingual">("en");
  const [copiedReferral, setCopiedReferral] = useState(false);
  const refLink: string =
    user?.referral_code && typeof window !== "undefined"
      ? `${window.location.origin}/match?ref=${user.referral_code}`
      : "/match";
  const [updatingStatusId, setUpdatingStatusId] = useState<string | null>(null);
  const [revisingAppId, setRevisingAppId] = useState<string | null>(null);
  const [genProgressIdx, setGenProgressIdx] = useState(0);
  const [packPreviewTarget, setPackPreviewTarget] = useState<{
    job: HunterJob;
    cardIndex?: number;
  } | null>(null);
  const [packSearchQuery, setPackSearchQuery] = useState("");
  const [packDateFilter, setPackDateFilter] = useState<"all" | "7d" | "30d">("all");
  const [profileSummary, setProfileSummary] = useState<import("@/lib/api").ProfileResponse | null>(null);
  const [showWeeklyPlan, setShowWeeklyPlan] = useState(true);
  const [confirmedGapSkills, setConfirmedGapSkills] = useState<string[]>([]);
  const [cvVisaLabel, setCvVisaLabel] = useState("");
  const [cvAvailability, setCvAvailability] = useState("");
  const [cvLanguages, setCvLanguages] = useState("");
  const [reviews, setReviews] = useState<UserReviewItem[]>([]);
  const [loadingReviews, setLoadingReviews] = useState(false);
  const [reviewDisplayName, setReviewDisplayName] = useState("");
  const [reviewTargetRole, setReviewTargetRole] = useState("");
  const [reviewCity, setReviewCity] = useState("Dubai");
  const [reviewRating, setReviewRating] = useState(5);
  const [reviewComment, setReviewComment] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);
  const [reviewFeedback, setReviewFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [expandedReviews, setExpandedReviews] = useState<Record<string, boolean>>({});
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});
  const [submittingReplyId, setSubmittingReplyId] = useState<string | null>(null);

  const handleCreateReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewComment.trim() || reviewComment.trim().length < 10) {
      setReviewFeedback({ type: "error", text: "Please enter at least 10 characters for your review." });
      return;
    }
    setSubmittingReview(true);
    setReviewFeedback(null);
    try {
      const created = await api.createCommunityReview({
        display_name: reviewDisplayName.trim() || undefined,
        target_role: reviewTargetRole.trim() || profileSummary?.target_job_title || "GCC Professional",
        city: reviewCity.trim() || "Dubai",
        rating: reviewRating,
        comment_text: reviewComment.trim(),
      });
      setReviews((prev) => [created, ...prev]);
      setExpandedReviews((prev) => ({ ...prev, [created.id]: true }));
      setReviewComment("");
      setReviewRating(5);
      setReviewFeedback({ type: "success", text: "Your verified review is now live on the Community Board." });
    } catch (err) {
      setReviewFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Could not submit review.",
      });
    } finally {
      setSubmittingReview(false);
    }
  };

  const handleCreateReviewReply = async (e: React.FormEvent, reviewId: string) => {
    e.preventDefault();
    const draft = (replyDrafts[reviewId] || "").trim();
    if (draft.length < 2) return;
    setSubmittingReplyId(reviewId);
    try {
      const createdComment = await api.createReviewComment(reviewId, {
        display_name: reviewDisplayName.trim() || undefined,
        comment_text: draft,
      });
      setReviews((prev) =>
        prev.map((rev) =>
          rev.id === reviewId
            ? { ...rev, comments: [...(rev.comments || []), createdComment] }
            : rev
        )
      );
      setReplyDrafts((prev) => ({ ...prev, [reviewId]: "" }));
      setExpandedReviews((prev) => ({ ...prev, [reviewId]: true }));
    } catch (err) {
      setReviewFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Could not post reply.",
      });
    } finally {
      setSubmittingReplyId(null);
    }
  };

  const extractMissingJdKeywords = (
    jd: string,
    title: string,
    userSkills: string[]
  ): string[] => {
    const corpus = `${title || ""} ${jd || ""}`.toLowerCase();
    const existing = new Set((userSkills || []).map((s) => s.trim().toLowerCase()));
    const catalog = [
      "Stakeholder Management",
      "Agile / Scrum",
      "SQL",
      "Python",
      "TypeScript",
      "Project Management",
      "Budgeting & P&L",
      "KPI Reporting",
      "GCC Compliance",
      "Power BI",
      "Cloud Architecture",
      "Cross-Functional Leadership",
      "Contract Negotiation",
      "Data Analysis",
      "ERP / SAP",
      "CRM",
    ];
    const missing: string[] = [];
    for (const kw of catalog) {
      const token = kw.split("/")[0].trim().toLowerCase();
      if (corpus.includes(token) && !Array.from(existing).some((s) => s.includes(token))) {
        missing.push(kw);
      }
      if (missing.length >= 3) break;
    }
    if (missing.length === 0) {
      for (const kw of ["KPI Reporting", "Stakeholder Management", "Cross-Functional Leadership"]) {
        if (!Array.from(existing).some((s) => s.includes(kw.toLowerCase()))) {
          missing.push(kw);
        }
        if (missing.length >= 3) break;
      }
    }
    return missing.slice(0, 3);
  };

  const [jdText, setJdText] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [company, setCompany] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [preparingId, setPreparingId] = useState<string | null>(null);

  const [appliedJobToast, setAppliedJobToast] = useState<string | null>(null);
  const [candidateName, setCandidateName] = useState<string>("");
  const [pendingPacksScroll, setPendingPacksScroll] = useState(false);
  const pollErrorCountRef = useRef(0);

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        setLoadingReviews(true);
        const [me, apps, profileRes, reviewList] = await Promise.all([
          api.getMe(),
          api.listApplications(),
          api.getProfile().catch(() => null),
          api.listCommunityReviews(0, 25).catch(() => [] as UserReviewItem[]),
        ]);
        setUser(me);
        setApplications(apps);
        setReviews(reviewList);
        setLoadingReviews(false);
        const profileFullName = [profileRes?.first_name, profileRes?.last_name]
          .filter(Boolean)
          .join(" ")
          .trim();
        if (profileFullName) {
          setCandidateName(profileFullName);
          setReviewDisplayName((prev) => prev || profileFullName);
        }
        if (profileRes) {
          setProfileSummary(profileRes);
          if (profileRes.target_job_title) setReviewTargetRole((prev) => prev || profileRes.target_job_title || "");
        }
        const preferredRole = profileRes?.target_job_title?.trim() || profileRes?.target_industry?.trim() || "";
        const savedLinkedIn = profileRes?.linkedin_url?.trim() || "";
        const savedCountry = (profileRes?.target_country || "ae").trim().toLowerCase();
        let initialQuery = preferredRole;
        let initialLinkedIn = savedLinkedIn;
        let initialCompany = "";

        if (typeof window !== "undefined") {
          const rawProxy = sessionStorage.getItem("flexir_proxy_candidate");
          const rawMatchHandoff = sessionStorage.getItem("flexir_match_handoff");
          const meIsAdmin = Boolean(me.is_admin || me.is_super_admin || me.role === "admin");
          if (rawProxy && meIsAdmin) {
            try {
              const parsedProxy = JSON.parse(rawProxy);
              if (parsedProxy?.candidate_override?.target_job_title) {
                setProxyCandidate(parsedProxy);
                initialQuery = parsedProxy.candidate_override.target_job_title;
                initialLinkedIn = parsedProxy.candidate_override.linkedin_url || "";
              }
            } catch {
              sessionStorage.removeItem("flexir_proxy_candidate");
            }
          } else if (rawMatchHandoff) {
            sessionStorage.removeItem("flexir_match_handoff");
            try {
              const handoff = JSON.parse(rawMatchHandoff) as {
                candidate_name?: string;
                target_job_title?: string;
                linkedin_url?: string;
                company_name?: string;
              };
              if (handoff.target_job_title?.trim()) initialQuery = handoff.target_job_title.trim();
              if (handoff.linkedin_url?.trim() && !initialLinkedIn) initialLinkedIn = handoff.linkedin_url.trim();
              if (handoff.company_name?.trim()) initialCompany = handoff.company_name.trim();
              if (handoff.candidate_name?.trim()) setCandidateName((prev) => prev || handoff.candidate_name!.trim());
            } catch {
              /* ignore invalid handoff */
            }
          }
        }

        setTargetJobTitle(initialQuery);
        setTargetCountry(savedCountry);
        if (initialLinkedIn) setLinkedInSearchId(initialLinkedIn);
        if (initialCompany) setTargetCompanyFilter(initialCompany);
        api.searchJobs(
          initialQuery,
          savedCountry,
          initialLinkedIn || undefined,
          initialCompany || undefined,
          "all",
          "all"
        )
          .then((jobs) => setHunterJobs(jobs))
          .catch((err) => {
            console.warn("Hunter jobs load error:", err);
            setError(
              err instanceof Error
                ? err.message
                : "Failed to load live job matches. Try searching again."
            );
          });
      } catch (err: any) {
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.includes("credentials") || msg.includes("token expired") || msg.includes("401")) {
          api.clearToken();
          router.replace("/login?expired=true");
          return;
        }
        setError(msg || "Failed to load dashboard data.");
      } finally {
        setLoading(false);
      }
    }

    loadData();
  }, [router]);

  // Handle checkout return query parameters (?payment=success | cancelled | mock)
  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const paymentState = params.get("payment");
    const mockPayment = params.get("mock_payment");
    const mockTap = params.get("mock_tap");
    const mockPaddle = params.get("mock_paddle");
    const mockDodo = params.get("mock_dodo");

    if (paymentState === "success") {
      const id = params.get("tx") || sessionStorage.getItem("pendingCheckout");
      setAppliedJobToast("Payment pending verification. Credits will update after settlement.");
      if (!id) return;
      let stopped = false;
      let timer: ReturnType<typeof setTimeout>;
      const verify = async (remaining: number) => {
        const result = await api.paymentStatus(id).catch(() => null);
        if (stopped) return;
        if (result?.settled) {
          sessionStorage.removeItem("pendingCheckout");
          window.history.replaceState({}, "", "/dashboard");
          setAppliedJobToast("Payment confirmed.");
          api.getMe().then(setUser).catch(() => {});
          api.listApplications().then(setApplications).catch(() => {});
        } else if (remaining > 0) {
          timer = setTimeout(() => verify(remaining - 1), 2500);
        } else {
          setAppliedJobToast("Payment unconfirmed. Check your wallet before retrying.");
        }
      };
      void verify(12);
      return () => {
        stopped = true;
        clearTimeout(timer);
      };
    }

    if (paymentState === "cancelled") {
      setError("Checkout was cancelled. No charges were made.");
      window.history.replaceState({}, "", "/dashboard");
      return;
    }

    if (mockPayment || mockTap || mockPaddle || mockDodo) {
      setAppliedJobToast(
        "Sandbox checkout link triggered (live Dodo/Stripe/Tap keys are not yet active on the backend)."
      );
      window.history.replaceState({}, "", "/dashboard");
    }

    if (params.get("tab") === "packs") {
      setMainTab("analyze");
      setPendingPacksScroll(true);
      window.history.replaceState({}, "", "/dashboard");
    }
  }, []);

  useEffect(() => {
    if (loading || !pendingPacksScroll) return;
    setPendingPacksScroll(false);
    const el = document.getElementById("my-packs-section");
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [loading, pendingPacksScroll]);

  useEffect(() => {
    if ((!selectedApp && !packPreviewTarget) || showPaymentModal || showSupportModal) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (packPreviewTarget) {
          setPackPreviewTarget(null);
        } else if (selectedApp) {
          setSelectedApp(null);
        }
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [selectedApp, packPreviewTarget, showPaymentModal, showSupportModal]);

  // Polling for asset preparation & analysis
  useEffect(() => {
    const hasPendingApp = applications.some(
      (a) => a.status === "preparing" || a.status === "analyzing"
    );
    const hasPendingSelected =
      selectedApp && (selectedApp.status === "preparing" || selectedApp.status === "analyzing");

    if (!hasPendingApp && !hasPendingSelected) return;

    const interval = setInterval(async () => {
      try {
        const updated = await api.listApplications();
        setApplications(updated);

        if (selectedApp && (selectedApp.status === "preparing" || selectedApp.status === "analyzing")) {
          const refreshed = await api.getApplicationDetail(selectedApp.id);
          setSelectedApp(refreshed);
        }
        pollErrorCountRef.current = 0;
      } catch {
        pollErrorCountRef.current += 1;
        if (pollErrorCountRef.current === 3) {
          setAppliedJobToast(
            "Live status updates are failing due to a network error. Refresh the page if your pack looks stuck."
          );
        }
      }
    }, 3000);

    return () => clearInterval(interval);
  }, [applications, selectedApp]);

  const executeJobSearch = async (
    queryOverride?: string,
    nextSourceType: "all" | "direct_careers" | "hiring_posts" | "gulf_boards" = sourceTypeFilter,
    nextWorkMode: "all" | "onsite" | "remote_hybrid" = workModeFilter
  ) => {
    setError("");
    setSearchingJobs(true);
    try {
      const q = (queryOverride !== undefined ? queryOverride : targetJobTitle).trim();
      const results = await api.searchJobs(
        q,
        targetCountry,
        linkedInSearchId.trim() || undefined,
        targetCompanyFilter.trim() || undefined,
        nextSourceType,
        nextWorkMode
      );
      setHunterJobs(results);
    } catch (err: any) {
      setError(err instanceof Error ? err.message : "Failed to search jobs.");
    } finally {
      setSearchingJobs(false);
    }
  };

  const handleSearchJobs = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    await executeJobSearch();
  };

  const runQuickJobSearch = async (presetRole: string) => {
    setTargetJobTitle(presetRole);
    await executeJobSearch(presetRole, sourceTypeFilter, workModeFilter);
  };

  useEffect(() => {
    if (!generatingJobId) {
      setGenProgressIdx(0);
      return;
    }
    const timer = setInterval(() => {
      setGenProgressIdx((prev) => (prev + 1) % GENERATION_PROGRESS_STEPS.length);
    }, 2400);
    return () => clearInterval(timer);
  }, [generatingJobId]);

  const handleGenerateApplication = async (job: HunterJob, cardIndex?: number) => {
    setError("");
    setProfileGateNotice(null);
    const isFirstFree = !isAdmin && (user?.free_unlocks_used ?? 0) === 0;
    if (!isAdmin && !hasSub && !isFirstFree && vacancyCreditsLeft < 10) {
      setPaymentModalTier("tier_single_unlock_10");
      setShowPaymentModal(true);
      setError("Your 1st free application has been used. Unlock this package for 10 AED (+ 1.50 AED fee) or top up your wallet.");
      return;
    }

    const jobKey = `${job.company_name}-${job.job_title}-${cardIndex ?? 0}`;
    setGeneratingJobId(jobKey);

    try {
      const res = await api.generateApplicationFromDiscovery({
        job_title: job.job_title,
        company_name: job.company_name,
        job_description: job.job_description || "",
        source_url: job.job_url || job.apply_url || null,
        publisher: job.publisher || null,
        location: job.location || null,
        add_manager: Boolean(proxyCandidate && isAdmin),
        language: docLanguage,
        delivery_email: proxyCandidate?.delivery_email || null,
        candidate_override: isAdmin && proxyCandidate ? proxyCandidate.candidate_override : null,
        cv_visa_label: cvVisaLabel.trim() || null,
        cv_availability: cvAvailability.trim() || null,
        cv_languages: cvLanguages.trim() || null,
        confirmed_skills: confirmedGapSkills,
      });
      setConfirmedGapSkills([]);

      if (res.payment_required) {
        setPaymentModalTier("tier_single_unlock_10");
        setShowPaymentModal(true);
        setError(res.message || "Unlock payment required (10 AED + 1.50 AED gateway fee).");
        return;
      }

      setUnlockedHunterApps((prev) => ({
        ...prev,
        [jobKey]: res,
      }));

      setAppliedJobToast(
        res.message ||
          `Tailored application package ready for ${job.job_title} at ${job.company_name}! Your ATS CV, STAR Cover Letter, and Prep Pack have been generated and emailed.`
      );
      setTimeout(() => setAppliedJobToast(null), 9000);

      const [updatedApps, me] = await Promise.all([
        api.listApplications().catch(() => null),
        api.getMe().catch(() => null),
      ]);
      if (updatedApps) setApplications(updatedApps);
      if (me) setUser(me);
      triggerWalletPulse();
    } catch (err: any) {
      const structuredErr = err instanceof ApiStructuredError ? err : null;
      const errRecord = err && typeof err === "object" ? (err as Record<string, unknown>) : null;
      const errCode =
        structuredErr?.code ?? (typeof errRecord?.code === "string" ? errRecord.code : undefined);
      const errRedirectTo =
        structuredErr?.redirectTo ??
        (typeof errRecord?.redirectTo === "string"
          ? errRecord.redirectTo
          : typeof errRecord?.redirect_to === "string"
            ? errRecord.redirect_to
            : undefined);
      const errSuggestedSkills =
        structuredErr?.suggestedSkills ??
        (Array.isArray(errRecord?.suggestedSkills)
          ? errRecord.suggestedSkills.filter((s): s is string => typeof s === "string")
          : Array.isArray(errRecord?.suggested_skills)
            ? errRecord.suggested_skills.filter((s): s is string => typeof s === "string")
            : undefined);

      let msg = "Failed to generate application package. Please try again.";
      if (err instanceof Error) msg = err.message;
      else if (typeof err === "string") msg = err;
      else if (errRecord) {
        msg =
          (typeof errRecord.message === "string" && errRecord.message) ||
          (typeof errRecord.detail === "string" && errRecord.detail) ||
          JSON.stringify(err);
      }

      if (errCode === "profile_required" || errRedirectTo) {
        setProfileGateNotice({
          message:
            msg ||
            "Please complete and verify your career profile before generating a tailored CV or application pack.",
          redirectTo: errRedirectTo || "/onboarding",
          suggestedSkills:
            errSuggestedSkills && errSuggestedSkills.length > 0 ? errSuggestedSkills : undefined,
        });
        return;
      }

      setError(msg);
    } finally {
      setGeneratingJobId(null);
    }
  };

  const handleReviseApplication = async (appId: string) => {
    setRevisingAppId(appId);
    setError("");
    try {
      const res = await api.reviseApplication(appId, docLanguage);
      setAppliedJobToast(
        res.message || "30-day revision complete! Your updated white-label application bundle has been emailed."
      );
      setTimeout(() => setAppliedJobToast(null), 9000);
      const [updatedApps, me] = await Promise.all([
        api.listApplications().catch(() => null),
        api.getMe().catch(() => null),
      ]);
      if (updatedApps) setApplications(updatedApps);
      if (me) setUser(me);
      triggerWalletPulse();
    } catch (err: any) {
      const msg = err instanceof Error ? err.message : String(err);
      if (
        msg.toLowerCase().includes("402") ||
        msg.toLowerCase().includes("10 credits") ||
        msg.toLowerCase().includes("top up")
      ) {
        setPaymentModalTier("tier_single_unlock_10");
        setShowPaymentModal(true);
      }
      setError(msg || "Failed to revise application package.");
    } finally {
      setRevisingAppId(null);
    }
  };

  const handleUpdatePipelineStatus = async (
    appId: string,
    nextStatus: "unlocked" | "applied" | "followup_sent" | "interview" | "offer"
  ) => {
    setUpdatingStatusId(appId);
    setError("");
    try {
      const updated = await api.updateApplicationStatus(appId, nextStatus);
      setApplications((prev) =>
        prev.map((a) =>
          a.id === appId
            ? {
                ...a,
                application_status: updated.application_status,
                applied_at: updated.applied_at,
                followup_due: updated.followup_due,
                status: updated.status,
              }
            : a
        )
      );
      if (selectedApp?.id === appId) {
        setSelectedApp((prev) =>
          prev
            ? {
                ...prev,
                application_status: updated.application_status,
                applied_at: updated.applied_at,
                followup_due: updated.followup_due,
              }
            : prev
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update application status.");
    } finally {
      setUpdatingStatusId(null);
    }
  };

  const isAppFollowupDue = (app?: JobApplication | null): boolean => {
    if (!app) return false;
    if (app.followup_due) return true;
    if ((app.application_status || "unlocked") !== "applied" || !app.applied_at) return false;
    const ms = Date.now() - new Date(app.applied_at).getTime();
    return ms >= 3 * 24 * 60 * 60 * 1000;
  };

  const buildDay3FollowUpGmailUrl = (app: JobApplication): string => {
    const role = app.job_posting?.job_title || "the open role";
    const companyName = app.job_posting?.company_name || "your team";
    const mgrName = app.line_manager_info?.name || "Hiring Team";
    const firstName = mgrName.split(" ")[0] || "there";
    const to = app.line_manager_info?.email || "";
    const subject = `Re: quick note re: ${role} at ${companyName}`;
    const body = `Hey ${firstName},\n\nQuick bump on my application for the ${role} role at ${companyName}. Very excited about the team's priorities right now and happy to share any extra examples if helpful.\n\nBest,\n${candidateName || "Candidate"}`;
    return `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(to)}&su=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  };

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setAnalyzing(true);
    try {
      const newApp = await api.analyzeJob({
        job_title: jobTitle,
        company,
        jd_text: jdText,
        source_url: sourceUrl,
      });
      setApplications((prev) => [newApp, ...prev]);
      setJdText("");
      setJobTitle("");
      setCompany("");
      setSourceUrl("");

      const me = await api.getMe();
      setUser(me);
      triggerWalletPulse();
    } catch (err: any) {
      let msg = "Job analysis failed. Please check your credit balance or try again.";
      if (err instanceof Error) {
        msg = err.message;
      } else if (typeof err === "string") {
        msg = err;
      } else if (err && typeof err === "object") {
        msg = err.message || err.detail || JSON.stringify(err);
      }
      setError(msg);
    } finally {
      setAnalyzing(false);
    }
  };

  const handlePrepare = async (appId: string) => {
    setPreparingId(appId);
    setError("");
    try {
      await api.prepareApplication(appId);
      setApplications((prev) =>
        prev.map((a) => (a.id === appId ? { ...a, status: "preparing" } : a))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not trigger asset preparation.");
    } finally {
      setPreparingId(null);
    }
  };

  const viewDetail = async (appId: string): Promise<boolean> => {
    try {
      setDraftedMessage(null);
      setCopiedLinkedIn(false);
      setCopiedEmail(false);
      setCopiedIntro(false);
      setManagerPreview(null);
      setManagerUnlocked(null);
      setEmailedSuccess(false);

      const detail = await api.getApplicationDetail(appId);
      setSelectedApp(detail);

      if (detail.line_manager_info?.contact_status === "no_verified_contact_found") {
        setManagerUnlocked({
          name: null,
          manager_name: null,
          title: detail.line_manager_info.title || "Hiring Team",
          linkedin_url: null,
          linkedin_profile_url: null,
          linkedin_search_url: detail.line_manager_info.linkedin_search_url || null,
          official_careers_url: detail.line_manager_info.official_careers_url || null,
          email: null,
          manager_email: null,
          contact_status: "no_verified_contact_found",
          verification_tier: detail.line_manager_info.verification_tier || "unavailable",
          mx_valid: detail.line_manager_info.mx_valid ?? null,
          mx_status_label: detail.line_manager_info.mx_status_label || null,
          email_pattern: null,
          verification_status: detail.line_manager_info.verification_status || "unavailable",
          drafted_message: "",
          is_fallback: Boolean(detail.line_manager_info.is_fallback),
          credit_refunded: Boolean(detail.line_manager_info.credit_refunded),
        });
      } else if (detail.has_unlocked_manager && detail.line_manager_info?.name) {
        setManagerUnlocked({
          name: detail.line_manager_info.name,
          manager_name: detail.line_manager_info.manager_name ?? detail.line_manager_info.name,
          title: detail.line_manager_info.title,
          linkedin_url: detail.line_manager_info.linkedin_url ?? null,
          linkedin_profile_url: detail.line_manager_info.linkedin_profile_url ?? detail.line_manager_info.linkedin_url ?? null,
          linkedin_search_url: detail.line_manager_info.linkedin_search_url || null,
          official_careers_url: detail.line_manager_info.official_careers_url || null,
          email: detail.line_manager_info.email ?? null,
          manager_email: detail.line_manager_info.manager_email ?? detail.line_manager_info.email ?? null,
          contact_status: detail.line_manager_info.contact_status || null,
          verification_tier: detail.line_manager_info.verification_tier || null,
          mx_valid: detail.line_manager_info.mx_valid ?? null,
          mx_status_label: detail.line_manager_info.mx_status_label || null,
          email_pattern: detail.line_manager_info.email_pattern || null,
          verification_status: detail.line_manager_info.verification_status || null,
          drafted_message: "",
          is_fallback: Boolean(detail.line_manager_info.is_fallback),
        });
      } else if (detail.line_manager_info) {
        setManagerPreview({
          name: detail.line_manager_info.name ?? null,
          manager_name: detail.line_manager_info.manager_name ?? detail.line_manager_info.name ?? null,
          title: detail.line_manager_info.title,
          contact_status: detail.line_manager_info.contact_status || null,
          verification_tier: detail.line_manager_info.verification_tier || null,
          official_careers_url: detail.line_manager_info.official_careers_url || null,
          linkedin_search_url: detail.line_manager_info.linkedin_search_url || null,
          is_fallback: Boolean(detail.line_manager_info.is_fallback),
          note: detail.line_manager_info.note || (detail.line_manager_info.is_fallback ? "(Fallback: Executive level)" : null),
          has_unlocked_manager: detail.has_unlocked_manager,
        });
      }

      if (detail.assets?.length > 0) {
        setActiveAssetTab(detail.assets[0].asset_type);
      }
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to retrieve package assets.");
      return false;
    }
  };

  const handlePreviewManager = async (appId: string) => {
    setPreviewingManager(true);
    setError("");
    try {
      const res = await api.previewLineManager(appId);
      setManagerPreview({
        name: res.name ?? null,
        manager_name: res.manager_name ?? res.name ?? null,
        title: res.title,
        contact_status: res.contact_status || null,
        verification_tier: res.verification_tier || null,
        official_careers_url: res.official_careers_url || null,
        linkedin_search_url: res.linkedin_search_url || null,
        is_fallback: Boolean(res.is_fallback),
        note: res.note || (res.is_fallback ? "(Fallback: Executive level)" : null),
        has_unlocked_manager: Boolean(res.has_unlocked_manager),
      });
      if (selectedApp) {
        setSelectedApp({
          ...selectedApp,
          line_manager_info: {
            ...(selectedApp.line_manager_info || {}),
            name: res.name ?? null,
            manager_name: res.manager_name ?? res.name ?? null,
            title: res.title,
            contact_status: res.contact_status || null,
            verification_tier: res.verification_tier || null,
            official_careers_url: res.official_careers_url || null,
            linkedin_search_url: res.linkedin_search_url || null,
            is_fallback: res.is_fallback,
            note: res.note,
          },
          has_unlocked_manager: Boolean(res.has_unlocked_manager),
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not preview hiring manager details.");
    } finally {
      setPreviewingManager(false);
    }
  };

  const handleUnlockManager = async (appId: string) => {
    const contactCredits = user?.contact_credits ?? 0;
    const vacancyCredits = user?.vacancy_credits ?? user?.credits ?? 0;

    // Admins bypass credit checks; standard users need 1 contact or vacancy credit
    if (!isAdmin && contactCredits < 1 && vacancyCredits < 1) {
      setPaymentModalTier("tier_contact_1");
      setShowPaymentModal(true);
      return;
    }

    setUnlockingManager(true);
    setError("");
    try {
      const res = await api.unlockLineManager(appId);
      setManagerUnlocked(res);
      setDraftedMessage(res.drafted_message || "");
      const isUnavailable = res.contact_status === "no_verified_contact_found" || !res.name;
      if (selectedApp) {
        setSelectedApp({
          ...selectedApp,
          line_manager_info: {
            name: res.name ?? null,
            manager_name: res.manager_name ?? res.name ?? null,
            title: res.title,
            linkedin_url: res.linkedin_url ?? null,
            linkedin_profile_url: res.linkedin_profile_url ?? res.linkedin_url ?? null,
            linkedin_search_url: res.linkedin_search_url ?? null,
            official_careers_url: res.official_careers_url ?? null,
            email: res.email ?? null,
            manager_email: res.manager_email ?? res.email ?? null,
            contact_status: res.contact_status ?? null,
            verification_tier: res.verification_tier ?? null,
            mx_valid: res.mx_valid ?? null,
            mx_status_label: res.mx_status_label ?? null,
            email_pattern: res.email_pattern ?? null,
            verification_status: res.verification_status ?? null,
            is_fallback: res.is_fallback,
            credit_refunded: Boolean(res.credit_refunded),
          },
          has_unlocked_manager: !isUnavailable,
        });
      }
      if (isUnavailable && res.credit_refunded) {
        setRefundToast(true);
        setTimeout(() => setRefundToast(false), 5000);
      }
      const updatedUser = await api.getMe();
      setUser(updatedUser);
      triggerWalletPulse();
    } catch (err: any) {
      if (err?.message?.includes("402") || err?.message?.toLowerCase().includes("credit")) {
        setPaymentModalTier("tier_contact_1");
        setShowPaymentModal(true);
      } else {
        setRefundToast(true);
        setTimeout(() => setRefundToast(false), 4000);
        setError("Unlock failed. Credit refunded.");
      }
    } finally {
      setUnlockingManager(false);
    }
  };

  const handleEmailPackage = async (appId: string) => {
    setEmailingPackage(true);
    setError("");
    try {
      await api.sendPackageEmail(appId);
      setEmailedSuccess(true);
      const recipient = user?.email || "your email";
      setEmailToast(`Email queued for delivery to ${recipient}.`);
      setTimeout(() => setEmailedSuccess(false), 3000);
      setTimeout(() => setEmailToast(null), 5000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to email application package.");
    } finally {
      setEmailingPackage(false);
    }
  };

  // Section 2 deep-link: the emailed "Unlock Line Manager" CTA opens
  // /dashboard?unlock_manager=<appId> and auto-focuses that role's manager card.
  const deepLinkHandledRef = React.useRef(false);
  useEffect(() => {
    if (typeof window === "undefined" || deepLinkHandledRef.current) return;
    const unlockAppId = new URLSearchParams(window.location.search).get("unlock_manager");
    if (!unlockAppId || applications.length === 0) return;
    deepLinkHandledRef.current = true;
    window.history.replaceState({}, "", "/dashboard");
    if (!applications.some((a) => a.id === unlockAppId)) return;
    viewDetail(unlockAppId)
      .then(() => setActiveAssetTab("direct_contact"))
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applications]);

  const handleMarkOutreach = async (appId: string) => {
    setMarkingOutreach(true);
    setError("");
    try {
      const res = await api.markOutreachSent(appId);
      setApplications((prev) =>
        prev.map((a) =>
          a.id === appId
            ? {
                ...a,
                status: "outreach_sent",
                line_manager_info: {
                  ...a.line_manager_info,
                  outreach_sent_at: res.outreach_sent_at,
                } as any,
              }
            : a
        )
      );
      if (selectedApp) {
        setSelectedApp({
          ...selectedApp,
          status: "outreach_sent",
          line_manager_info: {
            ...selectedApp.line_manager_info,
            outreach_sent_at: res.outreach_sent_at,
          } as any,
        });
      }
      setOutreachToast("Outreach recorded! 5-day follow-up cadence started.");
      setTimeout(() => setOutreachToast(null), 4000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to mark outreach as sent.");
    } finally {
      setMarkingOutreach(false);
    }
  };

  const copyToClipboard = (text: string, onCopied?: () => void) => {
    if (!navigator.clipboard) {
      setError("Clipboard is not available in this browser.");
      return;
    }
    navigator.clipboard.writeText(text)
      .then(() => {
        if (onCopied) {
          onCopied();
        } else {
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        }
      })
      .catch(() => {
        setError("Copy failed. Your browser blocked clipboard access.");
      });
  };

  const triggerWalletPulse = () => {
    setWalletPulsing(true);
    setTimeout(() => setWalletPulsing(false), 1200);
  };

  const isAdmin = Boolean(
    user?.is_admin || user?.is_super_admin || user?.role === "admin"
  );

  const vacancyCreditsLeft = user?.vacancy_credits ?? user?.credits ?? 0;
  const contactCreditsLeft = user?.contact_credits ?? 0;
  const hasSub = user?.subscription_tier === "pro_monthly";

  if (loading) {
    return (
      <div className="ledger-shell min-h-screen flex items-center justify-center font-mono text-xs text-[var(--ink-muted)]">
        Initializing FLEXIR.AI workspace...
      </div>
    );
  }

  return (
    <div className="ledger-shell min-h-screen pb-24 sm:pb-12 overflow-x-clip max-w-full">
      <AppNavbar />

      {/* High-Density Workspace Telemetry & Wallet Bar */}
      <div className="border-b hairline bg-[var(--surface-recessed)]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] tabular-nums">
            <span
              className={`rounded-control border px-2.5 py-1 font-semibold transition-colors duration-150 ${
                walletPulsing
                  ? "border-[var(--accent-brass)] bg-[var(--accent-brass)]/20 text-[var(--accent-brass)]"
                  : "hairline bg-[var(--surface-elevated)] text-[var(--ink-primary)]"
              }`}
              title="Credits used to run Bot 3 & Bot 4 for job applications"
            >
              {hasSub ? "Vacancies: Unlimited" : `Vacancies: ${vacancyCreditsLeft}`}
            </span>

            <span
              className="rounded-control border hairline bg-[var(--surface-elevated)] px-2.5 py-1 font-semibold text-[var(--ink-muted)]"
              title="Credits used to unlock Line Manager Email & LinkedIn"
            >
              Contacts: {contactCreditsLeft}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowPaymentModal(true)}
              className="brass-cta !px-3 !py-1.5"
            >
              + Buy Credits
            </button>
            <Link href="/tools" className="slate-ghost !px-2.5 !py-1.5">
              UAE Tools
            </Link>
            <Link href="/settings" className="slate-ghost !px-2.5 !py-1.5">
              Settings
            </Link>
            <button
              type="button"
              onClick={() => api.logout()}
              className="slate-ghost !px-2.5 !py-1.5 text-[var(--ink-muted)]"
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>

      {/* Main Container */}
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 space-y-6 min-w-0">
        <JourneyStepper
          currentStep={
            applications.some((a) => a.is_unlocked) ||
            Object.keys(unlockedHunterApps).length > 0
              ? 3
              : 2
          }
          variant="dark"
        />

        {/* Weekly Co-Pilot Action Checklist */}
        {(() => {
          const dueFollowups = applications.filter((a) => isAppFollowupDue(a));
          const unlockedKeys = new Set(
            applications.map(
              (a) =>
                `${(a.job_posting?.company_name || "").toLowerCase()}::${(a.job_posting?.job_title || "").toLowerCase()}`
            )
          );
          const priorityRoles = hunterJobs
            .map((job, idx) => ({ job, idx }))
            .filter(({ job, idx }) => {
              const jKey = `${job.company_name}-${job.job_title}-${idx}`;
              const appKey = `${(job.company_name || "").toLowerCase()}::${(job.job_title || "").toLowerCase()}`;
              return !unlockedHunterApps[jKey] && !unlockedKeys.has(appKey);
            })
            .slice(0, 3);

          if (dueFollowups.length === 0 && priorityRoles.length === 0) return null;

          return (
            <section className="ledger-panel rounded-panel p-5 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-brass)]">
                    Weekly Co-Pilot
                  </span>
                  <h2 className="text-sm font-bold text-[var(--ink-primary)] mt-0.5">
                    This Week&apos;s Job-Hunt Queue
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => setShowWeeklyPlan((prev) => !prev)}
                  className="slate-ghost"
                >
                  {showWeeklyPlan ? "Collapse" : "Expand Queue"}
                </button>
              </div>

              {showWeeklyPlan && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                  <div className="ledger-recessed rounded-control p-3.5 space-y-2 min-w-0">
                    <div className="font-mono text-[11px] font-semibold text-[var(--ink-primary)] tabular-nums">
                      Top Matched UAE Roles ({priorityRoles.length})
                    </div>
                    {priorityRoles.length === 0 ? (
                      <p className="text-xs text-[var(--ink-muted)]">All visible roles are already unlocked or queued.</p>
                    ) : (
                      <div className="space-y-2">
                        {priorityRoles.map(({ job, idx }) => (
                          <div
                            key={`${job.company_name}-${job.job_title}-${idx}`}
                            className="flex items-center justify-between gap-2 ledger-panel rounded-control px-3 py-2"
                          >
                            <div className="min-w-0">
                              <div className="text-xs font-semibold text-[var(--ink-primary)] truncate">{job.job_title}</div>
                              <div className="font-mono text-[11px] text-[var(--ink-muted)] truncate">
                                {job.company_name} {job.external_job_id ? `· ${job.external_job_id}` : ""}
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={() => {
                                setConfirmedGapSkills([]);
                                setPackPreviewTarget({ job, cardIndex: idx });
                              }}
                              className="brass-cta !px-2.5 !py-1 shrink-0"
                            >
                              Preview Pack
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="ledger-recessed rounded-control border-[var(--accent-brass)]/30 p-3.5 space-y-2 min-w-0">
                    <div className="font-mono text-[11px] font-semibold text-[var(--accent-brass)] tabular-nums">
                      Day-3 Follow-Up Reminders Due ({dueFollowups.length})
                    </div>
                    {dueFollowups.length === 0 ? (
                      <p className="text-xs text-[var(--ink-muted)]">
                        No overdue Day-3 follow-ups yet. Mark unlocked packs as &ldquo;Applied&rdquo; to trigger Day-3 alerts.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {dueFollowups.slice(0, 3).map((app) => (
                          <div
                            key={app.id}
                            className="flex items-center justify-between gap-2 ledger-panel rounded-control px-3 py-2"
                          >
                            <div className="min-w-0">
                              <div className="text-xs font-semibold text-[var(--ink-primary)] truncate">
                                {app.job_posting?.job_title}
                              </div>
                              <div className="text-[11px] text-[var(--ink-muted)] truncate">
                                {app.job_posting?.company_name}
                              </div>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <a
                                href={buildDay3FollowUpGmailUrl(app)}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="brass-cta !px-2.5 !py-1"
                              >
                                Send Gmail
                              </a>
                              <button
                                type="button"
                                disabled={updatingStatusId === app.id}
                                onClick={() => handleUpdatePipelineStatus(app.id, "followup_sent")}
                                className="slate-ghost !px-2 !py-1"
                              >
                                Done
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </section>
          );
        })()}

        {/* Admin Proxy Mode Active Banner */}
        {isAdmin && proxyCandidate && (
          <div className="ledger-panel border-[var(--accent-brass)]/45 rounded-panel px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-[var(--ink-primary)]">
            <div>
              <strong className="text-[var(--accent-brass)]">Candidate Proxy Mode Active:</strong> Searching &amp; generating white-label packages on behalf of{" "}
              <strong>{proxyCandidate.candidate_override.full_name}</strong> ({proxyCandidate.candidate_override.target_job_title}) at 0 AED.
              Delivery: <strong className="font-mono">{proxyCandidate.delivery_email || user?.email}</strong>.
            </div>
            <button
              type="button"
              onClick={() => {
                if (typeof window !== "undefined") {
                  sessionStorage.removeItem("flexir_proxy_candidate");
                }
                setProxyCandidate(null);
              }}
              className="slate-ghost shrink-0"
            >
              Exit Proxy Mode
            </button>
          </div>
        )}

        {/* Refund Toast Alert */}
        {refundToast && (
          <div className="fixed top-16 right-4 z-50 rounded-panel border border-[var(--status-critical)]/50 bg-[var(--surface-elevated)] px-4 py-3 shadow-ledger text-xs font-semibold text-[var(--status-critical)]">
            Search failed. Credit refunded.
          </div>
        )}

        {profileGateNotice && (
          <div
            role="status"
            aria-live="polite"
            className="ledger-panel border-[var(--accent-brass)]/50 bg-[var(--accent-brass)]/5 rounded-panel px-4 py-4 space-y-3"
          >
            <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
              <div className="space-y-1.5 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-brass)]">
                    Profile Verification Required
                  </span>
                </div>
                <p className="text-xs sm:text-sm font-medium text-[var(--ink-primary)] leading-relaxed">
                  {profileGateNotice.message}
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Link
                  href={profileGateNotice.redirectTo}
                  className="brass-cta whitespace-nowrap"
                >
                  Complete Profile →
                </Link>
                <button
                  type="button"
                  onClick={() => setProfileGateNotice(null)}
                  className="slate-ghost"
                >
                  Dismiss
                </button>
              </div>
            </div>

            {profileGateNotice.suggestedSkills && profileGateNotice.suggestedSkills.length > 0 && (
              <div className="ledger-recessed rounded-control p-3 space-y-2 border hairline">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    Unverified Role Suggestions (Not Saved to Profile)
                  </span>
                  <span className="text-[11px] text-[var(--ink-muted)]">
                    Review and add only skills you genuinely hold when completing your profile.
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {profileGateNotice.suggestedSkills.map((skill) => (
                    <span
                      key={skill}
                      className="px-2.5 py-1 rounded-control text-[11px] font-medium border hairline bg-[var(--surface-elevated)] text-[var(--ink-muted)]"
                    >
                      {skill}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {error && (
          <div role="alert" className="rounded-panel border border-[var(--status-critical)]/45 bg-[var(--status-critical)]/10 text-[var(--ink-primary)] px-4 py-3 text-xs flex justify-between items-center">
            <span>{typeof error === "string" ? error : JSON.stringify(error)}</span>
            <button type="button" onClick={() => setError("")} className="font-mono font-semibold text-[var(--status-critical)] ml-4">Dismiss</button>
          </div>
        )}

        {/* Referral Wallet Ledger */}
        {user?.referral_code && (
          <section className="ledger-panel rounded-panel p-4 sm:p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 min-w-0">
            <div className="space-y-1.5 min-w-0 flex-1">
              <div className="flex items-center gap-2.5 flex-wrap">
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--status-verified)]">
                  Give 1, Get 1 Free
                </span>
                <h3 className="text-sm font-bold text-[var(--ink-primary)]">Share &amp; Earn Free Unlocks</h3>
                <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                  {user.referral_count || 0} Referrals
                </span>
              </div>
              <p className="text-xs text-[var(--ink-muted)]">
                When a friend completes their first paid unlock (10 AED+) or wallet top-up, you earn{" "}
                <strong className="text-[var(--status-verified)]">+10 vacancy credits (1 free unlock)</strong>.
              </p>
              <div className="ledger-recessed font-mono text-[11px] text-[var(--ink-primary)] rounded-control px-3 py-1.5 block w-full max-w-full break-all">
                {refLink}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => {
                  copyToClipboard(refLink, () => {
                    setCopiedReferral(true);
                    setTimeout(() => setCopiedReferral(false), 2500);
                  });
                }}
                className="slate-ghost"
              >
                {copiedReferral ? "Copied Link" : "Copy Link"}
              </button>
              <a
                href={`https://wa.me/?text=${encodeURIComponent(
                  `Get your 1st tailored GCC CV, Cover Letter & Hiring Manager outreach FREE here: ${refLink}`
                )}`}
                target="_blank"
                rel="noopener noreferrer"
                className="brass-cta"
              >
                Share on WhatsApp
              </a>
            </div>
          </section>
        )}

        {/* Top Tabs: Analyze Job / Community / Analytics */}
        <div className="flex flex-wrap gap-1 rounded-panel border hairline bg-[var(--surface-recessed)] p-1 min-w-0">
          {(
            [
              { id: "analyze", label: "GCC Job Vacancies" },
              { id: "community", label: "Community Board" },
              { id: "analytics", label: "Pipeline Telemetry" },
            ] as const
          ).map((tab) => {
            const active = mainTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setMainTab(tab.id)}
                className={`relative z-10 rounded-control px-4 py-2 text-xs font-semibold transition-colors duration-150 ${
                  active
                    ? "text-[var(--ink-primary)]"
                    : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="dashboard-main-tab"
                    transition={TACTILE_SPRING}
                    className="absolute inset-0 -z-10 rounded-control border hairline bg-[var(--surface-elevated)]"
                  />
                )}
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Tab 1: Analyze Job View */}
        {mainTab === "analyze" && (
          <div className="space-y-6">
            {/* Hunter Bot (Bot 6) Job Search Header */}
            <div className="ledger-panel p-4 sm:p-6 rounded-panel space-y-5 min-w-0">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b hairline pb-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h2 className="font-display text-2xl text-[var(--ink-primary)]">
                      Verified GCC Job Search
                    </h2>
                    <span className="rounded-control border border-[var(--status-verified)]/30 bg-[var(--status-verified)]/10 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--status-verified)]">
                      LIVE VACANCY FEED
                    </span>
                  </div>
                  <p className="text-xs text-[var(--ink-muted)] max-w-2xl leading-relaxed">
                    Browse real-time vacancies with verified company names and source IDs. Pick a match and generate your watermark-free CV, cover letter, and prep pack.
                  </p>
                </div>

                <div className="ledger-recessed flex items-center gap-2.5 shrink-0 px-3 py-2 rounded-control">
                  <span className="w-2 h-2 rounded-full bg-[var(--status-verified)]" />
                  <div className="text-right">
                    <div className="text-xs font-semibold text-[var(--ink-primary)]">
                      {candidateName || user?.full_name || "Candidate"}
                    </div>
                    <div className="font-mono text-[10px] tabular-nums text-[var(--status-verified)] uppercase">
                      {hasSub ? "Unlimited Pro Member" : `${vacancyCreditsLeft} Vacancy Credits`}
                    </div>
                  </div>
                </div>
              </div>

              {/* Search Form */}
              <form onSubmit={handleSearchJobs} className="grid grid-cols-1 md:grid-cols-12 gap-3 pt-1">
                <div className="md:col-span-4 space-y-1">
                  <label htmlFor="dash-target-job" className="font-mono text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider block">
                    Target Job Title
                  </label>
                  <input
                    id="dash-target-job"
                    name="targetJobTitle"
                    type="text"
                    placeholder="e.g. Software Engineer, Accountant, Nurse..."
                    value={targetJobTitle}
                    onChange={(e) => setTargetJobTitle(e.target.value)}
                    className="ledger-input"
                  />
                </div>

                <div className="md:col-span-3 space-y-1">
                  <label htmlFor="dash-linkedin-id" className="font-mono text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider block">
                    LinkedIn ID / URL
                  </label>
                  <input
                    id="dash-linkedin-id"
                    name="linkedInSearchId"
                    type="text"
                    placeholder="linkedin.com/in/your-id"
                    value={linkedInSearchId}
                    onChange={(e) => setLinkedInSearchId(e.target.value)}
                    className="ledger-input"
                  />
                </div>

                <div className="md:col-span-2 space-y-1">
                  <label htmlFor="dash-company-filter" className="font-mono text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider block">
                    Company (Optional)
                  </label>
                  <input
                    id="dash-company-filter"
                    name="targetCompanyFilter"
                    type="text"
                    placeholder="e.g. Shipa, Careem"
                    value={targetCompanyFilter}
                    onChange={(e) => setTargetCompanyFilter(e.target.value)}
                    className="ledger-input"
                  />
                </div>

                <div className="md:col-span-3 space-y-1">
                  <label htmlFor="dash-target-country" className="font-mono text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider block">
                    Target Country
                  </label>
                  <div className="relative">
                    <select
                      id="dash-target-country"
                      name="targetCountry"
                      value={targetCountry}
                      onChange={(e) => setTargetCountry(e.target.value)}
                      className="ledger-input pr-8 cursor-pointer appearance-none"
                    >
                      <option value="ae" className="bg-ink-900">United Arab Emirates (UAE)</option>
                      <option value="sa" className="bg-ink-900">Saudi Arabia (KSA)</option>
                      <option value="qa" className="bg-ink-900">Qatar</option>
                      <option value="kw" className="bg-ink-900">Kuwait</option>
                      <option value="bh" className="bg-ink-900">Bahrain</option>
                      <option value="om" className="bg-ink-900">Oman</option>
                      <option value="gb" className="bg-ink-900">United Kingdom (UK)</option>
                      <option value="us" className="bg-ink-900">United States (US)</option>
                    </select>
                    <span className="absolute right-3 top-3 text-[var(--ink-muted)] text-[10px] pointer-events-none">▼</span>
                  </div>
                </div>

                <div className="md:col-span-12 flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider">
                      Document Language:
                    </span>
                    <div className="inline-flex flex-wrap gap-1 rounded-control border hairline bg-[var(--surface-recessed)] p-1 text-xs font-semibold max-w-full">
                      {(
                        [
                          { id: "en", label: "English" },
                          { id: "ar", label: "العربية (Arabic)" },
                          { id: "bilingual", label: "Bilingual" },
                        ] as const
                      ).map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setDocLanguage(opt.id)}
                          className={`px-3 py-1 rounded-[7px] transition-colors duration-150 cursor-pointer ${
                            docLanguage === opt.id
                              ? "bg-[var(--accent-brass)] text-ink-950 font-bold"
                              : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={searchingJobs}
                    className="brass-cta w-full md:w-auto px-6 h-[40px]"
                  >
                    {searchingJobs ? (
                      <>
                        <span className="w-3.5 h-3.5 border-2 border-ink-950 border-t-transparent rounded-full animate-spin" />
                        <span>Searching...</span>
                      </>
                    ) : (
                      <span>Find Jobs (Free)</span>
                    )}
                  </button>
                </div>
              </form>

              {/* Feed Source & Work Mode Discovery Tabs */}
              <div className="pt-3 border-t hairline flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider">
                    Feed Source:
                  </span>
                  <div className="inline-flex flex-wrap rounded-control border hairline bg-[var(--surface-recessed)] p-1 text-xs font-semibold gap-1 max-w-full">
                    {(
                      [
                        { id: "all", label: "All Verified Jobs" },
                        { id: "direct_careers", label: "Hidden Company Portals" },
                        { id: "hiring_posts", label: "Direct Hiring Posts" },
                        { id: "gulf_boards", label: "Gulf Boards" },
                      ] as const
                    ).map((src) => (
                      <button
                        key={src.id}
                        type="button"
                        onClick={() => {
                          setSourceTypeFilter(src.id);
                          executeJobSearch(undefined, src.id, workModeFilter);
                        }}
                        className={`px-3 py-1 rounded-[7px] transition-colors duration-150 cursor-pointer ${
                          sourceTypeFilter === src.id
                            ? "bg-[var(--surface-elevated)] border hairline text-[var(--ink-primary)] font-bold"
                            : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                        }`}
                      >
                        {src.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider">
                    Work Mode:
                  </span>
                  <div className="inline-flex flex-wrap rounded-control border hairline bg-[var(--surface-recessed)] p-1 text-xs font-semibold gap-1">
                    {(
                      [
                        { id: "all", label: "All Modes" },
                        { id: "onsite", label: "On-Site" },
                        { id: "remote_hybrid", label: "Hybrid / Remote" },
                      ] as const
                    ).map((wm) => (
                      <button
                        key={wm.id}
                        type="button"
                        onClick={() => {
                          setWorkModeFilter(wm.id);
                          executeJobSearch(undefined, sourceTypeFilter, wm.id);
                        }}
                        className={`px-3 py-1 rounded-[7px] transition-colors duration-150 cursor-pointer ${
                          workModeFilter === wm.id
                            ? "bg-[var(--status-verified)] text-ink-950 font-bold"
                            : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                        }`}
                      >
                        {wm.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* 1-Click Launch Toast Notification */}
            {appliedJobToast && (
              <div className="ledger-panel border-[var(--status-verified)]/40 text-[var(--ink-primary)] px-4 py-3 rounded-panel text-xs flex items-center justify-between">
                <span className="font-medium">{appliedJobToast}</span>
                <button
                  type="button"
                  onClick={() => setAppliedJobToast(null)}
                  className="font-mono text-[var(--ink-muted)] hover:text-[var(--ink-primary)] font-semibold ml-4 cursor-pointer"
                >
                  Dismiss
                </button>
              </div>
            )}

            {/* Hunter Job Results List */}
            <section className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-[var(--ink-primary)] font-mono tabular-nums">
                  Discovered Vacancies ({hunterJobs.length})
                </h3>
                <span className="font-mono text-[11px] text-[var(--ink-muted)]">
                  Aggregated from LinkedIn, Bayt, Indeed &amp; Company Portals
                </span>
              </div>

              {generatingJobId && (
                <div
                  role="status"
                  aria-live="polite"
                  className="ledger-panel border-[var(--accent-brass)]/40 rounded-panel px-4 py-3 flex items-center gap-3 text-xs font-semibold text-[var(--accent-brass)]"
                >
                  <span className="w-4 h-4 border-2 border-[var(--accent-brass)] border-t-transparent rounded-full animate-spin shrink-0" />
                  <span>{GENERATION_PROGRESS_STEPS[genProgressIdx]}</span>
                </div>
              )}

              {searchingJobs ? (
                <div className="text-center py-12 ledger-panel rounded-panel space-y-3">
                  <div className="w-7 h-7 border-2 border-[var(--accent-brass)] border-t-transparent rounded-full animate-spin mx-auto" />
                  <p className="text-[var(--ink-muted)] text-xs font-mono">Scanning verified UAE &amp; GCC openings...</p>
                </div>
              ) : hunterJobs.length === 0 ? (
                <div className="text-center py-10 px-4 ledger-panel rounded-panel space-y-4">
                  <p className="text-[var(--ink-primary)] text-xs font-semibold">
                    No live vacancies found right now — broaden your job title or select a GCC role preset:
                  </p>
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    {POPULAR_UAE_ROLES.map((rolePreset) => (
                      <button
                        key={rolePreset}
                        type="button"
                        onClick={() => runQuickJobSearch(rolePreset)}
                        className="slate-ghost"
                      >
                        {rolePreset}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4">
                  {hunterJobs.map((job, idx) => {
                    const jobKey = `${job.company_name}-${job.job_title}-${idx}`;
                    const isGenerating = generatingJobId === jobKey;
                    const sessionUnlocked = unlockedHunterApps[jobKey];
                    const existingUnlockedApp = applications.find(
                      (a) =>
                        a.is_unlocked &&
                        a.job_posting?.company_name?.toLowerCase() === job.company_name.toLowerCase() &&
                        a.job_posting?.job_title?.toLowerCase() === job.job_title.toLowerCase()
                    );
                    const activeAppId = sessionUnlocked?.application_id || existingUnlockedApp?.id;
                    const resolvedApplyUrl =
                      sessionUnlocked?.apply_url ||
                      existingUnlockedApp?.apply_url ||
                      existingUnlockedApp?.job_posting?.source_url ||
                      job.apply_url ||
                      job.job_url ||
                      `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(`${job.job_title} ${job.company_name}`)}`;
                    const isCardUnlocked = Boolean(sessionUnlocked?.is_unlocked || existingUnlockedApp?.is_unlocked);
                    const cardScoreStatus = sessionUnlocked?.score_status ?? existingUnlockedApp?.score_status;
                    const cardJobFitScore =
                      sessionUnlocked?.job_fit_score ??
                      sessionUnlocked?.fit_score ??
                      existingUnlockedApp?.job_fit_score ??
                      existingUnlockedApp?.fit_score ??
                      null;
                    const cardAtsCoverage =
                      sessionUnlocked?.ats_keyword_coverage ??
                      sessionUnlocked?.tailored_ats_score ??
                      existingUnlockedApp?.ats_keyword_coverage ??
                      existingUnlockedApp?.tailored_ats_score ??
                      null;
                    const cardBaselineScore =
                      sessionUnlocked?.baseline_ats_score ??
                      existingUnlockedApp?.baseline_ats_score ??
                      null;
                    const cardKeywords = (
                      sessionUnlocked?.matched_keywords?.length
                        ? sessionUnlocked.matched_keywords
                        : sessionUnlocked?.matched_skills?.length
                        ? sessionUnlocked.matched_skills
                        : existingUnlockedApp?.matched_skills || []
                    ).slice(0, 6);
                    const hasMgrUnlocked = Boolean(
                      sessionUnlocked?.has_manager_addon || existingUnlockedApp?.has_unlocked_manager
                    );

                    const publisherBadge = "border hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)]";

                    return (
                      <article
                        key={jobKey}
                        className={`ledger-panel p-5 rounded-panel space-y-4 transition-colors duration-150 ${
                          isCardUnlocked
                            ? "border-[var(--status-verified)]/45"
                            : "hover:border-[var(--border-hairline-strong)]"
                        }`}
                      >
                        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                          <div className="space-y-1.5">
                            <div className="flex items-center gap-2 flex-wrap font-mono text-[10px]">
                              <span className={`px-2 py-0.5 rounded-control border ${publisherBadge}`}>
                                via {job.source_board || job.publisher || "Web"}
                              </span>
                              <span className="font-sans text-xs font-bold text-[var(--ink-primary)]">
                                {job.company_name}
                              </span>
                              {job.location && (
                                <span className="text-[11px] text-[var(--ink-muted)]">
                                  · {job.location}
                                </span>
                              )}
                              {job.external_job_id && (
                                <span className="px-2 py-0.5 rounded-control bg-[var(--surface-recessed)] text-[var(--ink-muted)] border hairline tabular-nums">
                                  ID: {job.external_job_id}
                                </span>
                              )}
                              {job.posted_date && (
                                <span className="text-[11px] text-[var(--ink-muted)] tabular-nums">
                                  · {job.posted_date}
                                </span>
                              )}
                              {job.source_badge && (
                                <span className="px-2 py-0.5 rounded-control border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 text-[var(--accent-brass)] font-semibold">
                                  {job.source_badge}
                                </span>
                              )}
                              {job.work_mode && (
                                <span className="px-2 py-0.5 rounded-control bg-[var(--surface-recessed)] text-[var(--ink-muted)] border hairline capitalize">
                                  {job.work_mode}
                                </span>
                              )}
                              {job.company_careers_url && (
                                <a
                                  href={job.company_careers_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="px-2 py-0.5 rounded-control border border-[var(--status-verified)]/30 bg-[var(--status-verified)]/10 text-[var(--status-verified)] hover:bg-[var(--status-verified)]/20 transition-colors"
                                >
                                  Company Careers Portal ↗
                                </a>
                              )}
                              {(
                                <span className="px-2 py-0.5 rounded-control border border-[var(--status-verified)]/30 bg-[var(--status-verified)]/10 text-[var(--status-verified)]">
                                  {job.vacancy_status ?? "Unverified"}
                                </span>
                              )}
                              {job.expat_eligibility_badge && (() => {
                                const tier = job.eligibility_tier || (job.expat_eligibility_badge.toLowerCase().includes("restricted") ? "restricted" : job.expat_eligibility_badge.toLowerCase().includes("likely") ? "likely_eligible" : "uncertain");
                                const badgeClass =
                                  tier === "likely_eligible"
                                    ? "border-[var(--status-verified)]/40 bg-[var(--status-verified)]/12 text-[var(--status-verified)] font-semibold"
                                    : tier === "restricted"
                                      ? "border-[var(--status-critical)]/45 bg-[var(--status-critical)]/12 text-[var(--status-critical)] font-semibold"
                                      : "border-[var(--accent-brass)]/45 bg-[var(--accent-brass)]/12 text-[var(--accent-brass)] font-semibold";
                                return (
                                  <span className={`px-2 py-0.5 rounded-control border ${badgeClass}`}>
                                    {job.expat_eligibility_badge}
                                  </span>
                                );
                              })()}
                              {job.warning_flags?.map((flag) => (
                                <span
                                  key={flag}
                                  className="px-2 py-0.5 rounded-control border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 text-[var(--accent-brass)]"
                                >
                                  {flag}
                                </span>
                              ))}
                              {isCardUnlocked && (() => {
                                const hasFit = typeof cardJobFitScore === "number" && Number.isFinite(cardJobFitScore);
                                const hasCoverage = typeof cardAtsCoverage === "number" && Number.isFinite(cardAtsCoverage);
                                const hasBaseline = typeof cardBaselineScore === "number" && Number.isFinite(cardBaselineScore);
                                if (cardScoreStatus === "insufficient_data" || (!hasFit && !hasCoverage)) {
                                  return (
                                    <span className="px-2 py-0.5 rounded-control border hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)] font-semibold">
                                      Insufficient data
                                    </span>
                                  );
                                }
                                const parts: string[] = [];
                                if (hasFit) parts.push(`Job Fit: ${Math.round(cardJobFitScore)}%`);
                                if (hasCoverage) {
                                  parts.push(
                                    hasBaseline
                                      ? `ATS Keyword Coverage: ${Math.round(cardBaselineScore)}% -> ${Math.round(cardAtsCoverage)}%`
                                      : `ATS Keyword Coverage: ${Math.round(cardAtsCoverage)}%`
                                  );
                                }
                                return (
                                  <span className="px-2 py-0.5 rounded-control border border-[var(--status-verified)]/35 bg-[var(--status-verified)]/15 text-[var(--status-verified)] font-semibold tabular-nums">
                                    {parts.join(" · ")}
                                  </span>
                                );
                              })()}
                            </div>
                            <h4 className="text-base font-bold text-[var(--ink-primary)] tracking-tight">
                              {job.job_title}
                            </h4>
                          </div>

                          {isCardUnlocked && resolvedApplyUrl && (
                            <a
                              href={resolvedApplyUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="brass-cta shrink-0"
                            >
                              <span>Apply on Company Portal ↗</span>
                            </a>
                          )}
                        </div>

                        {job.job_description && (
                          <p className="text-xs text-[var(--ink-muted)] leading-relaxed line-clamp-3">
                            {job.job_description}
                          </p>
                        )}

                        {(job.visa_feasibility_note || job.match_rationale) && (
                          <div className="ledger-recessed rounded-control px-3.5 py-2.5 space-y-1 text-[11px] text-[var(--ink-muted)]">
                            {job.match_rationale && (
                              <p>
                                <span className="font-semibold text-[var(--ink-primary)]">Why this matches you: </span>
                                {job.match_rationale}
                              </p>
                            )}
                            {job.visa_feasibility_note && (
                              <p>
                                <span className="font-semibold text-[var(--ink-primary)]">Visa Guidance: </span>
                                {job.visa_feasibility_note}
                              </p>
                            )}
                          </div>
                        )}

                        {isCardUnlocked && activeAppId ? (
                          <div className="pt-3 border-t hairline space-y-3">
                            {((sessionUnlocked?.added_keywords && sessionUnlocked.added_keywords.length > 0) ||
                              (sessionUnlocked?.diff_highlights && sessionUnlocked.diff_highlights.length > 0)) && (
                              <div className="ledger-recessed rounded-control p-3 space-y-1.5">
                                <div className="flex items-center justify-between gap-2 flex-wrap">
                                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-primary)]">
                                    Truth-Lock Diff (Verified Against Profile)
                                  </span>
                                  {typeof sessionUnlocked.revisions_remaining === "number" && (
                                    <span className="font-mono text-[10px] text-[var(--accent-brass)]">
                                      {sessionUnlocked.revisions_remaining > 0
                                        ? `${sessionUnlocked.revisions_remaining} Free Revision (30d)`
                                        : "Free 30d revision used"}
                                    </span>
                                  )}
                                </div>
                                {sessionUnlocked.added_keywords && sessionUnlocked.added_keywords.length > 0 && (
                                  <div className="flex flex-wrap gap-1">
                                    {sessionUnlocked.added_keywords.map((kw) => (
                                      <span
                                        key={kw}
                                        className="font-mono text-[10px] px-2 py-0.5 rounded-control bg-[var(--status-verified)]/10 text-[var(--status-verified)] border border-[var(--status-verified)]/30"
                                      >
                                        + {kw}
                                      </span>
                                    ))}
                                  </div>
                                )}
                                {sessionUnlocked.diff_highlights && sessionUnlocked.diff_highlights.length > 0 && (
                                  <ul className="space-y-0.5 text-[11px] text-[var(--ink-muted)] list-disc pl-4">
                                    {sessionUnlocked.diff_highlights.map((item, dIdx) => (
                                      <li key={dIdx}>{item}</li>
                                    ))}
                                  </ul>
                                )}
                              </div>
                            )}
                            {cardKeywords.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1.5 ledger-recessed rounded-control px-3 py-2">
                                <span className="font-mono text-[10px] font-semibold uppercase tracking-wide text-[var(--status-verified)] mr-1">
                                  Added Keywords:
                                </span>
                                {cardKeywords.map((kw) => (
                                  <span
                                    key={kw}
                                    className="font-mono text-[10px] px-2 py-0.5 rounded-control bg-[var(--surface-elevated)] text-[var(--ink-primary)] border hairline"
                                  >
                                    + {kw}
                                  </span>
                                ))}
                              </div>
                            )}
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => handleDownloadPdf(activeAppId, "cv")}
                                  disabled={Boolean(downloadingPdf)}
                                  className="slate-ghost"
                                >
                                  {downloadingPdf === "cv" ? "Downloading CV..." : "Download CV (PDF)"}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleDownloadPdf(activeAppId, "cover_letter")}
                                  disabled={Boolean(downloadingPdf)}
                                  className="slate-ghost"
                                >
                                  {downloadingPdf === "cover_letter" ? "Downloading..." : "Cover Letter (PDF)"}
                                </button>
                                <button
                                  type="button"
                                  disabled={downloadingDocx === `${activeAppId}:cv`}
                                  onClick={() => void handleDownloadDocx(activeAppId, "cv")}
                                  className="slate-ghost"
                                >
                                  {downloadingDocx === `${activeAppId}:cv` ? "Downloading DOCX..." : "CV (DOCX)"}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => viewDetail(activeAppId)}
                                  className="brass-cta"
                                >
                                  View Full Package
                                </button>
                                <button
                                  type="button"
                                  onClick={() => router.push(`/simulator?application_id=${activeAppId}&autostart=1`)}
                                  className="slate-ghost"
                                >
                                  <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><line x1="12" x2="12" y1="19" y2="22" /></svg>
                                  <span>Voice Mock Interview</span>
                                </button>
                              </div>

                              <button
                                type="button"
                                onClick={async () => {
                                  const ok = await viewDetail(activeAppId);
                                  if (ok) {
                                    setActiveAssetTab("direct_contact");
                                  }
                                }}
                                className="slate-ghost border-[var(--accent-brass)]/40 text-[var(--accent-brass)]"
                              >
                                {hasMgrUnlocked
                                  ? "View Line Manager"
                                  : isAdmin
                                  ? "Unlock Line Manager (Free)"
                                  : "Unlock Line Manager (10 AED)"}
                              </button>
                            </div>

                            {existingUnlockedApp && (
                              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t hairline">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)] mr-1">
                                    Tracker:
                                  </span>
                                  {(
                                    [
                                      { id: "unlocked", label: "Unlocked" },
                                      { id: "applied", label: "Mark as Applied" },
                                      { id: "followup_sent", label: "Follow-Up Sent" },
                                      { id: "interview", label: "Interview" },
                                      { id: "offer", label: "Offer" },
                                    ] as const
                                  ).map((st) => {
                                    const active = (existingUnlockedApp.application_status || "unlocked") === st.id;
                                    const cardFollowupDue = isAppFollowupDue(existingUnlockedApp);
                                    const pillText =
                                      st.id === "followup_sent" && cardFollowupDue && !active
                                        ? "Follow-Up Due"
                                        : st.label;
                                    return (
                                      <button
                                        key={st.id}
                                        type="button"
                                        disabled={updatingStatusId === activeAppId}
                                        onClick={() => handleUpdatePipelineStatus(activeAppId, st.id)}
                                        className={`px-2.5 py-1 rounded-control font-mono text-[10px] font-semibold border cursor-pointer transition-colors duration-150 ${
                                          active
                                            ? "bg-[var(--accent-brass)] text-ink-950 border-[var(--accent-brass)]"
                                            : st.id === "followup_sent" && cardFollowupDue
                                            ? "border-[var(--accent-brass)]/50 text-[var(--accent-brass)]"
                                            : "hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                                        }`}
                                      >
                                        {pillText}
                                      </button>
                                    );
                                  })}
                                </div>
                                {isAppFollowupDue(existingUnlockedApp) && (
                                  <a
                                    href={buildDay3FollowUpGmailUrl(existingUnlockedApp)}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="brass-cta !px-3 !py-1 text-[11px]"
                                  >
                                    Send Day-3 Follow-Up in Gmail ↗
                                  </a>
                                )}
                              </div>
                            )}
                          </div>
                        ) : (
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t hairline">
                            <div className="text-[11px] text-[var(--ink-muted)] flex flex-wrap items-center gap-2">
                              <span>Tailored CV + STAR Cover Letter + Interview Pack + Direct Apply Link</span>
                              {job.source_board === "LinkedIn Post" && (job.apply_url || job.job_url) && (
                                <a
                                  href={job.apply_url || job.job_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="slate-ghost !py-1 text-[11px]"
                                >
                                  View Hiring Post
                                </a>
                              )}
                            </div>

                            <button
                              type="button"
                              disabled={isGenerating}
                              onClick={() => {
                                setConfirmedGapSkills([]);
                                if (!cvVisaLabel && profileSummary?.visa_status) {
                                  setCvVisaLabel(profileSummary.visa_status.replaceAll("_", " "));
                                }
                                setPackPreviewTarget({ job, cardIndex: idx });
                              }}
                              className="brass-cta whitespace-nowrap"
                            >
                              {isGenerating ? (
                                <>
                                  <span className="w-3.5 h-3.5 border-2 border-ink-950 border-t-transparent rounded-full animate-spin" />
                                  <span>{GENERATION_PROGRESS_STEPS[genProgressIdx]}</span>
                                </>
                              ) : (
                                <span>Send White-Label Pack</span>
                              )}
                            </button>
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Application Cards List ("My Packs") */}
            <section id="my-packs-section" className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b hairline pb-3">
                <div>
                  <h2 className="font-display text-2xl text-[var(--ink-primary)]">Your Application Pipeline &amp; My Packs</h2>
                  <p className="text-xs text-[var(--ink-muted)]">Search saved packs by company, role title, or date window and use your free 30-day revision.</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    aria-label="Filter My Packs by company or role"
                    value={packSearchQuery}
                    onChange={(e) => setPackSearchQuery(e.target.value)}
                    placeholder="Filter My Packs (company or role)..."
                    className="ledger-input w-52 py-1.5"
                  />
                  <select
                    aria-label="Filter My Packs by date window"
                    value={packDateFilter}
                    onChange={(e) => setPackDateFilter(e.target.value as "all" | "7d" | "30d")}
                    className="ledger-input w-auto py-1.5"
                  >
                    <option value="all" className="bg-ink-900">All Dates</option>
                    <option value="7d" className="bg-ink-900">Last 7 Days</option>
                    <option value="30d" className="bg-ink-900">Last 30 Days</option>
                  </select>
                  {applications.some((a) => a.status === "preparing" || a.status === "analyzing") && (
                    <div className="flex items-center gap-2 font-mono text-[11px] font-semibold text-[var(--accent-brass)] border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 px-3 py-1 rounded-control">
                      <span className="w-2 h-2 rounded-full bg-[var(--accent-brass)] animate-ping" />
                      <span>Synthesizing assets...</span>
                    </div>
                  )}
                  <span className="font-mono text-xs tabular-nums text-[var(--ink-muted)]">{applications.length} packs</span>
                </div>
              </div>

              {applications.length === 0 ? (
                <div className="text-center py-12 ledger-panel rounded-panel">
                  <p className="text-[var(--ink-muted)] text-xs">No applications analyzed yet. Search live vacancies above to build a pack.</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {applications
                    .filter((app) => {
                      const q = packSearchQuery.trim().toLowerCase();
                      if (q) {
                        const title = (app.job_posting?.job_title || "").toLowerCase();
                        const comp = (app.job_posting?.company_name || "").toLowerCase();
                        if (!title.includes(q) && !comp.includes(q)) return false;
                      }
                      if (packDateFilter !== "all") {
                        const refStr = app.unlocked_at || app.created_at;
                        const ageDays = (Date.now() - new Date(refStr).getTime()) / (1000 * 60 * 60 * 24);
                        if (packDateFilter === "7d" && ageDays > 7) return false;
                        if (packDateFilter === "30d" && ageDays > 30) return false;
                      }
                      return true;
                    })
                    .map((app) => {
                    const displayFitScore = app.job_fit_score ?? app.fit_score;
                    const isAppScored =
                      app.score_status !== "insufficient_data" &&
                      typeof displayFitScore === "number" &&
                      Number.isFinite(displayFitScore);
                    const clampedFitScore = isAppScored
                      ? Math.max(0, Math.min(100, Math.round(displayFitScore)))
                      : 0;
                    const appAtsCoverage = app.ats_keyword_coverage ?? app.tailored_ats_score;
                    const hasAppCoverage =
                      app.score_status !== "insufficient_data" &&
                      typeof appAtsCoverage === "number" &&
                      Number.isFinite(appAtsCoverage);
                    const radius = 22;
                    const circumference = 2 * Math.PI * radius;
                    const ringColor = !isAppScored
                      ? "stroke-[var(--border-hairline-strong)]"
                      : clampedFitScore >= 80
                        ? "stroke-[var(--status-verified)]"
                        : clampedFitScore >= 60
                          ? "stroke-[var(--accent-brass)]"
                          : "stroke-[var(--status-critical)]";
                    const followupDue = isAppFollowupDue(app);
                    const trackerStatus = app.application_status || "unlocked";

                    return (
                      <article
                        key={app.id}
                        className={`ledger-panel p-5 rounded-panel flex flex-col md:flex-row md:items-center justify-between gap-5 ${
                          followupDue ? "border-[var(--accent-brass)]/50" : ""
                        }`}
                      >
                        <div className="flex items-start sm:items-center gap-4 flex-1">
                          <div
                            className="relative w-14 h-14 shrink-0 flex items-center justify-center"
                            aria-label={isAppScored ? `Job Fit ${clampedFitScore}%` : "Insufficient data"}
                            title={isAppScored ? `Job Fit: ${clampedFitScore}%` : "Insufficient data"}
                          >
                            <svg className="w-full h-full transform -rotate-90" viewBox="0 0 56 56">
                              <circle cx="28" cy="28" r={radius} stroke="oklch(0.945 0.011 85 / 0.1)" strokeWidth="4.5" fill="transparent" />
                              <circle
                                cx="28"
                                cy="28"
                                r={radius}
                                className={ringColor}
                                strokeWidth="4.5"
                                strokeDasharray={circumference}
                                strokeDashoffset={isAppScored ? circumference - (clampedFitScore / 100) * circumference : 0}
                                strokeLinecap="round"
                                fill="transparent"
                              />
                            </svg>
                            <span
                              className={`absolute font-mono font-semibold tabular-nums ${
                                isAppScored ? "text-xs text-[var(--ink-primary)]" : "text-[10px] text-[var(--ink-muted)]"
                              }`}
                            >
                              {isAppScored ? `${clampedFitScore}%` : "N/A"}
                            </span>
                          </div>

                          <div className="space-y-1.5 flex-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <h3 className="font-semibold text-[var(--ink-primary)] text-sm">{app.job_posting?.job_title}</h3>
                              <span className="text-xs text-[var(--ink-muted)]">at {app.job_posting?.company_name}</span>
                              {isAppScored ? (
                                <span className="font-mono text-[10px] px-2 py-0.5 rounded-control border hairline bg-[var(--surface-recessed)] text-[var(--ink-primary)] tabular-nums">
                                  Job Fit: {clampedFitScore}%
                                  {hasAppCoverage ? ` · ATS Coverage: ${Math.round(appAtsCoverage)}%` : ""}
                                </span>
                              ) : (
                                <span className="font-mono text-[10px] px-2 py-0.5 rounded-control border hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)]">
                                  Insufficient data
                                </span>
                              )}
                              <span className="font-mono text-[10px] px-2 py-0.5 rounded-control border hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)] uppercase">
                                {app.status.replace("_", " ")}
                              </span>

                              {app.is_unlocked && (
                                <span className="font-mono text-[10px] px-2 py-0.5 rounded-control font-semibold uppercase bg-[var(--status-verified)]/10 text-[var(--status-verified)] border border-[var(--status-verified)]/30">
                                  UNLOCKED
                                </span>
                              )}

                              {followupDue && (
                                <span className="font-mono text-[10px] px-2 py-0.5 rounded-control font-semibold bg-[var(--accent-brass)]/15 text-[var(--accent-brass)] border border-[var(--accent-brass)]/35">
                                  Day-3 Follow-Up Due
                                </span>
                              )}

                              {(() => {
                                if (app.status !== "outreach_sent") return null;
                                const sentAtStr = app.line_manager_info?.outreach_sent_at || app.created_at;
                                const sentAt = new Date(sentAtStr).getTime();
                                const diffDays = Math.floor((Date.now() - sentAt) / (1000 * 60 * 60 * 24));
                                if (diffDays >= 5) {
                                  return (
                                    <span className="font-mono text-[10px] px-2 py-0.5 rounded-control font-semibold bg-[var(--status-critical)]/15 text-[var(--status-critical)] border border-[var(--status-critical)]/35">
                                      Follow-up Needed ({diffDays}d)
                                    </span>
                                  );
                                }
                                return (
                                  <span className="font-mono text-[10px] px-2 py-0.5 rounded-control bg-[var(--status-verified)]/10 text-[var(--status-verified)] border border-[var(--status-verified)]/30 tabular-nums">
                                    Outreach Sent ({diffDays}d ago · bump in {5 - diffDays}d)
                                  </span>
                                );
                              })()}
                            </div>

                            <div className="flex flex-wrap gap-1.5 pt-1">
                              {app.matched_skills?.slice(0, 5).map((s) => (
                                <span key={s} className="font-mono text-[10px] bg-[var(--status-verified)]/10 text-[var(--status-verified)] px-2 py-0.5 rounded-control border border-[var(--status-verified)]/25">
                                  + {s}
                                </span>
                              ))}
                              {app.missing_skills?.slice(0, 3).map((s) => (
                                <span key={s} className="font-mono text-[10px] bg-[var(--status-critical)]/10 text-[var(--status-critical)] px-2 py-0.5 rounded-control border border-[var(--status-critical)]/25">
                                  - {s}
                                </span>
                              ))}
                            </div>

                            {app.is_unlocked && (
                              <div className="flex flex-wrap items-center gap-1.5 pt-2">
                                {(
                                  [
                                    { id: "unlocked", label: "Unlocked" },
                                    { id: "applied", label: "Mark as Applied" },
                                    { id: "followup_sent", label: "Follow-Up Sent" },
                                    { id: "interview", label: "Interview" },
                                    { id: "offer", label: "Offer" },
                                  ] as const
                                ).map((st) => (
                                  <button
                                    key={st.id}
                                    type="button"
                                    disabled={updatingStatusId === app.id}
                                    onClick={() => handleUpdatePipelineStatus(app.id, st.id)}
                                    className={`px-2.5 py-0.5 rounded-control font-mono text-[10px] font-semibold border cursor-pointer transition-colors duration-150 ${
                                      trackerStatus === st.id
                                        ? "bg-[var(--accent-brass)] text-ink-950 border-[var(--accent-brass)]"
                                        : st.id === "followup_sent" && followupDue
                                        ? "border-[var(--accent-brass)]/50 text-[var(--accent-brass)]"
                                        : "hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                                    }`}
                                  >
                                    {st.id === "followup_sent" && followupDue && trackerStatus !== "followup_sent"
                                      ? "Follow-Up Due"
                                      : st.label}
                                  </button>
                                ))}
                                {followupDue && (
                                  <a
                                    href={buildDay3FollowUpGmailUrl(app)}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="brass-cta !px-2.5 !py-0.5 text-[10px]"
                                  >
                                    Send Day-3 Follow-Up in Gmail ↗
                                  </a>
                                )}
                              </div>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          {app.status === "preparing" || app.status === "analyzing" ? (
                            <div className="w-48 ledger-recessed p-2.5 rounded-control text-center space-y-1.5">
                              <div className="flex items-center justify-center gap-1.5">
                                <span className="w-2.5 h-2.5 border-2 border-[var(--accent-brass)] border-t-transparent rounded-full animate-spin" />
                                <span className="font-mono text-[11px] font-semibold text-[var(--accent-brass)]">
                                  {app.status === "analyzing" ? "Bot 3 analyzing..." : "Bot 4 writing..."}
                                </span>
                              </div>
                              <div className="w-full bg-[var(--surface-elevated)] h-1 rounded-full overflow-hidden">
                                <div className="bg-[var(--accent-brass)] h-full w-2/3 animate-pulse" />
                              </div>
                            </div>
                          ) : app.status === "package_ready" || app.status === "outreach_sent" ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                onClick={() => router.push(`/simulator?application_id=${app.id}&autostart=1`)}
                                className="slate-ghost"
                              >
                                <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><line x1="12" x2="12" y1="19" y2="22" /></svg>
                                <span>Voice Mock Interview</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => viewDetail(app.id)}
                                className="brass-cta"
                              >
                                <span>View Package</span>
                              </button>
                              {app.is_unlocked && (() => {
                                const revCount = app.revision_count || 0;
                                const refStr = app.unlocked_at || app.created_at;
                                const ageDays = (Date.now() - new Date(refStr).getTime()) / (1000 * 60 * 60 * 24);
                                const freeRevAvailable = isAdmin || (ageDays <= 30 && revCount < 1);
                                return (
                                  <button
                                    type="button"
                                    disabled={revisingAppId === app.id}
                                    onClick={() => handleReviseApplication(app.id)}
                                    className="slate-ghost"
                                  >
                                    {revisingAppId === app.id
                                      ? "Revising Pack..."
                                      : freeRevAvailable
                                      ? "Revise Free (30d)"
                                      : "Revise Pack (10 Credits)"}
                                  </button>
                                );
                              })()}
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handlePrepare(app.id)}
                              disabled={preparingId === app.id}
                              className="brass-cta"
                            >
                              Generate Package
                            </button>
                          )}
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          </div>
        )}

        {/* Tab 2: Community View */}
        {mainTab === "community" && (
          <div className="space-y-6">
            <div className="ledger-panel p-5 sm:p-6 rounded-panel flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1">
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-brass)]">
                  Community Job Feed &amp; Verified Reviews
                </span>
                <h3 className="font-display text-2xl text-[var(--ink-primary)]">GCC Community Board</h3>
                <p className="text-xs text-[var(--ink-muted)] max-w-xl">
                  Browse peer-shared openings across UAE, KSA, and Qatar, or share your verified career experience below.
                </p>
              </div>
              <Link href="/community" className="brass-cta shrink-0">
                Open Full Community Job Board
              </Link>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              {/* Write a Review Form */}
              <form
                onSubmit={handleCreateReview}
                className="lg:col-span-5 ledger-panel p-5 sm:p-6 rounded-panel space-y-4"
              >
                <div>
                  <h4 className="text-sm font-bold text-[var(--ink-primary)]">Write a Review (1-5 Stars)</h4>
                  <p className="text-xs text-[var(--ink-muted)] mt-0.5">
                    Help fellow GCC candidates with transparent role-fit and interview feedback.
                  </p>
                </div>

                {reviewFeedback && (
                  <div
                    className={`px-3.5 py-2.5 rounded-control text-xs font-medium border ${
                      reviewFeedback.type === "success"
                        ? "bg-[var(--status-verified)]/10 border-[var(--status-verified)]/35 text-[var(--status-verified)]"
                        : "bg-[var(--status-critical)]/10 border-[var(--status-critical)]/35 text-[var(--status-critical)]"
                    }`}
                  >
                    {reviewFeedback.text}
                  </div>
                )}

                <div className="space-y-1.5">
                  <label className="block font-mono text-[11px] font-semibold text-[var(--ink-muted)]">Star Rating</label>
                  <div className="flex items-center gap-1.5">
                    {[1, 2, 3, 4, 5].map((star) => (
                      <button
                        key={star}
                        type="button"
                        onClick={() => setReviewRating(star)}
                        aria-label={`Rate ${star} stars`}
                        className="p-1 rounded-control hover:bg-white/5 transition-colors cursor-pointer"
                      >
                        <svg
                          className={`w-5 h-5 ${
                            star <= reviewRating
                              ? "fill-[var(--accent-brass)] text-[var(--accent-brass)]"
                              : "fill-white/10 text-white/10"
                          }`}
                          viewBox="0 0 20 20"
                          fill="currentColor"
                        >
                          <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                        </svg>
                      </button>
                    ))}
                    <span className="font-mono text-xs font-semibold tabular-nums text-[var(--ink-primary)] ml-1">{reviewRating} / 5</span>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="review-display-name" className="block font-mono text-[11px] font-semibold text-[var(--ink-muted)] mb-1">Display Name</label>
                    <input
                      id="review-display-name"
                      type="text"
                      value={reviewDisplayName}
                      onChange={(e) => setReviewDisplayName(e.target.value)}
                      placeholder="e.g. Amina K."
                      maxLength={80}
                      className="ledger-input"
                    />
                  </div>
                  <div>
                    <label htmlFor="review-city" className="block font-mono text-[11px] font-semibold text-[var(--ink-muted)] mb-1">City</label>
                    <input
                      id="review-city"
                      type="text"
                      value={reviewCity}
                      onChange={(e) => setReviewCity(e.target.value)}
                      placeholder="Dubai, Riyadh, Doha"
                      required
                      maxLength={80}
                      className="ledger-input"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="review-target-role" className="block font-mono text-[11px] font-semibold text-[var(--ink-muted)] mb-1">Target Role</label>
                  <input
                    id="review-target-role"
                    type="text"
                    value={reviewTargetRole}
                    onChange={(e) => setReviewTargetRole(e.target.value)}
                    placeholder="e.g. Product Manager, Sales Executive"
                    required
                    maxLength={120}
                    className="ledger-input"
                  />
                </div>

                <div>
                  <label htmlFor="review-comment" className="block font-mono text-[11px] font-semibold text-[var(--ink-muted)] mb-1">Your Review</label>
                  <textarea
                    id="review-comment"
                    rows={4}
                    value={reviewComment}
                    onChange={(e) => setReviewComment(e.target.value)}
                    placeholder="Share how ATS tailoring, HR contacts, or mock interviews helped your GCC search..."
                    required
                    minLength={10}
                    maxLength={2000}
                    className="ledger-input resize-y"
                  />
                </div>

                <div className="ledger-recessed p-3 rounded-control border-[var(--accent-brass)]/30 text-[11px] text-[var(--ink-muted)]">
                  Community Guideline: Share constructive career insights only and do not defame specific companies or recruiters.
                </div>

                <button
                  type="submit"
                  disabled={submittingReview}
                  className="brass-cta w-full py-2.5"
                >
                  {submittingReview ? "Publishing Review..." : "Publish Verified Review"}
                </button>
              </form>

              {/* Verified Community Reviews & Comments Feed */}
              <div className="lg:col-span-7 space-y-4">
                <div className="flex items-center justify-between px-1">
                  <h4 className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--ink-primary)] tabular-nums">
                    Verified Candidate Reviews ({reviews.length})
                  </h4>
                  <Link href="/match" className="font-mono text-xs text-[var(--accent-brass)] hover:underline">
                    View Public Showcase
                  </Link>
                </div>

                {loadingReviews ? (
                  <div className="ledger-panel p-8 rounded-panel text-center text-xs text-[var(--ink-muted)]">
                    Loading verified community reviews...
                  </div>
                ) : reviews.length === 0 ? (
                  <div className="ledger-panel p-8 rounded-panel text-center space-y-2">
                    <p className="text-sm font-bold text-[var(--ink-primary)]">No reviews yet</p>
                    <p className="text-xs text-[var(--ink-muted)]">
                      Be the first candidate to share your GCC application experience on the left.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {reviews.map((rev) => {
                      const isExpanded = Boolean(expandedReviews[rev.id]);
                      const comments = rev.comments || [];
                      return (
                        <article
                          key={rev.id}
                          className="ledger-panel p-5 rounded-panel space-y-3"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div className="space-y-1 min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-sm font-bold text-[var(--ink-primary)]">{rev.display_name}</span>
                                <span className="px-2 py-0.5 rounded-control font-mono text-[10px] border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 text-[var(--accent-brass)]">
                                  {rev.target_role}
                                </span>
                                <span className="px-2 py-0.5 rounded-control font-mono text-[10px] border hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)]">
                                  {rev.city}
                                </span>
                                {rev.is_featured && (
                                  <span className="px-2 py-0.5 rounded-control font-mono text-[10px] bg-[var(--status-verified)]/10 text-[var(--status-verified)] border border-[var(--status-verified)]/30">
                                    Featured
                                  </span>
                                )}
                              </div>
                              <div className="flex items-center gap-1" aria-label={`${rev.rating} out of 5 stars`}>
                                {[1, 2, 3, 4, 5].map((star) => (
                                  <svg
                                    key={star}
                                    className={`w-3.5 h-3.5 ${
                                      star <= rev.rating
                                        ? "fill-[var(--accent-brass)] text-[var(--accent-brass)]"
                                        : "fill-white/10 text-white/10"
                                    }`}
                                    viewBox="0 0 20 20"
                                    fill="currentColor"
                                  >
                                    <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                                  </svg>
                                ))}
                                <span className="font-mono text-[11px] tabular-nums text-[var(--ink-muted)] ml-1">
                                  {new Date(rev.created_at).toLocaleDateString()}
                                </span>
                              </div>
                            </div>

                            <button
                              type="button"
                              onClick={() =>
                                setExpandedReviews((prev) => ({ ...prev, [rev.id]: !isExpanded }))
                              }
                              className="slate-ghost font-mono text-[11px] tabular-nums"
                            >
                              {isExpanded
                                ? `Hide Replies (${comments.length})`
                                : `Replies (${comments.length})`}
                            </button>
                          </div>

                          <p className="text-xs text-[var(--ink-muted)] leading-relaxed whitespace-pre-line">
                            {rev.comment_text}
                          </p>

                          {isExpanded && (
                            <div className="pt-3 border-t hairline space-y-3">
                              {comments.length > 0 ? (
                                <div className="space-y-2">
                                  {comments.map((c) => (
                                    <div
                                      key={c.id}
                                      className="p-3 rounded-control ledger-recessed space-y-1"
                                    >
                                      <div className="flex flex-wrap items-center justify-between gap-2">
                                        <div className="flex items-center gap-1.5">
                                          <span className="text-[11px] font-bold text-[var(--ink-primary)]">
                                            {c.display_name}
                                          </span>
                                          {c.role_badge && (
                                            <span className="px-2 py-0.5 rounded-control font-mono text-[9px] bg-[var(--accent-brass)]/10 text-[var(--accent-brass)] border border-[var(--accent-brass)]/30">
                                              {c.role_badge}
                                            </span>
                                          )}
                                        </div>
                                        <span className="font-mono text-[10px] tabular-nums text-[var(--ink-muted)]">
                                          {new Date(c.created_at).toLocaleDateString()}
                                        </span>
                                      </div>
                                      <p className="text-xs text-[var(--ink-muted)]">{c.comment_text}</p>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <p className="text-[11px] text-[var(--ink-muted)]">
                                  No replies yet. Start a helpful discussion below.
                                </p>
                              )}

                              <form
                                onSubmit={(e) => handleCreateReviewReply(e, rev.id)}
                                className="flex flex-col sm:flex-row gap-2"
                              >
                                <input
                                  type="text"
                                  value={replyDrafts[rev.id] || ""}
                                  onChange={(e) =>
                                    setReplyDrafts((prev) => ({ ...prev, [rev.id]: e.target.value }))
                                  }
                                  placeholder="Write a helpful reply (no defamation)..."
                                  maxLength={800}
                                  className="ledger-input flex-1"
                                />
                                <button
                                  type="submit"
                                  disabled={submittingReplyId === rev.id}
                                  className="brass-cta shrink-0"
                                >
                                  {submittingReplyId === rev.id ? "Posting..." : "Post Reply"}
                                </button>
                              </form>
                            </div>
                          )}
                        </article>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Tab 3: Analytics View (Live Pipeline Telemetry — zero fabricated figures) */}
        {mainTab === "analytics" && (() => {
          const scored = applications.filter((a) => {
            if (a.score_status === "insufficient_data") return false;
            const scoreVal = a.job_fit_score ?? a.fit_score;
            return typeof scoreVal === "number" && Number.isFinite(scoreVal);
          });
          const avgScore = scored.length > 0
            ? `${Math.round(scored.reduce((acc, item) => acc + ((item.job_fit_score ?? item.fit_score) ?? 0), 0) / scored.length)}%`
            : "Insufficient data";
          const unlockedManagersCount = applications.filter((a) => a.has_unlocked_manager).length;
          const readyPacksCount = applications.filter((a) => a.status === "package_ready" || a.status === "outreach_sent").length;
          const outreachSentCount = applications.filter((a) => a.status === "outreach_sent" || a.application_status === "applied" || a.application_status === "interview" || a.application_status === "offer").length;

          return (
            <section aria-label="Pipeline telemetry" className="space-y-4">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-px overflow-hidden rounded-panel border hairline bg-[var(--border-hairline)]">
                <div className="bg-[var(--surface-elevated)] p-5 space-y-1">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
                    Mean Job Fit
                  </span>
                  <div className={`font-mono font-semibold tabular-nums ${scored.length > 0 ? "text-3xl text-[var(--status-verified)]" : "text-lg text-[var(--ink-muted)]"}`}>
                    {avgScore}
                  </div>
                  <p className="text-xs text-[var(--ink-muted)]">
                    Across {scored.length} scored role{scored.length === 1 ? "" : "s"}
                  </p>
                </div>

                <div className="bg-[var(--surface-elevated)] p-5 space-y-1">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
                    Unlocked Managers
                  </span>
                  <div className="font-mono text-3xl font-semibold tabular-nums text-[var(--accent-brass)]">
                    {unlockedManagersCount}
                  </div>
                  <p className="text-xs text-[var(--ink-muted)]">Direct hiring contacts resolved</p>
                </div>

                <div className="bg-[var(--surface-elevated)] p-5 space-y-1">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
                    Ready Packs
                  </span>
                  <div className="font-mono text-3xl font-semibold tabular-nums text-[var(--ink-primary)]">
                    {readyPacksCount}
                  </div>
                  <p className="text-xs text-[var(--ink-muted)]">White-label bundles compiled</p>
                </div>

                <div className="bg-[var(--surface-elevated)] p-5 space-y-1">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
                    Active Dispatches
                  </span>
                  <div className="font-mono text-3xl font-semibold tabular-nums text-[var(--ink-primary)]">
                    {outreachSentCount}
                  </div>
                  <p className="text-xs text-[var(--ink-muted)]">Applied or outreach logged</p>
                </div>
              </div>
            </section>
          );
        })()}
      </main>

      {/* PAGE 4: PACKAGE MODAL (OVERLAY) */}
      {selectedApp && (() => {
        const isPackageReady =
          selectedApp.status === "package_ready" || selectedApp.status === "outreach_sent";
        const isPreparingOrAnalyzing =
          selectedApp.status === "preparing" || selectedApp.status === "analyzing";

        return (
          <div
            role="dialog"
            aria-modal="true"
            aria-label={`${selectedApp.job_posting?.job_title || "Target Application"} Package`}
            onClick={(e) => {
              if (e.target === e.currentTarget) setSelectedApp(null);
            }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4 overflow-y-auto"
          >
            <div className="ledger-panel rounded-panel max-w-4xl w-full max-h-[90vh] flex flex-col shadow-room overflow-y-auto">
              {/* Modal Header */}
              <div className="px-6 py-4 border-b hairline flex items-center justify-between bg-[var(--surface-recessed)]">
                <div>
                  <h2 className="text-base font-bold text-[var(--ink-primary)]">
                    {selectedApp.job_posting?.job_title || "Target Application"} Package
                  </h2>
                  <p className="font-mono text-[11px] text-[var(--ink-muted)]">
                    {selectedApp.job_posting?.company_name} · Synthesized by Prep Engine
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedApp(null)}
                  className="slate-ghost !px-2.5 !py-1"
                >
                  Close
                </button>
              </div>

              {/* Sliding Underline Tabs */}
              <div className="flex flex-wrap border-b hairline px-4 sm:px-6 bg-[var(--surface-elevated)] gap-2 sm:gap-3">
                {selectedApp.assets?.map((asset) => (
                  <button
                    key={asset.asset_type}
                    type="button"
                    onClick={() => setActiveAssetTab(asset.asset_type)}
                    className={`py-3 px-2.5 text-xs font-semibold border-b-2 transition-colors duration-150 capitalize whitespace-nowrap cursor-pointer ${
                      activeAssetTab === asset.asset_type
                        ? "border-[var(--accent-brass)] text-[var(--accent-brass)] font-bold"
                        : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                    }`}
                  >
                    {asset.asset_type === "cv" && "CV"}
                    {asset.asset_type === "cover_letter" && "Cover Letter"}
                    {asset.asset_type === "prep_pack" && "Prep & Simulator"}
                    {asset.asset_type === "brief" && "Role Brief"}
                    {typeof asset.ats_score === "number" && Number.isFinite(asset.ats_score) && ` (${Math.round(asset.ats_score)}%)`}
                  </button>
                ))}

                <button
                  key="direct_contact"
                  type="button"
                  onClick={() => setActiveAssetTab("direct_contact")}
                  className={`py-3 px-2.5 text-xs font-semibold border-b-2 transition-colors duration-150 flex items-center gap-1.5 whitespace-nowrap cursor-pointer ${
                    activeAssetTab === "direct_contact"
                      ? "border-[var(--accent-brass)] text-[var(--accent-brass)] font-bold"
                      : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                  }`}
                >
                  <span>Line Manager</span>
                  {!selectedApp.has_unlocked_manager && !managerUnlocked && (
                    <span className="font-mono text-[10px] border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 text-[var(--accent-brass)] px-1.5 py-0.5 rounded-control uppercase ml-1">
                      {isAdmin ? "Free" : contactCreditsLeft > 0 ? "1 Contact" : "10 AED"}
                    </span>
                  )}
                </button>

                {(selectedApp.has_unlocked_manager ||
                  (managerUnlocked &&
                    managerUnlocked.contact_status !== "no_verified_contact_found" &&
                    Boolean(managerUnlocked.name)) ||
                  (selectedApp.line_manager_info?.contact_status !== "no_verified_contact_found" &&
                    Boolean(selectedApp.line_manager_info?.name) &&
                    Boolean(selectedApp.line_manager_info?.linkedin_url))) && (
                  <button
                    key="outreach_sniper"
                    type="button"
                    onClick={() => setActiveAssetTab("outreach")}
                    className={`py-3 px-2.5 text-xs font-semibold border-b-2 transition-colors duration-150 flex items-center gap-1.5 whitespace-nowrap cursor-pointer ${
                      activeAssetTab === "outreach"
                        ? "border-[var(--status-verified)] text-[var(--status-verified)] font-bold"
                        : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                    }`}
                  >
                    <span>Outreach</span>
                    <span className="font-mono text-[10px] border border-[var(--status-verified)]/35 bg-[var(--status-verified)]/10 text-[var(--status-verified)] px-1.5 py-0.5 rounded-control uppercase ml-1">
                      Direct
                    </span>
                  </button>
                )}
              </div>

              {/* Modal Body */}
              <div className="p-6 flex-1 overflow-y-auto bg-[var(--surface-base)] space-y-6">
                {/* Status Polling Banner */}
                {isPreparingOrAnalyzing && (
                  <div className="ledger-panel border-[var(--accent-brass)]/40 p-4 rounded-panel flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <span className="w-5 h-5 border-2 border-[var(--accent-brass)] border-t-transparent rounded-full animate-spin shrink-0" />
                      <div>
                        <p className="text-xs font-bold text-[var(--ink-primary)]">
                          Synthesizing your customized application assets...
                        </p>
                        <p className="text-[11px] text-[var(--ink-muted)]">
                          Polling every 3 seconds. Assets and email dispatch unlock automatically on completion.
                        </p>
                      </div>
                    </div>
                    <span className="font-mono text-[10px] font-semibold bg-[var(--accent-brass)]/15 text-[var(--accent-brass)] px-2.5 py-1 rounded-control uppercase">
                      {selectedApp.status}
                    </span>
                  </div>
                )}

                {/* Empty state while preparing */}
                {(!selectedApp.assets || selectedApp.assets.length === 0) && isPreparingOrAnalyzing && activeAssetTab !== "direct_contact" && (
                  <div className="text-center py-16 ledger-panel rounded-panel space-y-3">
                    <div className="w-9 h-9 border-2 border-[var(--accent-brass)] border-t-transparent rounded-full animate-spin mx-auto" />
                    <p className="text-xs font-semibold text-[var(--ink-primary)]">Generating tailored CV, Cover Letter, and STAR Prep Pack...</p>
                    <p className="text-[11px] text-[var(--ink-muted)]">Auto-refreshing until synthesis completes.</p>
                  </div>
                )}
              {/* Direct Contact Tab */}
              {activeAssetTab === "direct_contact" && (() => {
                const companyLabel = selectedApp.job_posting?.company_name || "the company";
                const roleLabel = selectedApp.job_posting?.job_title || "the open role";
                const activeRecord = managerUnlocked || selectedApp.line_manager_info || managerPreview;
                const activeRecordAny = activeRecord as Record<string, any> | null;
                const contactUnavailable =
                  activeRecordAny?.contact_status === "no_verified_contact_found" ||
                  (activeRecordAny != null && !activeRecordAny.name && !activeRecordAny.manager_name);

                if (contactUnavailable && activeRecordAny) {
                  const tier = activeRecordAny.verification_tier as string | undefined;
                  const searchUrl =
                    activeRecordAny.linkedin_search_url ||
                    `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
                      `${activeRecordAny.title || ""} ${companyLabel}`.trim()
                    )}`;
                  const careersUrl = activeRecordAny.official_careers_url || null;
                  const wasRefunded = Boolean(managerUnlocked?.credit_refunded || activeRecordAny.credit_refunded);
                  const tierBadge =
                    tier === "domain_mx_only"
                      ? "Domain MX active — mailbox unverified"
                      : "Unavailable — no verified contact found";

                  return (
                    <div className="space-y-5 max-w-2xl mx-auto">
                      <div className="ledger-panel rounded-panel p-6 space-y-4">
                        <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                          <span className="text-[var(--ink-primary)] bg-[var(--surface-recessed)] border hairline px-2.5 py-0.5 rounded-control uppercase font-semibold">
                            No Verified Contact Found
                          </span>
                          <span className="text-[var(--accent-brass)] bg-[var(--accent-brass)]/10 border border-[var(--accent-brass)]/30 px-2.5 py-0.5 rounded-control uppercase font-semibold">
                            {tierBadge}
                          </span>
                        </div>

                        <div className="space-y-1.5">
                          <h3 className="text-base font-bold text-[var(--ink-primary)]">
                            No verified decision-maker contact found at {companyLabel}
                          </h3>
                          <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                            {tier === "domain_mx_only"
                              ? `DNS MX records are active for ${companyLabel}, which proves active domain mail routing only — NOT that any specific person or mailbox exists.`
                              : `We did not find a source-verified contact or profile for ${roleLabel} at ${companyLabel}.`}
                          </p>
                        </div>

                        {wasRefunded && (
                          <div className="rounded-control border border-[var(--status-verified)]/35 bg-[var(--status-verified)]/10 px-3.5 py-2.5 text-xs font-medium text-[var(--status-verified)]">
                            No verified contact found — your contact credit was automatically restored.
                          </div>
                        )}

                        <div className="flex flex-wrap items-center gap-2.5 pt-2">
                          {careersUrl && (
                            <a
                              href={careersUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="slate-ghost"
                            >
                              Official Careers Page ↗
                            </a>
                          )}
                          <a
                            href={searchUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="brass-cta"
                          >
                            Find Decision-Makers on LinkedIn ↗
                          </a>
                        </div>
                      </div>
                    </div>
                  );
                }

                // Check if unlocked verified/inferred contact has real person details
                const isPaid = Boolean(
                  (managerUnlocked && managerUnlocked.contact_status !== "no_verified_contact_found" && managerUnlocked.name) ||
                  (selectedApp.has_unlocked_manager && selectedApp.line_manager_info?.name && selectedApp.line_manager_info?.contact_status !== "no_verified_contact_found")
                );

                const activeUnlocked = managerUnlocked || (
                  selectedApp.has_unlocked_manager && selectedApp.line_manager_info?.name
                    ? {
                        name: selectedApp.line_manager_info.name,
                        title: selectedApp.line_manager_info.title,
                        linkedin_url: selectedApp.line_manager_info.linkedin_url || null,
                        linkedin_search_url: selectedApp.line_manager_info.linkedin_search_url || null,
                        official_careers_url: selectedApp.line_manager_info.official_careers_url || null,
                        email: selectedApp.line_manager_info.email || null,
                        verification_tier: selectedApp.line_manager_info.verification_tier || null,
                        mx_valid: selectedApp.line_manager_info.mx_valid ?? null,
                        mx_status_label: selectedApp.line_manager_info.mx_status_label || null,
                        email_pattern: selectedApp.line_manager_info.email_pattern || null,
                        verification_status: selectedApp.line_manager_info.verification_status || null,
                        drafted_message: draftedMessage || "",
                        followup_message: null,
                        is_fallback: Boolean(selectedApp.line_manager_info.is_fallback),
                      }
                    : null
                );

                const previewInfo =
                  managerPreview && managerPreview.name
                    ? managerPreview
                    : (selectedApp.line_manager_info && selectedApp.line_manager_info.name
                        ? {
                            name: selectedApp.line_manager_info.name,
                            title: selectedApp.line_manager_info.title,
                            is_fallback: Boolean(selectedApp.line_manager_info.is_fallback),
                            note: selectedApp.line_manager_info.note || (selectedApp.line_manager_info.is_fallback ? "(Fallback: Executive level)" : null),
                          }
                        : null);

                // Unlocked real contact card
                if (isPaid && activeUnlocked?.name) {
                  const linkedInPeopleUrl =
                    activeUnlocked.linkedin_search_url ||
                    `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
                      `${activeUnlocked.title || ""} ${companyLabel}`.trim()
                    )}`;
                  const hasEmail = activeUnlocked.verification_tier === "source_verified" && Boolean(activeUnlocked.email?.trim());
                  const hasProfileUrl = Boolean(activeUnlocked.linkedin_url && activeUnlocked.linkedin_url.trim());
                  const tierLabel =
                    activeUnlocked.verification_tier === "source_verified"
                      ? "Source Verified"
                      : activeUnlocked.verification_tier === "inferred_unverified"
                        ? "Pattern Inferred — Unverified"
                        : activeUnlocked.verification_tier === "domain_mx_only"
                          ? "Domain MX active — mailbox unverified"
                          : "Unverified Contact";
                  const tierBadgeClass =
                    activeUnlocked.verification_tier === "source_verified"
                      ? "text-[var(--status-verified)] bg-[var(--status-verified)]/10 border-[var(--status-verified)]/30"
                      : "text-[var(--accent-brass)] bg-[var(--accent-brass)]/10 border-[var(--accent-brass)]/30";
                  const outreachText =
                    (activeUnlocked as any).drafted_message ||
                    draftedMessage ||
                    `Hi ${(activeUnlocked.name || "there").split(" ")[0]}, saw ${companyLabel} is hiring for ${roleLabel}. Would love to connect for a quick 15-minute chat next week.`;
                  const emailSubject = `quick note re: ${roleLabel} at ${companyLabel}`;
                  const directGmailUrl = hasEmail
                    ? `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
                        activeUnlocked.email || ""
                      )}&su=${encodeURIComponent(emailSubject)}&body=${encodeURIComponent(outreachText)}`
                    : "";
                  const day3Text =
                    (activeUnlocked as any).followup_message ||
                    `Hey ${(activeUnlocked.name || "there").split(" ")[0]}, quick bump on my note below in case it got buried. Still very keen on helping ${companyLabel} with ${roleLabel} - happy to share a brief overview this week.`;
                  const day3GmailUrl = hasEmail
                    ? `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
                        activeUnlocked.email || ""
                      )}&su=${encodeURIComponent(`Re: ${emailSubject}`)}&body=${encodeURIComponent(day3Text)}`
                    : "";

                  return (
                    <div className="space-y-5 max-w-2xl mx-auto">
                      <div className="ledger-panel rounded-panel p-6 space-y-4">
                        <div className="pb-3 border-b hairline flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                              <span className={`border px-2 py-0.5 rounded-control uppercase font-semibold ${tierBadgeClass}`}>
                                {tierLabel}
                              </span>
                              {activeUnlocked.mx_valid === true && (
                                <span className="text-[var(--accent-brass)] bg-[var(--accent-brass)]/10 border border-[var(--accent-brass)]/30 px-2 py-0.5 rounded-control font-semibold">
                                  {activeUnlocked.verification_tier === "source_verified"
                                    ? (activeUnlocked.mx_status_label || "Domain MX active")
                                    : "Domain MX active — mailbox unverified"}
                                </span>
                              )}
                              {activeUnlocked.email_pattern && (
                                <span className="text-[var(--ink-muted)] bg-[var(--surface-recessed)] border hairline px-2 py-0.5 rounded-control">
                                  Pattern: {activeUnlocked.email_pattern}
                                </span>
                              )}
                            </div>
                            <h3 className="text-base font-bold text-[var(--ink-primary)] mt-2">{activeUnlocked.name}</h3>
                            <p className="text-xs text-[var(--ink-muted)]">{activeUnlocked.title} at {companyLabel}</p>
                          </div>

                          <div className="flex flex-wrap items-center gap-2">
                            {activeUnlocked.official_careers_url && (
                              <a
                                href={activeUnlocked.official_careers_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="slate-ghost"
                              >
                                Official Careers ↗
                              </a>
                            )}
                            <a
                              href={linkedInPeopleUrl}
                              target="_blank"
                              rel="noreferrer"
                              className="slate-ghost"
                            >
                              Find Decision-Makers on LinkedIn ↗
                            </a>
                          </div>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div className="ledger-recessed p-3.5 rounded-control space-y-1">
                            <span className="font-mono text-[10px] uppercase text-[var(--ink-muted)] block">LinkedIn Profile</span>
                            {hasProfileUrl && activeUnlocked.linkedin_url ? (
                              <>
                                <a href={activeUnlocked.linkedin_url} target="_blank" rel="noreferrer" className="text-[var(--accent-brass)] font-mono text-[11px] break-all hover:underline">
                                  {activeUnlocked.linkedin_url}
                                </a>
                                <button
                                  type="button"
                                  onClick={() => {
                                    copyToClipboard(activeUnlocked.linkedin_url || "", () => {
                                      setCopiedLinkedIn(true);
                                      setTimeout(() => setCopiedLinkedIn(false), 2000);
                                    });
                                  }}
                                  className="text-[11px] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] font-medium block pt-1 cursor-pointer"
                                >
                                  {copiedLinkedIn ? "Copied" : "Copy Profile URL"}
                                </button>
                              </>
                            ) : (
                              <a href={linkedInPeopleUrl} target="_blank" rel="noreferrer" className="text-[var(--accent-brass)] font-mono text-[11px] hover:underline block">
                                Search profile on LinkedIn ↗
                              </a>
                            )}
                          </div>

                          <div className="ledger-recessed p-3.5 rounded-control space-y-1">
                            <span className="font-mono text-[10px] uppercase text-[var(--ink-muted)] block">
                              {activeUnlocked.verification_tier === "source_verified" ? "Verified Work Email" : "Unverified Domain Email Pattern"}
                            </span>
                            {hasEmail && activeUnlocked.email ? (
                              <>
                                <a href={`mailto:${activeUnlocked.email}`} className="text-[var(--status-verified)] font-mono text-[11px] break-all hover:underline">
                                  {activeUnlocked.email}
                                </a>
                                <button
                                  type="button"
                                  onClick={() => {
                                    copyToClipboard(activeUnlocked.email || "", () => {
                                      setCopiedEmail(true);
                                      setTimeout(() => setCopiedEmail(false), 2000);
                                    });
                                  }}
                                  className="text-[11px] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] font-medium block pt-1 cursor-pointer"
                                >
                                  {copiedEmail ? "Copied" : "Copy Email"}
                                </button>
                              </>
                            ) : (
                              <span className="text-[var(--ink-muted)] font-mono text-[11px] block">
                                No email returned by source — reach out via LinkedIn search
                              </span>
                            )}
                          </div>
                        </div>

                        {/* Tailored 3-Sentence Message + 1-Click Open in Gmail (only when email is present) */}
                        <div className="ledger-recessed p-4 rounded-control border-[var(--accent-brass)]/30 space-y-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-[var(--accent-brass)]">Direct Note (Send from Your Gmail):</span>
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => copyToClipboard(outreachText)}
                                className="slate-ghost"
                              >
                                {copied ? "Copied" : "Copy Message"}
                              </button>
                              {hasEmail && directGmailUrl && (
                                <a
                                  href={directGmailUrl}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="brass-cta"
                                >
                                  Review &amp; Send in Gmail ↗
                                </a>
                              )}
                            </div>
                          </div>
                          <p className="text-xs text-[var(--ink-primary)] italic bg-[var(--surface-elevated)] p-3 rounded-control border hairline">
                            &quot;{outreachText}&quot;
                          </p>
                        </div>

                        {/* Day-3 Follow-Up Draft */}
                        {hasEmail && day3GmailUrl && (
                          <div className="ledger-recessed p-4 rounded-control space-y-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-xs font-semibold text-[var(--ink-primary)]">Day-3 Same-Thread Follow-Up Bump:</span>
                              <a
                                href={day3GmailUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="slate-ghost"
                              >
                                Review &amp; Send Follow-Up in Gmail ↗
                              </a>
                            </div>
                            <p className="text-xs text-[var(--ink-muted)] bg-[var(--surface-elevated)] p-3 rounded-control border hairline">
                              {day3Text}
                            </p>
                          </div>
                        )}

                        {/* Report an Issue Link */}
                        <div className="pt-3 border-t hairline flex items-center justify-between">
                          <span className="text-[11px] text-[var(--ink-muted)]">Contact information inaccurate or outdated?</span>
                          <button
                            type="button"
                            onClick={() => setShowSupportModal(true)}
                            className="text-xs font-semibold text-[var(--accent-brass)] hover:underline cursor-pointer"
                          >
                            Report an Issue / Request Refund
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                }

                // If free preview with real person name found, show blurred placeholder and Unlock button
                if (previewInfo && previewInfo.name) {
                  return (
                    <div className="ledger-panel rounded-panel p-6 max-w-xl mx-auto space-y-5">
                      <div>
                        <span className="font-mono text-[10px] font-semibold text-[var(--accent-brass)] bg-[var(--accent-brass)]/10 border border-[var(--accent-brass)]/30 px-2.5 py-0.5 rounded-control uppercase">
                          Decision Maker Found
                        </span>
                        <h3 className="text-base font-bold text-[var(--ink-primary)] mt-2">{previewInfo.name}</h3>
                        <p className="text-xs text-[var(--ink-muted)]">{previewInfo.title} at {selectedApp.job_posting?.company_name} {previewInfo.note}</p>
                      </div>

                      <div className="p-4 ledger-recessed rounded-control border-dashed space-y-2 filter blur-xs select-none font-mono text-xs text-[var(--ink-muted)]">
                        <div>LinkedIn: linkedin.com/in/{previewInfo.name.toLowerCase().replace(/\s+/g, "-")}••••</div>
                        <div>Email: {previewInfo.name.split(" ")[0].toLowerCase()}••••@company.com</div>
                      </div>

                      <div className="text-center pt-2">
                        <button
                          type="button"
                          onClick={() => handleUnlockManager(selectedApp.id)}
                          disabled={unlockingManager}
                          className="brass-cta mx-auto"
                        >
                          {unlockingManager ? (
                            <>
                              <span className="w-3.5 h-3.5 border-2 border-ink-950 border-t-transparent rounded-full animate-spin" />
                              <span>Unlocking Contact...</span>
                            </>
                          ) : (
                            <span>
                              Unlock Details ({isAdmin ? "Free for Admin" : contactCreditsLeft > 0 ? "1 Contact Credit" : "10 AED"})
                            </span>
                          )}
                        </button>
                      </div>
                    </div>
                  );
                }

                // Initial unsearched state
                return (
                  <div className="ledger-panel rounded-panel p-8 text-center max-w-md mx-auto space-y-4">
                    <div>
                      <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--accent-brass)]">Decision Maker Lookup</p>
                      <h3 className="text-base font-bold text-[var(--ink-primary)] mt-1">Find the Hiring Manager</h3>
                      <p className="text-xs text-[var(--ink-muted)] mt-1">Search for a verified department decision-maker before spending a contact credit.</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handlePreviewManager(selectedApp.id)}
                      disabled={previewingManager}
                      className="brass-cta mx-auto"
                    >
                      {previewingManager ? "Searching..." : "Find Hiring Manager"}
                    </button>
                  </div>
                );
              })()}

              {/* Outreach Sniper Tab (Bot 5) */}
              {activeAssetTab === "outreach" && (() => {
                const activeUnlocked = managerUnlocked || (
                  selectedApp.line_manager_info?.linkedin_url
                    ? {
                        name: selectedApp.line_manager_info.name,
                        title: selectedApp.line_manager_info.title,
                        linkedin_url: selectedApp.line_manager_info.linkedin_url,
                        email: selectedApp.line_manager_info.email || "",
                        drafted_message: draftedMessage || "",
                        is_fallback: Boolean(selectedApp.line_manager_info.is_fallback),
                      }
                    : null
                );

                const managerName = activeUnlocked?.name || selectedApp.line_manager_info?.name || "Hiring Manager";
                const managerTitle = activeUnlocked?.title || selectedApp.line_manager_info?.title || "Decision Maker";
                const company = selectedApp.job_posting?.company_name || "Company";
                const jobTitle = selectedApp.job_posting?.job_title || "Target Role";
                const linkedinUrl = activeUnlocked?.linkedin_url || selectedApp.line_manager_info?.linkedin_url || "";
                const contact = managerUnlocked || selectedApp.line_manager_info;
                const email = contact?.verification_tier === "source_verified" ? contact.email || "" : "";
                const rawWhatsapp = (selectedApp.line_manager_info as any)?.whatsapp || "";
                const whatsappDigits = rawWhatsapp.replace(/[^0-9]/g, "");

                // 1. WhatsApp Draft (< 50 words)
                const whatsappDraft = `Hi ${managerName}, I saw the ${jobTitle} opening on your team at ${company}. My background delivering measurable results aligns with your department roadmap. Would welcome connecting briefly—happy to continue on LinkedIn or Email if preferred: ${linkedinUrl || "my profile"}.`;

                // 2. LinkedIn Draft (< 100 words)
                const linkedinDraft = `Hi ${managerName},

I noticed the ${jobTitle} opening with your team at ${company} and wanted to reach out directly.

My background closely aligns with the deliverables and core challenges your group is driving this quarter. I would welcome a brief 5-minute conversation to explore how my experience can add immediate value to your group.

Best regards,
${user?.email?.split("@")[0] || "Candidate"}`;

                // 3. Humanized Direct Email Pitch (< 75 words, Anti-AI-Slop) + Day-3 Same-Thread Follow-Up
                const mgrFirstName =
                  managerName && !/^(hiring|department|decision)/i.test(managerName)
                    ? managerName.split(" ")[0]
                    : "there";
                const senderSignOff =
                  user?.email?.split("@")[0]?.replace(/[._]/g, " ") || "Candidate";
                const matchedTop =
                  (selectedApp.matched_skills || []).slice(0, 3).join(", ") ||
                  "delivering reliable, measurable results";
                const emailSubject = `quick note re: ${jobTitle} at ${company}`;
                const emailBody =
                  (activeUnlocked as any)?.drafted_message?.trim() ||
                  `Hey ${mgrFirstName},\n\nSaw ${company} is hiring for ${jobTitle}. In my recent work, I've focused on ${matchedTop} and shipping practical improvements fast.\n\nOpen to a quick 15-minute chat next week?\n\nBest,\n${senderSignOff}`;
                const followUpSubject = `Re: ${emailSubject}`;
                const followUpBody = `Hey ${mgrFirstName},\n\nQuick bump on my note below in case it got buried. Still keen on helping ${company} with ${jobTitle} — happy to share a quick overview or jump on a call this week.\n\nBest,\n${senderSignOff}`;

                const gmailComposeUrl = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
                  email || ""
                )}&su=${encodeURIComponent(emailSubject)}&body=${encodeURIComponent(emailBody)}`;
                const gmailFollowUpUrl = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
                  email || ""
                )}&su=${encodeURIComponent(followUpSubject)}&body=${encodeURIComponent(followUpBody)}`;

                // Day-3 Cadence calculation (Backdoor study: majority of founder replies arrive after Day-3 bump)
                const isSent = selectedApp.status === "outreach_sent";
                const sentAtStr = selectedApp.line_manager_info?.outreach_sent_at || selectedApp.created_at;
                const diffDays = isSent
                  ? Math.floor((Date.now() - new Date(sentAtStr).getTime()) / (1000 * 60 * 60 * 24))
                  : 0;
                const isFollowUpDue = isSent && diffDays >= 3;

                return (
                  <div className="space-y-6 max-w-3xl mx-auto">
                    {/* Header Card with 5-Day Cadence Tracker */}
                    <div className="ledger-panel border-[var(--status-verified)]/35 rounded-panel p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[10px] font-semibold uppercase tracking-wider bg-[var(--status-verified)] text-ink-950 px-2 py-0.5 rounded-control">
                            Direct Outreach
                          </span>
                          <span className="text-xs font-bold text-[var(--ink-primary)]">Channel Dispatch Workbench</span>
                        </div>
                        <p className="text-xs text-[var(--ink-muted)]">
                          Direct pitches tailored for <strong className="text-[var(--ink-primary)]">{managerName}</strong> ({managerTitle}) at <strong className="text-[var(--ink-primary)]">{company}</strong>.
                        </p>
                        {isSent ? (
                          <div className="pt-1 flex items-center gap-2">
                            {isFollowUpDue ? (
                              <span className="font-mono text-xs font-semibold text-[var(--status-critical)] bg-[var(--status-critical)]/10 border border-[var(--status-critical)]/35 px-3 py-1 rounded-control">
                                Follow-up Needed: {diffDays} days since dispatch
                              </span>
                            ) : (
                              <span className="font-mono text-xs font-semibold text-[var(--status-verified)] bg-[var(--status-verified)]/10 border border-[var(--status-verified)]/30 px-3 py-1 rounded-control tabular-nums">
                                Outreach Logged {diffDays}d ago · Day-3 bump in {Math.max(1, 3 - diffDays)}d
                              </span>
                            )}
                          </div>
                        ) : (
                          <p className="text-[11px] text-[var(--ink-muted)] pt-0.5">
                            Send from your own Gmail, then click <strong>Mark as Sent</strong> to start your Day-3 follow-up timer.
                          </p>
                        )}
                      </div>

                      <button
                        type="button"
                        onClick={() => handleMarkOutreach(selectedApp.id)}
                        disabled={markingOutreach || isSent}
                        className={isSent ? "slate-ghost text-[var(--status-verified)] cursor-default shrink-0" : "brass-cta shrink-0"}
                      >
                        {markingOutreach ? (
                          <>
                            <span className="w-3.5 h-3.5 border-2 border-ink-950 border-t-transparent rounded-full animate-spin" />
                            <span>Logging...</span>
                          </>
                        ) : isSent ? (
                          <span>Outreach Marked as Sent</span>
                        ) : (
                          <span>Mark as Sent</span>
                        )}
                      </button>
                    </div>

                    {/* Three Distinct Draft Cards */}
                    <div className="grid grid-cols-1 gap-4">
                      {/* CARD 1: WhatsApp Direct Hook */}
                      <div className="ledger-panel rounded-panel p-5 space-y-3">
                        <div className="flex items-center justify-between pb-2 border-b hairline">
                          <div>
                            <h4 className="text-xs font-bold text-[var(--ink-primary)]">WhatsApp Direct Hook</h4>
                            <span className="font-mono text-[10px] text-[var(--status-verified)]">
                              &lt; 50 Words · Concise
                            </span>
                          </div>
                          <span className="text-[11px] text-[var(--ink-muted)] font-mono">wa.me Deep Link</span>
                        </div>

                        <div className="p-3.5 ledger-recessed rounded-control text-xs text-[var(--ink-primary)] leading-relaxed">
                          {whatsappDraft}
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                          <span className="text-[11px] text-[var(--ink-muted)]">Opens personal WhatsApp chat with pre-filled message</span>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                copyToClipboard(whatsappDraft, () => {
                                  setCopiedDraft("whatsapp");
                                  setTimeout(() => setCopiedDraft(null), 2000);
                                });
                              }}
                              className="slate-ghost"
                            >
                              {copiedDraft === "whatsapp" ? "Copied" : "Copy Draft"}
                            </button>
                            {whatsappDigits ? (
                              <a
                                href={`https://wa.me/${whatsappDigits}?text=${encodeURIComponent(whatsappDraft)}`}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="brass-cta"
                              >
                                Send via WhatsApp
                              </a>
                            ) : (
                              <span className="slate-ghost opacity-50 cursor-not-allowed">
                                No WhatsApp on record
                              </span>
                            )}
                          </div>
                        </div>
                      </div>

                      {/* CARD 2: LinkedIn DM Pitch */}
                      <div className="ledger-panel rounded-panel p-5 space-y-3">
                        <div className="flex items-center justify-between pb-2 border-b hairline">
                          <div>
                            <h4 className="text-xs font-bold text-[var(--ink-primary)]">LinkedIn InMail / DM Pitch</h4>
                            <span className="font-mono text-[10px] text-[var(--accent-brass)]">
                              &lt; 100 Words · Direct
                            </span>
                          </div>
                          <span className="text-[11px] text-[var(--ink-muted)] font-mono">Profile Direct</span>
                        </div>

                        <pre className="p-3.5 ledger-recessed rounded-control text-xs text-[var(--ink-primary)] leading-relaxed font-sans whitespace-pre-wrap">
                          {linkedinDraft}
                        </pre>

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                          <span className="text-[11px] text-[var(--ink-muted)]">Opens manager&apos;s LinkedIn profile page</span>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                copyToClipboard(linkedinDraft, () => {
                                  setCopiedDraft("linkedin");
                                  setTimeout(() => setCopiedDraft(null), 2000);
                                });
                              }}
                              className="slate-ghost"
                            >
                              {copiedDraft === "linkedin" ? "Copied" : "Copy Draft"}
                            </button>
                            <a
                              href={linkedinUrl || `https://www.linkedin.com/search/results/all/?keywords=${encodeURIComponent(managerName)}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="brass-cta"
                            >
                              Send via LinkedIn
                            </a>
                          </div>
                        </div>
                      </div>

                      {/* CARD 3: Direct Email Pitch + Day-3 Same-Thread Follow-Up */}
                      <div className="ledger-panel rounded-panel p-5 space-y-3">
                        <div className="flex items-center justify-between pb-2 border-b hairline">
                          <div>
                            <h4 className="text-xs font-bold text-[var(--ink-primary)]">Direct Email (Your Gmail)</h4>
                            <span className="font-mono text-[10px] text-[var(--status-verified)]">
                              &lt; 75 Words · Humanized
                            </span>
                          </div>
                          <span className="text-[11px] text-[var(--ink-muted)] font-mono">Gmail Compose + mailto:</span>
                        </div>

                        <div className="font-mono text-[11px] font-semibold text-[var(--accent-brass)] ledger-recessed px-3 py-1.5 rounded-control">
                          Subject: {emailSubject}
                        </div>

                        <pre className="p-3.5 ledger-recessed rounded-control text-xs text-[var(--ink-primary)] leading-relaxed font-sans whitespace-pre-wrap">
                          {emailBody}
                        </pre>

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                          <span className="text-[11px] text-[var(--ink-muted)]">
                            Sends from your own Gmail to {email || "decision maker"}
                          </span>
                          <div className="flex flex-wrap items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                copyToClipboard(`Subject: ${emailSubject}\n\n${emailBody}`, () => {
                                  setCopiedDraft("email");
                                  setTimeout(() => setCopiedDraft(null), 2000);
                                });
                              }}
                              className="slate-ghost"
                            >
                              {copiedDraft === "email" ? "Copied" : "Copy Draft"}
                            </button>
                            {email && (
                              <a
                                href={gmailComposeUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="brass-cta"
                              >
                                Review &amp; Send in Gmail ↗
                              </a>
                            )}
                            {email && (
                              <a
                                href={`mailto:${email}?subject=${encodeURIComponent(emailSubject)}&body=${encodeURIComponent(emailBody)}`}
                                className="slate-ghost"
                              >
                                Mail App
                              </a>
                            )}
                          </div>
                        </div>

                        {/* Day-3 Same-Thread Follow-Up Bump */}
                        <div className="mt-3 pt-3 border-t hairline space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-bold text-[var(--ink-primary)]">
                              Day-3 Same-Thread Follow-Up Draft
                            </span>
                            <span className="font-mono text-[10px] text-[var(--accent-brass)]">
                              Send 3 days later in same thread
                            </span>
                          </div>
                          <pre className="p-3 ledger-recessed rounded-control text-xs text-[var(--ink-muted)] leading-relaxed font-sans whitespace-pre-wrap">
                            {followUpBody}
                          </pre>
                          <div className="flex items-center justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                copyToClipboard(`Subject: ${followUpSubject}\n\n${followUpBody}`, () => {
                                  setCopiedDraft("followup");
                                  setTimeout(() => setCopiedDraft(null), 2000);
                                });
                              }}
                              className="slate-ghost"
                            >
                              {copiedDraft === "followup" ? "Copied Bump" : "Copy Follow-Up"}
                            </button>
                            {email && (
                              <a
                                href={gmailFollowUpUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="brass-cta"
                              >
                                Send Day-3 Bump in Gmail ↗
                              </a>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })()}

              {/* Standard Assets (CV, Cover Letter, Prep Pack, Brief) */}
              {selectedApp.assets
                ?.filter((a) => a.asset_type === activeAssetTab)
                .map((currentAsset) => {
                  const content = currentAsset.content_text || JSON.stringify(currentAsset.content_json, null, 2);
                  return (
                    <div key={currentAsset.asset_type} className="space-y-5">
                      {currentAsset.asset_type === "prep_pack" && (
                        <SimulationChat
                          applicationId={selectedApp.id}
                          jobTitle={selectedApp.job_posting?.job_title}
                          companyName={selectedApp.job_posting?.company_name}
                        />
                      )}

                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <h4 className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                            {currentAsset.asset_type === "cv" && "Tailored ATS CV"}
                            {currentAsset.asset_type === "cover_letter" && "STAR Tailored Cover Letter"}
                            {currentAsset.asset_type === "prep_pack" && "Written STAR Strategy & Mock Questions"}
                            {currentAsset.asset_type === "brief" && "Company Intelligence Brief"}
                          </h4>
                          {typeof currentAsset.ats_score === "number" && Number.isFinite(currentAsset.ats_score) && (
                            <span className="font-mono text-[11px] font-semibold tabular-nums text-[var(--status-verified)] bg-[var(--status-verified)]/10 border border-[var(--status-verified)]/30 px-2.5 py-0.5 rounded-control">
                              ATS Keyword Coverage: {Math.round(currentAsset.ats_score)}%
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleDownloadPdf(selectedApp.id, currentAsset.asset_type)}
                            disabled={Boolean(downloadingPdf) || isPreparingOrAnalyzing}
                            className="slate-ghost"
                          >
                            {downloadingPdf === currentAsset.asset_type ? "Generating..." : "Download PDF"}
                          </button>

                          <button
                            type="button"
                            onClick={() => handleEmailPackage(selectedApp.id)}
                            disabled={emailingPackage || isPreparingOrAnalyzing || !isPackageReady}
                            className="slate-ghost"
                          >
                            {emailingPackage
                              ? "Sending..."
                              : isPreparingOrAnalyzing
                              ? "Preparing Assets..."
                              : emailedSuccess
                              ? "Sent to Email"
                              : "Email Me Package"}
                          </button>

                          <button
                            type="button"
                            onClick={() => copyToClipboard(content)}
                            className="brass-cta"
                          >
                            {copied ? "Copied" : "Copy to Clipboard"}
                          </button>
                        </div>
                      </div>

                      <div className="bg-[var(--paper-surface)] text-[var(--paper-ink)] border border-stone-300/80 rounded-control p-6">
                        <pre className="text-xs whitespace-pre-wrap font-sans leading-relaxed">
                          {content}
                        </pre>
                      </div>
                    </div>
                  );
                })}
            </div>

            {/* Modal Bottom Action Bar */}
            <div className="px-6 py-4 bg-[var(--surface-recessed)] border-t hairline flex flex-col sm:flex-row items-center justify-between gap-3">
              <div className="text-xs text-[var(--ink-muted)]">
                {user?.email && (
                  <span>Package delivery: <strong className="font-mono text-[var(--ink-primary)]">{user.email}</strong></span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2.5 w-full sm:w-auto justify-end">
                <button
                  type="button"
                  onClick={() => handleDownloadPdf(selectedApp.id, activeAssetTab)}
                  disabled={Boolean(downloadingPdf) || isPreparingOrAnalyzing || activeAssetTab === "direct_contact" || activeAssetTab === "outreach"}
                  className="slate-ghost"
                >
                  {downloadingPdf === activeAssetTab ? "Generating PDF..." : "Download PDF"}
                </button>

                <button
                  type="button"
                  onClick={() => handleEmailPackage(selectedApp.id)}
                  disabled={emailingPackage || isPreparingOrAnalyzing || !isPackageReady}
                  className="brass-cta"
                >
                  {emailingPackage
                    ? "Queueing Delivery..."
                    : isPreparingOrAnalyzing
                    ? "Synthesizing..."
                    : emailedSuccess
                    ? "Package Emailed"
                    : "Email me this package"}
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedApp(null)}
                  className="slate-ghost"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
        );
      })()}

      {/* Email Queued Toast Notification */}
      {emailToast && (
        <div className="fixed bottom-6 right-6 z-50 ledger-panel border-[var(--status-verified)]/45 text-[var(--ink-primary)] px-5 py-3 rounded-panel shadow-ledger text-xs font-semibold flex items-center gap-3">
          <span>{emailToast}</span>
          <button
            type="button"
            onClick={() => setEmailToast(null)}
            className="font-mono text-[var(--ink-muted)] hover:text-[var(--ink-primary)] cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Outreach Logged Toast Notification */}
      {outreachToast && (
        <div className="fixed bottom-6 right-6 z-50 ledger-panel border-[var(--status-verified)]/45 text-[var(--ink-primary)] px-5 py-3 rounded-panel shadow-ledger text-xs font-semibold flex items-center gap-3">
          <span>{outreachToast}</span>
          <button
            type="button"
            onClick={() => setOutreachToast(null)}
            className="font-mono text-[var(--ink-muted)] hover:text-[var(--ink-primary)] cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Pre-Generation "What Your Pack Includes" Transparency Modal */}
      {packPreviewTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="What Your Pack Includes"
          onClick={(e) => {
            if (e.target === e.currentTarget) setPackPreviewTarget(null);
          }}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
        >
          <div className="ledger-panel rounded-panel shadow-room max-w-lg w-full max-h-[90vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-brass)]">
                  Pack Preview
                </span>
                <h3 className="text-base font-bold text-[var(--ink-primary)] mt-1">
                  What Your Pack Includes
                </h3>
                <p className="text-xs text-[var(--ink-muted)]">
                  {packPreviewTarget.job.job_title} at <span className="font-semibold text-[var(--ink-primary)]">{packPreviewTarget.job.company_name}</span>
                  {packPreviewTarget.job.location ? ` (${packPreviewTarget.job.location})` : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPackPreviewTarget(null)}
                className="slate-ghost !px-2.5 !py-1"
              >
                Close
              </button>
            </div>

            <div className="ledger-recessed rounded-control p-4 space-y-2 text-xs text-[var(--ink-muted)]">
              <div className="font-semibold text-[var(--ink-primary)]">White-Labeled 5-File Bundle ({docLanguage.toUpperCase()}):</div>
              <ul className="space-y-1.5 list-disc pl-4">
                <li><strong className="text-[var(--ink-primary)]">Fact-Locked Tailored CV</strong> (PDF + DOCX verified against your profile).</li>
                <li><strong className="text-[var(--ink-primary)]">STAR Cover Letter</strong> (PDF + DOCX tailored to {packPreviewTarget.job.company_name}).</li>
                <li><strong className="text-[var(--ink-primary)]">Employer Intelligence Brief</strong> (GCC hiring and market context).</li>
                <li><strong className="text-[var(--ink-primary)]">Assessment &amp; Visa Prep Pack</strong> (Role questions + UAE notice-period answers).</li>
                <li><strong className="text-[var(--ink-primary)]">Direct Portal Apply Link + 1 Free Revision</strong> within 30 days.</li>
              </ul>
            </div>

            {packPreviewTarget.job.visa_feasibility_note && (
              <div className="ledger-recessed border-[var(--accent-brass)]/30 rounded-control p-3 text-xs text-[var(--ink-primary)]">
                <strong className="text-[var(--accent-brass)]">Visa Feasibility ({profileSummary?.target_country || targetCountry.toUpperCase()}): </strong>
                {packPreviewTarget.job.visa_feasibility_note}
              </div>
            )}

            {/* 1-Click Skill Gap Bridge */}
            {(() => {
              const missingGaps = extractMissingJdKeywords(
                packPreviewTarget.job.job_description || "",
                packPreviewTarget.job.job_title,
                profileSummary?.skills || []
              );
              const projectedFit = Math.min(98, 86 + confirmedGapSkills.length * 4);
              return (
                <div className="ledger-recessed border-[var(--status-verified)]/30 rounded-control p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[var(--status-verified)]">
                      Skill Gap Bridge (Truth-Locked)
                    </span>
                    <span className="font-mono text-[11px] font-semibold tabular-nums text-[var(--status-verified)]">
                      Projected Match: {projectedFit}%
                    </span>
                  </div>
                  <p className="text-[11px] text-[var(--ink-muted)]">
                    Keywords in this description. Select only skills you genuinely hold to include truthfully:
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {missingGaps.map((skill) => {
                      const selected = confirmedGapSkills.includes(skill);
                      return (
                        <button
                          key={skill}
                          type="button"
                          onClick={() =>
                            setConfirmedGapSkills((prev) =>
                              prev.includes(skill) ? prev.filter((s) => s !== skill) : [...prev, skill]
                            )
                          }
                          className={`px-2.5 py-1 rounded-control text-[11px] font-semibold border transition-colors duration-150 cursor-pointer ${
                            selected
                              ? "bg-[var(--status-verified)] text-ink-950 border-[var(--status-verified)]"
                              : "hairline bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:border-[var(--status-verified)]"
                          }`}
                        >
                          {selected ? `Included: ${skill}` : `+ Include Truthfully: ${skill}`}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })()}

            {/* Optional Text-Only UAE CV Header Metadata Toggles */}
            <div className="ledger-recessed rounded-control p-3.5 space-y-2">
              <div className="text-xs font-semibold text-[var(--ink-primary)]">
                UAE CV Header Metadata (Optional, Text-Only)
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <div>
                  <label className="block font-mono text-[10px] text-[var(--ink-muted)] mb-1">Visa Status</label>
                  <select
                    value={cvVisaLabel}
                    onChange={(e) => setCvVisaLabel(e.target.value)}
                    className="ledger-input py-1.5"
                  >
                    <option value="" className="bg-ink-900">Omit</option>
                    <option value="UAE Residence Visa" className="bg-ink-900">UAE Residence Visa</option>
                    <option value="UAE Visit Visa" className="bg-ink-900">UAE Visit Visa</option>
                    <option value="Golden Visa Holder" className="bg-ink-900">Golden Visa Holder</option>
                    <option value="GCC Transferable Visa" className="bg-ink-900">GCC Transferable Visa</option>
                    <option value="Requires Employment Visa" className="bg-ink-900">Requires Employment Visa</option>
                  </select>
                </div>
                <div>
                  <label className="block font-mono text-[10px] text-[var(--ink-muted)] mb-1">Availability</label>
                  <select
                    value={cvAvailability}
                    onChange={(e) => setCvAvailability(e.target.value)}
                    className="ledger-input py-1.5"
                  >
                    <option value="" className="bg-ink-900">Omit</option>
                    <option value="Immediate Joiner" className="bg-ink-900">Immediate Joiner</option>
                    <option value="1 Month Notice" className="bg-ink-900">1 Month Notice</option>
                    <option value="2 Months Notice" className="bg-ink-900">2 Months Notice</option>
                  </select>
                </div>
                <div>
                  <label className="block font-mono text-[10px] text-[var(--ink-muted)] mb-1">Languages</label>
                  <input
                    type="text"
                    value={cvLanguages}
                    onChange={(e) => setCvLanguages(e.target.value)}
                    placeholder="e.g. English, Arabic"
                    className="ledger-input py-1.5"
                  />
                </div>
              </div>
            </div>

            <div className="flex items-center justify-between gap-3 pt-2 border-t hairline">
              <div className="font-mono text-xs tabular-nums">
                {isAdmin ? (
                  <span className="font-semibold text-[var(--status-verified)]">Cost: 0 AED (Admin)</span>
                ) : (user?.free_unlocks_used ?? 0) === 0 ? (
                  <span className="font-semibold text-[var(--status-verified)]">Cost: 0 AED (1st Pack Free)</span>
                ) : hasSub ? (
                  <span className="font-semibold text-[var(--status-verified)]">Included in Plan</span>
                ) : vacancyCreditsLeft >= 10 ? (
                  <span className="font-semibold text-[var(--accent-brass)]">Cost: 10 Credits (Bal: {vacancyCreditsLeft})</span>
                ) : (
                  <span className="font-semibold text-[var(--accent-brass)]">Cost: 10 AED (+ 1.50 fee)</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setPackPreviewTarget(null)}
                  className="slate-ghost"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={Boolean(generatingJobId)}
                  onClick={() => {
                    if (generatingJobId) return;
                    const target = packPreviewTarget;
                    setPackPreviewTarget(null);
                    if (target) handleGenerateApplication(target.job, target.cardIndex);
                  }}
                  className="brass-cta disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {generatingJobId ? "Generating..." : "Confirm & Generate Pack"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Reusable Payment Modal */}
      <PaymentModal
        isOpen={showPaymentModal}
        onClose={() => setShowPaymentModal(false)}
        defaultTier={paymentModalTier}
        title="Unlock Application or Add Funds"
        onSuccess={() => {
          api.getMe()
            .then((u) => {
              setUser(u);
              triggerWalletPulse();
            })
            .catch(() => {
              setAppliedJobToast(
                "Payment succeeded, but wallet balance could not refresh. Please reload the page."
              );
            });
        }}
      />

      {/* Reusable Support / Dispute Modal */}
      <SupportModal
        isOpen={showSupportModal}
        onClose={() => setShowSupportModal(false)}
        applicationId={selectedApp?.id}
        defaultSubject={
          selectedApp?.job_posting
            ? `Dispute Line Manager for ${selectedApp.job_posting.job_title} at ${selectedApp.job_posting.company_name}`
            : "Line Manager Lookup Support"
        }
      />
    </div>
  );
}
