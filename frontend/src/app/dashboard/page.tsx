// frontend/src/app/dashboard/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import SimulationChat from "@/components/SimulationChat";
import PaymentModal from "@/components/PaymentModal";
import SupportModal from "@/components/SupportModal";
import Logo from "@/components/Logo";
import JourneyStepper from "@/components/JourneyStepper";
import {
  api,
  ApplicationDetail,
  DiscoveryGenerateResponse,
  HunterJob,
  JobApplication,
  MatchedJobVacancy,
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

  const handleDownloadPdf = async (appId: string, assetType: string) => {
    setDownloadingPdf(assetType);
    setError("");
    try {
      const role = selectedApp?.job_posting?.job_title || "Role";
      const comp = selectedApp?.job_posting?.company_name || "Company";
      const cleanRole = role.replace(/[^a-zA-Z0-9]/g, "_");
      const cleanComp = comp.replace(/[^a-zA-Z0-9]/g, "_");
      const filename = `FLEXIR_${assetType.toUpperCase()}_${cleanRole}_${cleanComp}.pdf`;
      await api.downloadAssetPdf(appId, assetType, filename);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to download PDF.");
    } finally {
      setDownloadingPdf(null);
    }
  };

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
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
    if (!reviewComment.trim() || reviewComment.trim().length < 5) {
      setReviewFeedback({ type: "error", text: "Please enter at least 5 characters for your review." });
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

  // Bot 3 CV-Matched GCC Opportunities Board State
  const [matchedVacancies, setMatchedVacancies] = useState<MatchedJobVacancy[]>([]);
  const [loadingMatched, setLoadingMatched] = useState(false);
  const [jobSearchQuery, setJobSearchQuery] = useState("");
  const [selectedPlatform, setSelectedPlatform] = useState<string>("all");
  const [selectedLocation, setSelectedLocation] = useState<string>("all");
  const [opportunityMode, setOpportunityMode] = useState<"feed" | "custom">("feed");
  const [oneClickStartingId, setOneClickStartingId] = useState<string | null>(null);
  const [appliedJobToast, setAppliedJobToast] = useState<string | null>(null);
  const [candidateName, setCandidateName] = useState<string>("Muhammed Ansheed");

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        setLoadingReviews(true);
        const [me, apps, matchedRes, profileRes, reviewList] = await Promise.all([
          api.getMe(),
          api.listApplications(),
          api.getMatchedJobs().catch((err) => {
            console.warn("Matched jobs load:", err);
            return null;
          }),
          api.getProfile().catch(() => null),
          api.listCommunityReviews(0, 25).catch(() => [] as UserReviewItem[]),
        ]);
        setUser(me);
        setApplications(apps);
        setReviews(reviewList);
        setLoadingReviews(false);
        if (matchedRes?.vacancies) {
          setMatchedVacancies(matchedRes.vacancies);
          if (matchedRes.candidate_name) setCandidateName(matchedRes.candidate_name);
        }
        if (profileRes) {
          setProfileSummary(profileRes);
          const profileFullName = [profileRes.first_name, profileRes.last_name].filter(Boolean).join(" ").trim();
          if (profileFullName) setReviewDisplayName((prev) => prev || profileFullName);
          if (profileRes.target_job_title) setReviewTargetRole((prev) => prev || profileRes.target_job_title || "");
        }
        const preferredRole = profileRes?.target_job_title?.trim() || profileRes?.target_industry?.trim() || "";
        const savedLinkedIn = profileRes?.linkedin_url?.trim() || "";
        const savedCountry = (profileRes?.target_country || "ae").trim().toLowerCase();
        let initialQuery = preferredRole;
        let initialLinkedIn = savedLinkedIn;

        if (typeof window !== "undefined") {
          const rawProxy = sessionStorage.getItem("flexir_proxy_candidate");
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
          }
        }

        setTargetJobTitle(initialQuery);
        setTargetCountry(savedCountry);
        if (initialLinkedIn) setLinkedInSearchId(initialLinkedIn);
        api.searchJobs(
          initialQuery,
          savedCountry,
          initialLinkedIn || undefined,
          undefined,
          "all",
          "all"
        )
          .then((jobs) => setHunterJobs(jobs))
          .catch((err) => console.warn("Hunter jobs load error:", err));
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
      setAppliedJobToast(
        "Payment confirmed. Your credits and unlocked application bundle are active (email delivery in progress)."
      );
      setWalletPulsing(true);
      const pulseTimer = setTimeout(() => setWalletPulsing(false), 1800);
      api.getMe().then((u) => setUser(u)).catch(() => {});
      api.listApplications().then((apps) => setApplications(apps)).catch(() => {});
      const refreshTimer = setTimeout(() => {
        api.getMe().then((u) => setUser(u)).catch(() => {});
        api.listApplications().then((apps) => setApplications(apps)).catch(() => {});
      }, 2500);
      window.history.replaceState({}, "", "/dashboard");
      return () => {
        clearTimeout(pulseTimer);
        clearTimeout(refreshTimer);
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
  }, []);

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
      } catch {
        // Ignore polling errors
      }
    }, 3000);

    return () => clearInterval(interval);
  }, [applications, selectedApp]);

  const handleOneClickApply = async (v: MatchedJobVacancy) => {
    setOneClickStartingId(v.id);
    setError("");
    try {
      const newApp = await api.analyzeJob({
        job_title: v.job_title,
        company: v.company_name,
        jd_text: v.full_description,
        source_url: v.source_url,
      });
      setApplications((prev) => [newApp, ...prev]);

      // Automatically trigger Bot 4 PrepBot for instant tailored CV & prep package
      try {
        await api.prepareApplication(newApp.id);
        setApplications((prev) =>
          prev.map((a) => (a.id === newApp.id ? { ...a, status: "preparing" } : a))
        );
      } catch (prepErr) {
        console.warn("Auto-prep error:", prepErr);
      }

      setAppliedJobToast(
        `⚡ Application package initiated for ${v.job_title} at ${v.company_name}! Bot 3 analyzed match (${v.ats_fit_score}%) and Bot 4 is synthesizing your tailored ATS CV, STAR cover letter & interview pack.`
      );
      setTimeout(() => setAppliedJobToast(null), 8000);

      const me = await api.getMe();
      setUser(me);
      triggerWalletPulse();
    } catch (err: any) {
      let msg = "1-Click Match & Prep failed. Please check your credit balance or try again.";
      if (err instanceof Error) {
        msg = err.message;
      } else if (typeof err === "string") {
        msg = err;
      } else if (err && typeof err === "object") {
        msg = err.message || err.detail || JSON.stringify(err);
      }
      setError(msg);
    } finally {
      setOneClickStartingId(null);
    }
  };

  const filteredVacancies = matchedVacancies.filter((v) => {
    const q = jobSearchQuery.toLowerCase().trim();
    const matchesQuery =
      !q ||
      v.job_title.toLowerCase().includes(q) ||
      v.company_name.toLowerCase().includes(q) ||
      v.location.toLowerCase().includes(q) ||
      v.required_skills.some((s) => s.toLowerCase().includes(q));

    const matchesPlatform =
      selectedPlatform === "all" ||
      v.platform.toLowerCase() === selectedPlatform.toLowerCase();

    const matchesLocation =
      selectedLocation === "all" ||
      v.location.toLowerCase().includes(selectedLocation.toLowerCase());

    return matchesQuery && matchesPlatform && matchesLocation;
  });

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
      let msg = "Failed to generate application package. Please try again.";
      if (err instanceof Error) msg = err.message;
      else if (typeof err === "string") msg = err;
      else if (err && typeof err === "object") msg = err.message || err.detail || JSON.stringify(err);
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

  const viewDetail = async (appId: string) => {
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

      if (detail.has_unlocked_manager && detail.line_manager_info?.linkedin_url) {
        setManagerUnlocked({
          name: detail.line_manager_info.name,
          title: detail.line_manager_info.title,
          linkedin_url: detail.line_manager_info.linkedin_url,
          linkedin_search_url: detail.line_manager_info.linkedin_search_url || null,
          email: detail.line_manager_info.email || "",
          mx_valid: detail.line_manager_info.mx_valid ?? null,
          email_pattern: detail.line_manager_info.email_pattern || null,
          verification_status: detail.line_manager_info.verification_status || null,
          drafted_message: "",
          is_fallback: Boolean(detail.line_manager_info.is_fallback),
        });
      } else if (detail.line_manager_info) {
        setManagerPreview({
          name: detail.line_manager_info.name,
          title: detail.line_manager_info.title,
          is_fallback: Boolean(detail.line_manager_info.is_fallback),
          note: detail.line_manager_info.is_fallback ? "(Fallback: Executive level)" : null,
          has_unlocked_manager: detail.has_unlocked_manager,
        });
      }

      if (detail.assets?.length > 0) {
        setActiveAssetTab(detail.assets[0].asset_type);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to retrieve package assets.");
    }
  };

  const handlePreviewManager = async (appId: string) => {
    setPreviewingManager(true);
    setError("");
    try {
      const res = await api.findLineManager(appId);
      if (res.linkedin_url) {
        setManagerUnlocked({
          name: res.name,
          title: res.title,
          linkedin_url: res.linkedin_url,
          linkedin_search_url: res.linkedin_search_url || null,
          email: res.email || "",
          mx_valid: res.mx_valid ?? null,
          email_pattern: res.email_pattern || null,
          verification_status: res.verification_status || null,
          drafted_message: draftedMessage || "",
          is_fallback: Boolean(res.is_fallback),
        });
      } else {
        setManagerPreview({
          name: res.name,
          title: res.title,
          is_fallback: Boolean(res.is_fallback),
          note: res.note || (res.is_fallback ? "(Fallback: Executive level)" : null),
          has_unlocked_manager: false,
        });
      }
      if (selectedApp) {
        setSelectedApp({
          ...selectedApp,
          line_manager_info: {
            name: res.name,
            title: res.title,
            linkedin_url: res.linkedin_url,
            email: res.email,
            is_fallback: res.is_fallback,
            note: res.note,
          },
          has_unlocked_manager: Boolean(res.linkedin_url),
        });
      }
    } catch (err) {
      setRefundToast(true);
      setTimeout(() => setRefundToast(false), 4000);
      setError("Search failed. Credit refunded.");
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
      setDraftedMessage(res.drafted_message);
      if (selectedApp) {
        setSelectedApp({
          ...selectedApp,
          line_manager_info: {
            name: res.name,
            title: res.title,
            linkedin_url: res.linkedin_url,
            linkedin_search_url: res.linkedin_search_url,
            email: res.email,
            mx_valid: res.mx_valid,
            email_pattern: res.email_pattern,
            verification_status: res.verification_status,
            is_fallback: res.is_fallback,
          },
          has_unlocked_manager: true,
        });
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

  const copyToClipboard = (text: string) => {
    if (!navigator.clipboard) {
      setError("Clipboard is not available in this browser.");
      return;
    }
    navigator.clipboard.writeText(text)
      .then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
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
    user?.is_admin ||
      user?.role === "admin" ||
      (user?.email && (user.email.startsWith("admin") || user.email.endsWith("@fexr.io") || user.email.endsWith("@flexir.ai")))
  );

  const vacancyCreditsLeft = user?.vacancy_credits ?? user?.credits ?? 0;
  const contactCreditsLeft = user?.contact_credits ?? 0;
  const hasSub = user?.subscription_tier === "pro_monthly";

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 text-xs text-gray-500">
        Initializing FLEXIR.AI workspace...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-24 sm:pb-12 overflow-x-hidden max-w-full">
      {/* Top Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-20 shadow-2xs">
        <div className="max-w-6xl mx-auto px-3 sm:px-4 py-2.5 sm:py-3 flex flex-col gap-2 md:flex-row md:items-center md:justify-between min-w-0">
          {/* Row 1: Brand + Primary Actions */}
          <div className="flex items-center justify-between gap-2 min-w-0 w-full md:w-auto">
            <div className="flex items-center gap-2 min-w-0 shrink-0">
              <Logo size="md" />
              <span className="hidden sm:inline-block text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full font-mono font-semibold border border-blue-100">
                GCC Co-Pilot
              </span>
            </div>

            <div className="flex items-center gap-1.5 sm:gap-2 flex-wrap justify-end md:hidden">
              <button
                type="button"
                onClick={() => setShowPaymentModal(true)}
                className="px-2.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-[11px] font-bold shadow-2xs transition-all cursor-pointer whitespace-nowrap"
              >
                + Credits
              </button>

              {isAdmin && (
                <Link
                  href="/admin"
                  className="text-[11px] font-bold text-red-700 bg-red-50 hover:bg-red-100 px-2 py-1.5 rounded-lg border border-red-200 transition-colors whitespace-nowrap"
                >
                  Admin
                </Link>
              )}

              <button
                type="button"
                onClick={() => api.logout()}
                className="px-2 py-1.5 text-[11px] text-gray-600 hover:text-gray-900 font-semibold border border-gray-200 rounded-lg bg-gray-50 transition-colors whitespace-nowrap cursor-pointer"
              >
                Sign Out
              </button>
            </div>
          </div>

          {/* Row 2 on mobile / Right cluster on desktop */}
          <div className="flex flex-wrap items-center justify-between md:justify-end gap-1.5 sm:gap-2 min-w-0 pt-1.5 border-t border-gray-100 md:pt-0 md:border-t-0">
            <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 min-w-0">
              <div
                className={`flex items-center gap-1 px-2.5 py-1 sm:px-3 sm:py-1.5 rounded-full border text-[11px] sm:text-xs font-bold transition-all duration-300 ${
                  walletPulsing
                    ? "bg-blue-100 border-blue-400 text-blue-900 scale-105 shadow-md"
                    : "bg-blue-50/80 border-blue-100 text-blue-700"
                }`}
                title="Credits used to run Bot 3 & Bot 4 for job applications"
              >
                <span>{hasSub ? "Vacancies: Unlimited" : `Vacancies: ${vacancyCreditsLeft}`}</span>
              </div>

              <div
                className="flex items-center gap-1 px-2.5 py-1 sm:px-3 sm:py-1.5 rounded-full border border-purple-100 bg-purple-50/80 text-purple-700 text-[11px] sm:text-xs font-bold"
                title="Credits used to unlock Line Manager WhatsApp, Email & LinkedIn"
              >
                <span>Contacts: {contactCreditsLeft}</span>
              </div>
            </div>

            <div className="flex md:hidden items-center gap-1.5 text-[11px] font-semibold">
              <Link
                href="/profile"
                className="px-2 py-1 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200"
              >
                My CV
              </Link>
              <Link
                href="/tools"
                className="px-2 py-1 rounded-lg bg-blue-50 text-blue-700 border border-blue-200"
              >
                Tools
              </Link>
              <Link
                href="/simulator"
                className="px-2 py-1 rounded-lg bg-gray-100 text-gray-700"
              >
                Voice
              </Link>
              <Link
                href="/settings"
                className="px-2 py-1 rounded-lg bg-gray-100 text-gray-700"
              >
                Settings
              </Link>
            </div>

            {/* Desktop-only action buttons */}
            <div className="hidden md:flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowPaymentModal(true)}
                className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-2xs hover:scale-105 active:scale-95 transition-all cursor-pointer whitespace-nowrap"
              >
                + Buy Credits
              </button>

              <Link
                href="/profile"
                className="text-xs font-semibold text-emerald-700 bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 px-2.5 py-1.5 rounded-lg transition-colors inline-flex items-center gap-1"
              >
                My CV
              </Link>

              <Link
                href="/tools"
                className="text-xs font-semibold text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-2.5 py-1.5 rounded-lg transition-colors inline-flex items-center gap-1"
              >
                UAE Tools
              </Link>

              <Link
                href="/simulator"
                className="text-xs font-semibold text-gray-600 hover:text-blue-600 hover:bg-gray-100 px-2.5 py-1.5 rounded-lg transition-colors inline-flex items-center gap-1"
              >
                Simulator
              </Link>

              <Link
                href="/settings"
                className="text-xs font-semibold text-gray-600 hover:text-blue-600 hover:bg-gray-100 px-2.5 py-1.5 rounded-lg transition-colors inline-flex items-center gap-1"
              >
                Settings
              </Link>

              {isAdmin && (
                <Link
                  href="/admin"
                  className="text-xs font-bold text-red-700 bg-red-50 hover:bg-red-100 px-2.5 py-1.5 rounded-lg border border-red-200 transition-colors flex items-center gap-1"
                >
                  Admin
                </Link>
              )}

              <button
                type="button"
                onClick={() => api.logout()}
                className="text-xs text-gray-500 hover:text-gray-900 font-medium transition-colors cursor-pointer"
              >
                Sign Out
              </button>
            </div>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-6xl mx-auto px-3 sm:px-4 py-5 sm:py-8 space-y-6 sm:space-y-8 min-w-0 animate-in fade-in duration-300">
        <JourneyStepper
          currentStep={
            applications.some((a) => a.is_unlocked) ||
            Object.keys(unlockedHunterApps).length > 0
              ? 3
              : 2
          }
          variant="light"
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
            <section className="bg-white rounded-3xl border border-blue-200 shadow-xs p-5 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <span className="text-[10px] font-black uppercase tracking-wider text-blue-700 bg-blue-50 border border-blue-200 px-2.5 py-0.5 rounded-full">
                    Weekly Co-Pilot
                  </span>
                  <h2 className="text-sm font-extrabold text-gray-900 mt-1">
                    This Week&apos;s AI Job-Hunt Plan
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => setShowWeeklyPlan((prev) => !prev)}
                  className="text-xs font-semibold text-gray-600 hover:text-gray-900 border border-gray-200 px-3 py-1 rounded-xl cursor-pointer"
                >
                  {showWeeklyPlan ? "Collapse" : "Expand Plan"}
                </button>
              </div>

              {showWeeklyPlan && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                  <div className="bg-slate-50 border border-slate-200 rounded-2xl p-3.5 space-y-2 min-w-0">
                    <div className="text-xs font-bold text-slate-900">
                      Top High-Match UAE Roles to Unlock ({priorityRoles.length})
                    </div>
                    {priorityRoles.length === 0 ? (
                      <p className="text-xs text-slate-500">All visible roles are already unlocked or queued.</p>
                    ) : (
                      <div className="space-y-2">
                        {priorityRoles.map(({ job, idx }) => (
                          <div
                            key={`${job.company_name}-${job.job_title}-${idx}`}
                            className="flex items-center justify-between gap-2 bg-white border border-slate-200 rounded-xl px-3 py-2"
                          >
                            <div className="min-w-0">
                              <div className="text-xs font-bold text-gray-900 truncate">{job.job_title}</div>
                              <div className="text-[11px] text-gray-500 truncate">
                                {job.company_name} {job.external_job_id ? `• ${job.external_job_id}` : ""}
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={() => {
                                setConfirmedGapSkills([]);
                                setPackPreviewTarget({ job, cardIndex: idx });
                              }}
                              className="shrink-0 px-2.5 py-1 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-[11px] font-bold cursor-pointer"
                            >
                              Preview Pack
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="bg-amber-50/60 border border-amber-200 rounded-2xl p-3.5 space-y-2 min-w-0">
                    <div className="text-xs font-bold text-amber-950">
                      Day-3 Follow-Up Reminders Due ({dueFollowups.length})
                    </div>
                    {dueFollowups.length === 0 ? (
                      <p className="text-xs text-amber-800/80">
                        No overdue Day-3 follow-ups yet. Mark unlocked packs as &ldquo;Applied&rdquo; to trigger Day-3 alerts.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {dueFollowups.slice(0, 3).map((app) => (
                          <div
                            key={app.id}
                            className="flex items-center justify-between gap-2 bg-white border border-amber-200 rounded-xl px-3 py-2"
                          >
                            <div className="min-w-0">
                              <div className="text-xs font-bold text-gray-900 truncate">
                                {app.job_posting?.job_title}
                              </div>
                              <div className="text-[11px] text-gray-500 truncate">
                                {app.job_posting?.company_name}
                              </div>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <a
                                href={buildDay3FollowUpGmailUrl(app)}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="px-2.5 py-1 bg-amber-500 hover:bg-amber-600 text-white rounded-lg text-[11px] font-bold"
                              >
                                Send Gmail
                              </a>
                              <button
                                type="button"
                                disabled={updatingStatusId === app.id}
                                onClick={() => handleUpdatePipelineStatus(app.id, "followup_sent")}
                                className="px-2 py-1 bg-white border border-gray-300 hover:border-blue-400 text-gray-700 rounded-lg text-[11px] font-semibold cursor-pointer"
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
          <div className="bg-amber-50 border border-amber-300 rounded-2xl px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-amber-950">
            <div>
              <strong>Candidate Proxy Mode Active:</strong> Searching &amp; generating 100% white-label packages on behalf of{" "}
              <strong>{proxyCandidate.candidate_override.full_name}</strong> ({proxyCandidate.candidate_override.target_job_title}) at 0 AED.
              Delivery: <strong>{proxyCandidate.delivery_email || user?.email}</strong>.
            </div>
            <button
              type="button"
              onClick={() => {
                if (typeof window !== "undefined") {
                  sessionStorage.removeItem("flexir_proxy_candidate");
                }
                setProxyCandidate(null);
              }}
              className="px-3 py-1.5 rounded-xl bg-amber-200 hover:bg-amber-300 text-amber-950 font-bold cursor-pointer shrink-0"
            >
              Exit Proxy Mode
            </button>
          </div>
        )}

        {/* Refund Toast Alert */}
        {refundToast && (
          <div className="fixed top-16 right-4 z-50 bg-red-600 text-white px-4 py-3 rounded-2xl shadow-xl text-xs font-bold flex items-center gap-2 animate-in slide-in-from-top-4 duration-300">
            <span>⚠️</span>
            <span>Search failed. Credit refunded.</span>
          </div>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-xs flex justify-between items-center animate-in fade-in">
            <span>{typeof error === "string" ? error : JSON.stringify(error)}</span>
            <button onClick={() => setError("")} className="font-bold ml-4">✕</button>
          </div>
        )}

        {/* Viral "Give 1, Get 1 Free" Referral Wallet Card */}
        {user?.referral_code && (
          <section className="bg-gradient-to-r from-slate-900 via-blue-950 to-slate-900 text-white rounded-3xl border border-blue-800/60 p-4 sm:p-5 shadow-md flex flex-col md:flex-row md:items-center justify-between gap-4 min-w-0">
            <div className="space-y-1 min-w-0 flex-1">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[10px] font-black uppercase tracking-wider bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 px-2.5 py-0.5 rounded-full">
                  Give 1, Get 1 Free
                </span>
                <h3 className="text-sm font-extrabold">Share &amp; Earn Free Unlocks</h3>
                <span className="text-[11px] font-bold bg-blue-900/70 text-blue-200 px-2.5 py-0.5 rounded-full">
                  {user.referral_count || 0} Referrals
                </span>
              </div>
              <p className="text-xs text-slate-300">
                Share your invite link. When a friend completes their first paid unlock (10 AED+) or wallet top-up, you automatically earn{" "}
                <strong className="text-emerald-300">+10 vacancy credits (1 free unlock)</strong>.
              </p>
              <div className="text-[11px] font-mono text-blue-200 bg-slate-950/70 border border-slate-800 rounded-xl px-3 py-1.5 block w-full max-w-full break-all">
                {refLink}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard.writeText(refLink);
                  setCopiedReferral(true);
                  setTimeout(() => setCopiedReferral(false), 2500);
                }}
                className="px-4 py-2 bg-white hover:bg-gray-100 text-slate-900 rounded-xl text-xs font-bold cursor-pointer transition-all"
              >
                {copiedReferral ? "Copied Link" : "Copy Link"}
              </button>
              <a
                href={`https://wa.me/?text=${encodeURIComponent(
                  `Get your 1st tailored GCC CV, Cover Letter & Hiring Manager outreach FREE here: ${refLink}`
                )}`}
                target="_blank"
                rel="noopener noreferrer"
                className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-bold transition-all"
              >
                Share on WhatsApp
              </a>
            </div>
          </section>
        )}

        {/* Top Tabs: Analyze Job / Community / Analytics with Fade Transition */}
        <div className="flex flex-wrap gap-x-4 gap-y-1 sm:gap-x-6 border-b border-gray-200 min-w-0">
          <button
            onClick={() => setMainTab("analyze")}
            className={`pb-2.5 text-xs font-bold transition-all border-b-2 flex items-center gap-1.5 cursor-pointer ${
              mainTab === "analyze"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            <span>GCC Job Vacancies (Bot 3)</span>
          </button>

          <button
            onClick={() => setMainTab("community")}
            className={`pb-2.5 text-xs font-bold transition-all border-b-2 flex items-center gap-1.5 cursor-pointer ${
              mainTab === "community"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            <span>Community Board</span>
          </button>

          <button
            onClick={() => setMainTab("analytics")}
            className={`pb-2.5 text-xs font-bold transition-all border-b-2 flex items-center gap-1.5 cursor-pointer ${
              mainTab === "analytics"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            <span>Analytics &amp; Match Rates</span>
          </button>
        </div>

        {/* Tab 1: Analyze Job View */}
        {mainTab === "analyze" && (
          <div className="space-y-6 animate-in fade-in duration-300">
            {/* Hunter Bot (Bot 6) Job Search Header */}
            <div className="bg-white p-4 sm:p-6 rounded-3xl border border-gray-200 shadow-sm space-y-5 min-w-0">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xl">🎯</span>
                    <h2 className="text-base font-extrabold text-gray-900 tracking-tight">
                      Verified GCC Job Search
                    </h2>
                    <span className="bg-blue-100 text-blue-800 text-[10px] px-2.5 py-0.5 rounded-full font-black tracking-wide">
                      LIVE VACANCY FEED
                    </span>
                  </div>
                  <p className="text-xs text-gray-500 max-w-2xl leading-relaxed">
                    Browse real-time vacancies with verified company names and source IDs. Pick a match and create your watermark-free CV, Cover Letter &amp; Prep Pack in one click.
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0 bg-gray-50 border border-gray-200 px-3 py-2 rounded-2xl">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
                  <div className="text-right">
                    <div className="text-[11px] font-bold text-gray-900">
                      {candidateName || user?.full_name || "Muhammed Ansheed"}
                    </div>
                    <div className="text-[9px] font-bold text-emerald-700 uppercase tracking-tight">
                      {hasSub ? "Unlimited Pro Member" : `${vacancyCreditsLeft} Vacancy Credits`}
                    </div>
                  </div>
                </div>
              </div>

              {/* Search Form */}
              <form onSubmit={handleSearchJobs} className="grid grid-cols-1 md:grid-cols-12 gap-3 pt-1">
                <div className="md:col-span-4 space-y-1">
                  <label className="text-[11px] font-bold text-gray-700 uppercase tracking-wider block">
                    Target Job Title
                  </label>
                  <div className="relative">
                    <input
                      type="text"
                      placeholder="e.g. Software Engineer, Accountant, Nurse..."
                      value={targetJobTitle}
                      onChange={(e) => setTargetJobTitle(e.target.value)}
                      className="w-full pl-9 pr-4 py-2.5 bg-gray-50/80 border border-gray-200 rounded-2xl text-xs font-medium focus:bg-white focus:ring-2 focus:ring-blue-600 focus:border-blue-600 outline-none transition-all placeholder:text-gray-400"
                    />
                    <span className="absolute left-3 top-2.5 text-gray-400 text-sm">💼</span>
                  </div>
                </div>

                <div className="md:col-span-3 space-y-1">
                  <label className="text-[11px] font-bold text-gray-700 uppercase tracking-wider block">
                    LinkedIn ID / URL
                  </label>
                  <input
                    type="text"
                    placeholder="linkedin.com/in/your-id"
                    value={linkedInSearchId}
                    onChange={(e) => setLinkedInSearchId(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-gray-50/80 border border-gray-200 rounded-2xl text-xs font-medium focus:bg-white focus:ring-2 focus:ring-blue-600 focus:border-blue-600 outline-none transition-all placeholder:text-gray-400"
                  />
                </div>

                <div className="md:col-span-2 space-y-1">
                  <label className="text-[11px] font-bold text-gray-700 uppercase tracking-wider block">
                    Company (Optional)
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. Shipa, Careem"
                    value={targetCompanyFilter}
                    onChange={(e) => setTargetCompanyFilter(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-gray-50/80 border border-gray-200 rounded-2xl text-xs font-medium focus:bg-white focus:ring-2 focus:ring-blue-600 focus:border-blue-600 outline-none transition-all placeholder:text-gray-400"
                  />
                </div>

                <div className="md:col-span-3 space-y-1">
                  <label className="text-[11px] font-bold text-gray-700 uppercase tracking-wider block">
                    Target Country
                  </label>
                  <div className="relative">
                    <select
                      value={targetCountry}
                      onChange={(e) => setTargetCountry(e.target.value)}
                      className="w-full pl-9 pr-8 py-2.5 bg-gray-50/80 border border-gray-200 rounded-2xl text-xs font-medium focus:bg-white focus:ring-2 focus:ring-blue-600 focus:border-blue-600 outline-none transition-all cursor-pointer appearance-none text-gray-800"
                    >
                      <option value="ae">United Arab Emirates (UAE)</option>
                      <option value="sa">Saudi Arabia (KSA)</option>
                      <option value="qa">Qatar</option>
                      <option value="kw">Kuwait</option>
                      <option value="bh">Bahrain</option>
                      <option value="om">Oman</option>
                      <option value="gb">United Kingdom (UK)</option>
                      <option value="us">United States (US)</option>
                    </select>
                    <span className="absolute left-3 top-2.5 text-gray-400 text-sm">🌍</span>
                    <span className="absolute right-3 top-3 text-gray-400 text-[10px] pointer-events-none">▼</span>
                  </div>
                </div>

                <div className="md:col-span-12 flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[11px] font-bold text-gray-600 uppercase tracking-wider">
                      Document Language:
                    </span>
                    <div className="inline-flex flex-wrap gap-1 rounded-xl border border-gray-200 bg-gray-50 p-1 text-xs font-bold max-w-full">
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
                          className={`px-3 py-1 rounded-lg transition-all cursor-pointer ${
                            docLanguage === opt.id
                              ? "bg-blue-600 text-white shadow-2xs"
                              : "text-gray-600 hover:text-gray-900"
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
                    className="w-full md:w-auto px-6 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white font-bold rounded-2xl text-xs shadow-sm hover:scale-[1.02] active:scale-95 transition-all flex items-center justify-center gap-2 cursor-pointer h-[42px]"
                  >
                    {searchingJobs ? (
                      <>
                        <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                        <span>Searching...</span>
                      </>
                    ) : (
                      <span>🔍 Find Jobs (Free)</span>
                    )}
                  </button>
                </div>
              </form>

              {/* Feed Source & Work Mode Discovery Tabs */}
              <div className="pt-3 border-t border-gray-100 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[11px] font-bold text-gray-600 uppercase tracking-wider">
                    Feed Source:
                  </span>
                  <div className="inline-flex flex-wrap rounded-xl border border-gray-200 bg-gray-50 p-1 text-xs font-bold gap-1 max-w-full">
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
                        className={`px-3 py-1 rounded-lg transition-all cursor-pointer ${
                          sourceTypeFilter === src.id
                            ? "bg-slate-900 text-white shadow-2xs"
                            : "text-gray-600 hover:text-gray-900"
                        }`}
                      >
                        {src.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[11px] font-bold text-gray-600 uppercase tracking-wider">
                    Work Mode:
                  </span>
                  <div className="inline-flex flex-wrap rounded-xl border border-gray-200 bg-gray-50 p-1 text-xs font-bold gap-1">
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
                        className={`px-3 py-1 rounded-lg transition-all cursor-pointer ${
                          workModeFilter === wm.id
                            ? "bg-emerald-600 text-white shadow-2xs"
                            : "text-gray-600 hover:text-gray-900"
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
              <div className="bg-blue-50 border border-blue-200 text-blue-900 px-4 py-3 rounded-2xl text-xs flex items-center justify-between shadow-sm animate-in slide-in-from-top-2 duration-300">
                <div className="flex items-center gap-2.5">
                  <span className="text-base">🚀</span>
                  <span className="font-medium">{appliedJobToast}</span>
                </div>
                <button
                  onClick={() => setAppliedJobToast(null)}
                  className="text-blue-700 hover:text-blue-900 font-bold ml-4 cursor-pointer"
                >
                  ✕
                </button>
              </div>
            )}

            {/* Hunter Job Results List */}
            <section className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-extrabold text-gray-900 flex items-center gap-2">
                  <span>📋</span>
                  <span>Discovered Vacancies ({hunterJobs.length})</span>
                </h3>
                <span className="text-xs text-gray-500 font-medium">
                  Aggregated from LinkedIn, Bayt, Indeed & Portals
                </span>
              </div>

              {generatingJobId && (
                <div
                  role="status"
                  aria-live="polite"
                  className="bg-blue-50 border border-blue-200 rounded-2xl px-4 py-3 flex items-center gap-3 text-xs font-bold text-blue-900 shadow-2xs"
                >
                  <span className="w-4 h-4 border-2 border-blue-600 border-t-transparent rounded-full animate-spin shrink-0" />
                  <span>{GENERATION_PROGRESS_STEPS[genProgressIdx]}</span>
                </div>
              )}

              {searchingJobs ? (
                <div className="text-center py-12 bg-white rounded-3xl border border-gray-200 space-y-3">
                  <div className="w-8 h-8 border-3 border-blue-600 border-t-transparent rounded-full animate-spin mx-auto" />
                  <p className="text-gray-700 text-xs font-semibold">Scanning verified UAE &amp; GCC openings...</p>
                </div>
              ) : hunterJobs.length === 0 ? (
                <div className="text-center py-10 px-4 bg-white rounded-3xl border border-gray-200 space-y-4">
                  <p className="text-gray-800 text-xs font-bold">
                    No live vacancies found right now — try broadening your job title or pick a popular UAE role:
                  </p>
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    {POPULAR_UAE_ROLES.map((rolePreset) => (
                      <button
                        key={rolePreset}
                        type="button"
                        onClick={() => runQuickJobSearch(rolePreset)}
                        className="px-3.5 py-1.5 rounded-full bg-blue-50 hover:bg-blue-100 text-blue-800 border border-blue-200 text-xs font-bold cursor-pointer transition-colors"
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
                    const cardTailoredScore =
                      sessionUnlocked?.tailored_ats_score ||
                      sessionUnlocked?.fit_score ||
                      existingUnlockedApp?.fit_score ||
                      92;
                    const cardBaselineScore = sessionUnlocked?.baseline_ats_score;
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

                    const publisherLower = (job.publisher || "").toLowerCase();
                    const publisherBadge =
                      publisherLower.includes("linkedin")
                        ? "bg-sky-50 text-sky-700 border-sky-200"
                        : publisherLower.includes("bayt")
                        ? "bg-rose-50 text-rose-700 border-rose-200"
                        : publisherLower.includes("indeed")
                        ? "bg-indigo-50 text-indigo-700 border-indigo-200"
                        : "bg-emerald-50 text-emerald-700 border-emerald-200";

                    return (
                      <div
                        key={jobKey}
                        className={`bg-white p-6 rounded-3xl border shadow-xs hover:shadow-md transition-all space-y-4 ${
                          isCardUnlocked
                            ? "border-emerald-300 ring-1 ring-emerald-100"
                            : "border-gray-200 hover:border-blue-400"
                        }`}
                      >
                        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                          <div className="space-y-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${publisherBadge}`}>
                                via {job.source_board || job.publisher || "Web"}
                              </span>
                              <span className="text-xs font-extrabold text-gray-900">
                                {job.company_name}
                              </span>
                              {job.location && (
                                <span className="text-[11px] text-gray-500 font-medium">
                                  • {job.location}
                                </span>
                              )}
                              {job.external_job_id && (
                                <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-800 border border-slate-300">
                                  ID: {job.external_job_id} ({job.source_board || job.publisher || "Board"})
                                </span>
                              )}
                              {job.posted_date && (
                                <span className="text-[11px] text-gray-400 font-medium">
                                  • {job.posted_date}
                                </span>
                              )}
                              {job.source_badge && (
                                <span
                                  className={`text-[10px] font-extrabold px-2.5 py-0.5 rounded-full border ${
                                    job.source_badge.includes("Warm")
                                      ? "bg-purple-50 text-purple-800 border-purple-200"
                                      : "bg-indigo-50 text-indigo-800 border-indigo-200"
                                  }`}
                                >
                                  {job.source_badge}
                                </span>
                              )}
                              {job.work_mode && (
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-gray-100 text-gray-700 border border-gray-200 capitalize">
                                  {job.work_mode}
                                </span>
                              )}
                              {job.company_careers_url && (
                                <a
                                  href={job.company_careers_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 hover:bg-emerald-100 transition-colors"
                                >
                                  Company Careers Portal ↗
                                </a>
                              )}
                              {job.verified_live_label && (
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-teal-50 text-teal-700 border border-teal-200">
                                  {job.verified_live_label}
                                </span>
                              )}
                              {job.expat_eligibility_badge && (
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                                  {job.expat_eligibility_badge}
                                </span>
                              )}
                              {job.warning_flags?.map((flag) => (
                                <span
                                  key={flag}
                                  className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200"
                                >
                                  {flag}
                                </span>
                              ))}
                              {isCardUnlocked && (
                                <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                                  {cardBaselineScore && cardBaselineScore > 0
                                    ? `Estimated Keyword Alignment: ${cardBaselineScore}% -> ${cardTailoredScore}%`
                                    : `Unlocked • ${cardTailoredScore}% Estimated Keyword Alignment`}
                                </span>
                              )}
                            </div>
                            <h4 className="text-base font-extrabold text-gray-900 tracking-tight">
                              {job.job_title}
                            </h4>
                          </div>

                          {isCardUnlocked && resolvedApplyUrl && (
                            <a
                              href={resolvedApplyUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-xs bg-emerald-600 hover:bg-emerald-700 text-white px-3.5 py-2 rounded-xl font-bold inline-flex items-center gap-1.5 shadow-xs shrink-0 transition-all"
                            >
                              <span>Apply on Company Portal</span>
                              <span>↗</span>
                            </a>
                          )}
                        </div>

                        {job.job_description && (
                          <p className="text-xs text-gray-600 leading-relaxed font-sans line-clamp-3">
                            {job.job_description}
                          </p>
                        )}

                        {(job.visa_feasibility_note || job.match_rationale) && (
                          <div className="rounded-2xl bg-slate-50 border border-slate-200/80 px-3.5 py-2.5 space-y-1 text-[11px] text-slate-700">
                            {job.match_rationale && (
                              <p>
                                <span className="font-bold text-slate-900">Why it fits: </span>
                                {job.match_rationale}
                              </p>
                            )}
                            {job.visa_feasibility_note && (
                              <p className="text-slate-600">
                                <span className="font-semibold text-slate-800">Visa Guidance: </span>
                                {job.visa_feasibility_note}
                              </p>
                            )}
                          </div>
                        )}

                        {isCardUnlocked && activeAppId ? (
                          <div className="pt-3 border-t border-emerald-100 space-y-3">
                            {((sessionUnlocked?.added_keywords && sessionUnlocked.added_keywords.length > 0) ||
                              (sessionUnlocked?.diff_highlights && sessionUnlocked.diff_highlights.length > 0)) && (
                              <div className="bg-slate-50 border border-slate-200 rounded-2xl p-3 space-y-1.5">
                                <div className="flex items-center justify-between gap-2 flex-wrap">
                                  <span className="text-[10px] font-extrabold uppercase tracking-wider text-slate-700">
                                    Truth-Lock Diff (Fact-Checked Against Your Profile)
                                  </span>
                                  {typeof sessionUnlocked.revisions_remaining === "number" && (
                                    <span className="text-[10px] font-semibold text-blue-700 bg-blue-50 border border-blue-200 px-2 py-0.5 rounded-full">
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
                                        className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200"
                                      >
                                        + {kw}
                                      </span>
                                    ))}
                                  </div>
                                )}
                                {sessionUnlocked.diff_highlights && sessionUnlocked.diff_highlights.length > 0 && (
                                  <ul className="space-y-0.5 text-[11px] text-slate-600 list-disc pl-4">
                                    {sessionUnlocked.diff_highlights.map((item, dIdx) => (
                                      <li key={dIdx}>{item}</li>
                                    ))}
                                  </ul>
                                )}
                              </div>
                            )}
                            {cardKeywords.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1.5 bg-emerald-50/70 border border-emerald-200/80 rounded-xl px-3 py-2">
                                <span className="text-[10px] font-bold uppercase tracking-wide text-emerald-800 mr-1">
                                  Top Added Keywords:
                                </span>
                                {cardKeywords.map((kw) => (
                                  <span
                                    key={kw}
                                    className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-white text-emerald-800 border border-emerald-200"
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
                                  className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-800 rounded-xl text-xs font-bold transition-all cursor-pointer"
                                >
                                  {downloadingPdf === "cv" ? "Downloading CV..." : "Download ATS CV (PDF)"}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleDownloadPdf(activeAppId, "cover_letter")}
                                  disabled={Boolean(downloadingPdf)}
                                  className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-800 rounded-xl text-xs font-bold transition-all cursor-pointer"
                                >
                                  {downloadingPdf === "cover_letter" ? "Downloading..." : "Download Cover Letter (PDF)"}
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    api.downloadAssetDocx(
                                      activeAppId,
                                      "cv",
                                      `${job.job_title.replace(/[^a-zA-Z0-9]/g, "_")}_CV.docx`
                                    ).catch((err: unknown) => {
                                      console.warn("DOCX download failed:", err);
                                      setError(err instanceof Error ? err.message : "CV DOCX download failed. Please try again.");
                                    })
                                  }
                                  className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-800 rounded-xl text-xs font-bold transition-all cursor-pointer"
                                >
                                  CV (DOCX)
                                </button>
                                <button
                                  type="button"
                                  onClick={() => viewDetail(activeAppId)}
                                  className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition-all cursor-pointer"
                                >
                                  View Full Package
                                </button>
                                <button
                                  type="button"
                                  onClick={() => router.push(`/simulator?application_id=${activeAppId}&autostart=1`)}
                                  className="px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold inline-flex items-center gap-1.5 shadow-xs transition-all cursor-pointer"
                                >
                                  <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><line x1="12" x2="12" y1="19" y2="22" /></svg>
                                  <span>Voice Mock Interview</span>
                                </button>
                              </div>

                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    await viewDetail(activeAppId);
                                    setActiveAssetTab("direct_contact");
                                  } catch (err: unknown) {
                                    console.warn("Line manager view failed:", err);
                                    setError(
                                      err instanceof Error
                                        ? err.message
                                        : "Could not load line manager details. Please try again."
                                    );
                                  }
                                }}
                                className="px-3.5 py-1.5 bg-purple-600 hover:bg-purple-700 text-white rounded-xl text-xs font-bold transition-all cursor-pointer"
                              >
                                {hasMgrUnlocked
                                  ? "View Line Manager"
                                  : isAdmin
                                  ? "Unlock Line Manager (Free for Admin)"
                                  : "Unlock Line Manager (10 AED)"}
                              </button>
                            </div>

                            {existingUnlockedApp && (
                              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-emerald-100">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="text-[10px] font-bold uppercase tracking-wider text-gray-500 mr-1">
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
                                        className={`px-2.5 py-1 rounded-full text-[10px] font-bold border cursor-pointer transition-all ${
                                          active
                                            ? "bg-blue-600 text-white border-blue-600"
                                            : st.id === "followup_sent" && cardFollowupDue
                                            ? "bg-amber-50 text-amber-800 border-amber-300 hover:border-amber-500"
                                            : "bg-white text-gray-600 border-gray-200 hover:border-blue-400"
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
                                    className="px-3 py-1 bg-amber-500 hover:bg-amber-600 text-white rounded-lg text-[11px] font-bold"
                                  >
                                    Send Day-3 Follow-Up in Gmail ↗
                                  </a>
                                )}
                              </div>
                            )}
                          </div>
                        ) : (
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-gray-100">
                            <div className="text-[11px] text-gray-500 font-medium flex flex-wrap items-center gap-2">
                              <span>Tailored ATS CV + STAR Cover Letter + Interview Pack + Direct Apply Link</span>
                              {job.source_board === "LinkedIn Post" && (job.apply_url || job.job_url) && (
                                <a
                                  href={job.apply_url || job.job_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="px-2.5 py-1 bg-purple-50 hover:bg-purple-100 text-purple-800 border border-purple-200 rounded-lg font-bold"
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
                              className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white rounded-xl text-xs font-bold shadow-xs hover:scale-105 active:scale-95 transition-all flex items-center justify-center gap-2 cursor-pointer whitespace-nowrap"
                            >
                              {isGenerating ? (
                                <>
                                  <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                                  <span>{GENERATION_PROGRESS_STEPS[genProgressIdx]}</span>
                                </>
                              ) : (
                                <span>Send White-Label Pack</span>
                              )}
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Application Cards List ("My Packs") */}
            <section className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-gray-900">Your Application Pipeline &amp; My Packs</h2>
                  <p className="text-[11px] text-gray-500">Search saved packs by company, role title, or date window and use your free 30-day revision.</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={packSearchQuery}
                    onChange={(e) => setPackSearchQuery(e.target.value)}
                    placeholder="Filter My Packs (company or role)..."
                    className="px-3 py-1.5 border border-gray-300 bg-white rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none w-52"
                  />
                  <select
                    value={packDateFilter}
                    onChange={(e) => setPackDateFilter(e.target.value as "all" | "7d" | "30d")}
                    className="px-3 py-1.5 border border-gray-300 bg-white rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                  >
                    <option value="all">All Dates</option>
                    <option value="7d">Last 7 Days</option>
                    <option value="30d">Last 30 Days</option>
                  </select>
                  {applications.some((a) => a.status === "preparing" || a.status === "analyzing") && (
                    <div className="flex items-center gap-2 text-xs font-semibold text-blue-700 bg-blue-50 border border-blue-200 px-3 py-1 rounded-full animate-pulse">
                      <span className="w-2 h-2 rounded-full bg-blue-600 animate-ping" />
                      <span>Synthesizing assets... (Live auto-polling)</span>
                    </div>
                  )}
                  <span className="text-xs text-gray-500">{applications.length} applications</span>
                </div>
              </div>

              {applications.length === 0 ? (
                <div className="text-center py-12 bg-white rounded-3xl border border-gray-200">
                  <p className="text-gray-500 text-xs">No applications analyzed yet. Paste a job opportunity above.</p>
                </div>
              ) : (
                <div className="space-y-4">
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
                    const radius = 22;
                    const circumference = 2 * Math.PI * radius;
                    const ringColor =
                      app.fit_score >= 80 ? "stroke-emerald-500" : app.fit_score >= 60 ? "stroke-amber-500" : "stroke-red-500";
                    const followupDue = isAppFollowupDue(app);
                    const trackerStatus = app.application_status || "unlocked";

                    return (
                      <div
                        key={app.id}
                        className={`p-5 rounded-3xl border shadow-sm hover:shadow-md transition-all flex flex-col md:flex-row md:items-center justify-between gap-5 animate-in slide-in-from-bottom-3 duration-300 ${
                          followupDue
                            ? "bg-amber-50/40 border-amber-400 ring-1 ring-amber-200"
                            : "bg-white border-gray-200 hover:border-blue-400"
                        }`}
                      >
                        <div className="flex items-start sm:items-center gap-4 flex-1">
                          {/* Animated Fit Score Ring */}
                          <div className="relative w-14 h-14 shrink-0 flex items-center justify-center">
                            <svg className="w-full h-full transform -rotate-90" viewBox="0 0 56 56">
                              <circle cx="28" cy="28" r={radius} className="stroke-gray-100" strokeWidth="5" fill="transparent" />
                              <circle
                                cx="28"
                                cy="28"
                                r={radius}
                                className={`${ringColor} transition-all duration-1000 ease-out`}
                                strokeWidth="5"
                                strokeDasharray={circumference}
                                strokeDashoffset={circumference - ((app.fit_score || 0) / 100) * circumference}
                                strokeLinecap="round"
                                fill="transparent"
                              />
                            </svg>
                            <span className="absolute text-xs font-black text-gray-900">{app.fit_score}%</span>
                          </div>

                          <div className="space-y-1.5 flex-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <h3 className="font-bold text-gray-900 text-sm">{app.job_posting?.job_title}</h3>
                              <span className="text-xs text-gray-500">at {app.job_posting?.company_name}</span>
                              <span
                                className={`text-[10px] px-2 py-0.5 rounded-full font-bold uppercase ${
                                  app.status === "package_ready"
                                    ? "bg-green-100 text-green-800"
                                    : app.status === "outreach_sent"
                                    ? "bg-purple-100 text-purple-800"
                                    : app.status === "preparing" || app.status === "analyzing"
                                    ? "bg-blue-100 text-blue-800 animate-pulse"
                                    : "bg-amber-100 text-amber-800"
                                }`}
                              >
                                {app.status.replace("_", " ")}
                              </span>

                              {app.is_unlocked && (
                                <span className="text-[10px] px-2 py-0.5 rounded-full font-bold uppercase bg-emerald-100 text-emerald-800 border border-emerald-200">
                                  ✓ UNLOCKED
                                </span>
                              )}

                              {followupDue && (
                                <span className="text-[10px] px-2.5 py-0.5 rounded-full font-bold bg-amber-100 text-amber-900 border border-amber-300">
                                  Day-3 Follow-Up Due
                                </span>
                              )}

                              {/* 5-Day Cadence Tracker Badge */}
                              {(() => {
                                if (app.status !== "outreach_sent") return null;
                                const sentAtStr = app.line_manager_info?.outreach_sent_at || app.created_at;
                                const sentAt = new Date(sentAtStr).getTime();
                                const diffDays = Math.floor((Date.now() - sentAt) / (1000 * 60 * 60 * 24));
                                if (diffDays >= 5) {
                                  return (
                                    <span className="text-[10px] px-2.5 py-0.5 rounded-full font-bold bg-red-100 text-red-800 border border-red-200 animate-pulse flex items-center gap-1 shadow-2xs">
                                      ⚠️ Follow-up Needed: Send a polite check-in.
                                    </span>
                                  );
                                }
                                return (
                                  <span className="text-[10px] px-2 py-0.5 rounded-full font-semibold bg-emerald-50 text-emerald-700 border border-emerald-100">
                                    ✓ Outreach Sent ({diffDays}d ago • Follow-up in {5 - diffDays}d)
                                  </span>
                                );
                              })()}
                            </div>

                            {/* Skills Tags */}
                            <div className="flex flex-wrap gap-1.5 pt-1">
                              {app.matched_skills?.slice(0, 5).map((s) => (
                                <span key={s} className="text-[10px] font-semibold bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded-full border border-emerald-100 animate-in fade-in duration-200">
                                  ✓ {s}
                                </span>
                              ))}
                              {app.missing_skills?.slice(0, 3).map((s) => (
                                <span key={s} className="text-[10px] font-semibold bg-red-50 text-red-700 px-2 py-0.5 rounded-full border border-red-100 animate-in fade-in duration-200">
                                  ✕ {s}
                                </span>
                              ))}
                            </div>

                            {/* Interactive Application Pipeline Tracker */}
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
                                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border cursor-pointer transition-all ${
                                      trackerStatus === st.id
                                        ? "bg-blue-600 text-white border-blue-600"
                                        : st.id === "followup_sent" && followupDue
                                        ? "bg-amber-50 text-amber-800 border-amber-300 hover:border-amber-500"
                                        : "bg-white text-gray-600 border-gray-200 hover:border-blue-400"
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
                                    className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500 hover:bg-amber-600 text-white"
                                  >
                                    Send Day-3 Follow-Up in Gmail ↗
                                  </a>
                                )}
                              </div>
                            )}
                          </div>
                        </div>

                        {/* Action Buttons */}
                        <div className="flex items-center gap-2 shrink-0">
                          {app.status === "preparing" || app.status === "analyzing" ? (
                            <div className="w-48 bg-blue-50 border border-blue-200 p-2.5 rounded-xl text-center space-y-1.5">
                              <div className="flex items-center justify-center gap-1.5">
                                <span className="w-2.5 h-2.5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
                                <span className="text-[11px] font-bold text-blue-700">
                                  {app.status === "analyzing" ? "Bot 3 analyzing..." : "Bot 4 writing..."}
                                </span>
                              </div>
                              <div className="w-full bg-blue-200 h-1.5 rounded-full overflow-hidden">
                                <div className="bg-blue-600 h-full w-2/3 animate-pulse" />
                              </div>
                            </div>
                          ) : app.status === "package_ready" || app.status === "outreach_sent" ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                onClick={() => router.push(`/simulator?application_id=${app.id}&autostart=1`)}
                                className="px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all inline-flex items-center gap-1.5 cursor-pointer"
                              >
                                <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><line x1="12" x2="12" y1="19" y2="22" /></svg>
                                <span>Voice Mock Interview</span>
                              </button>
                              <button
                                onClick={() => viewDetail(app.id)}
                                className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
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
                                    className="px-3.5 py-2 bg-blue-50 hover:bg-blue-100 text-blue-800 border border-blue-200 rounded-xl text-xs font-bold transition-all cursor-pointer disabled:opacity-60"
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
                              onClick={() => handlePrepare(app.id)}
                              disabled={preparingId === app.id}
                              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
                            >
                              <span>⚡</span> Generate Package
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </div>
        )}

        {/* Tab 2: Community View */}
        {mainTab === "community" && (
          <div className="space-y-6 animate-in fade-in duration-300">
            {/* Existing Community Job Feed Banner */}
            <div className="bg-white p-6 rounded-3xl border border-gray-200 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1">
                <span className="inline-flex px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-700 border border-blue-200">
                  Community Job Feed &amp; Verified Reviews
                </span>
                <h3 className="text-base font-bold text-gray-900">GCC Community Board</h3>
                <p className="text-xs text-gray-500 max-w-xl">
                  Browse peer-shared openings across UAE, KSA, and Qatar, or share your verified career experience below.
                </p>
              </div>
              <Link
                href="/community"
                className="inline-flex items-center justify-center px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-xl text-xs shadow-sm transition-all shrink-0"
              >
                Open Full Community Job Board
              </Link>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              {/* Write a Review Form */}
              <form
                onSubmit={handleCreateReview}
                className="lg:col-span-5 bg-white p-6 rounded-3xl border border-gray-200 shadow-sm space-y-4"
              >
                <div>
                  <h4 className="text-sm font-black text-gray-900">Write a Review (1-5 Stars)</h4>
                  <p className="text-xs text-gray-500 mt-0.5">
                    Help fellow GCC job seekers with transparent role-fit and interview feedback.
                  </p>
                </div>

                {reviewFeedback && (
                  <div
                    className={`px-3.5 py-2.5 rounded-xl text-xs font-medium border ${
                      reviewFeedback.type === "success"
                        ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                        : "bg-red-50 border-red-200 text-red-700"
                    }`}
                  >
                    {reviewFeedback.text}
                  </div>
                )}

                <div className="space-y-1.5">
                  <label className="block text-[11px] font-bold text-gray-700">Star Rating</label>
                  <div className="flex items-center gap-1.5">
                    {[1, 2, 3, 4, 5].map((star) => (
                      <button
                        key={star}
                        type="button"
                        onClick={() => setReviewRating(star)}
                        aria-label={`Rate ${star} stars`}
                        className="p-1 rounded-lg hover:bg-amber-50 transition-colors cursor-pointer"
                      >
                        <svg
                          className={`w-6 h-6 ${
                            star <= reviewRating
                              ? "fill-amber-400 text-amber-400"
                              : "fill-gray-200 text-gray-300"
                          }`}
                          viewBox="0 0 20 20"
                          fill="currentColor"
                        >
                          <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                        </svg>
                      </button>
                    ))}
                    <span className="text-xs font-bold text-gray-700 ml-1">{reviewRating} / 5</span>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-bold text-gray-700 mb-1">Display Name</label>
                    <input
                      type="text"
                      value={reviewDisplayName}
                      onChange={(e) => setReviewDisplayName(e.target.value)}
                      placeholder="e.g. Amina K."
                      maxLength={80}
                      className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs bg-white text-gray-900 focus:border-blue-500 outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-gray-700 mb-1">City</label>
                    <input
                      type="text"
                      value={reviewCity}
                      onChange={(e) => setReviewCity(e.target.value)}
                      placeholder="Dubai, Riyadh, Doha"
                      required
                      maxLength={80}
                      className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs bg-white text-gray-900 focus:border-blue-500 outline-none"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-[11px] font-bold text-gray-700 mb-1">Target Role</label>
                  <input
                    type="text"
                    value={reviewTargetRole}
                    onChange={(e) => setReviewTargetRole(e.target.value)}
                    placeholder="e.g. Product Manager, Sales Executive"
                    required
                    maxLength={120}
                    className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs bg-white text-gray-900 focus:border-blue-500 outline-none"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-bold text-gray-700 mb-1">Your Review</label>
                  <textarea
                    rows={4}
                    value={reviewComment}
                    onChange={(e) => setReviewComment(e.target.value)}
                    placeholder="Share how ATS tailoring, HR contacts, or mock interviews helped your GCC search..."
                    required
                    minLength={5}
                    maxLength={1200}
                    className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs bg-white text-gray-900 focus:border-blue-500 outline-none resize-y"
                  />
                </div>

                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
                  Community Guideline: Please share constructive career insights only and do not defame or target specific companies or recruiters.
                </div>

                <button
                  type="submit"
                  disabled={submittingReview}
                  className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-xl text-xs shadow-sm transition-all cursor-pointer disabled:opacity-50"
                >
                  {submittingReview ? "Publishing Review..." : "Publish Verified Review"}
                </button>
              </form>

              {/* Verified Community Reviews & Comments Feed */}
              <div className="lg:col-span-7 space-y-4">
                <div className="flex items-center justify-between px-1">
                  <h4 className="text-sm font-black text-gray-900">
                    Verified Candidate Reviews ({reviews.length})
                  </h4>
                  <Link href="/match" className="text-xs font-bold text-blue-600 hover:underline">
                    View Public Showcase
                  </Link>
                </div>

                {loadingReviews ? (
                  <div className="bg-white p-8 rounded-3xl border border-gray-200 text-center text-xs text-gray-500">
                    Loading verified community reviews...
                  </div>
                ) : reviews.length === 0 ? (
                  <div className="bg-white p-8 rounded-3xl border border-dashed border-gray-300 text-center space-y-2">
                    <p className="text-sm font-bold text-gray-900">No reviews yet</p>
                    <p className="text-xs text-gray-500">
                      Be the first candidate to share your GCC application experience on the left.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {reviews.map((rev) => {
                      const isExpanded = Boolean(expandedReviews[rev.id]);
                      const comments = rev.comments || [];
                      return (
                        <article
                          key={rev.id}
                          className="bg-white p-5 rounded-3xl border border-gray-200 shadow-sm space-y-3"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div className="space-y-1 min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-sm font-extrabold text-gray-900">{rev.display_name}</span>
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-50 text-blue-700 border border-blue-200">
                                  {rev.target_role}
                                </span>
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-gray-100 text-gray-700">
                                  {rev.city}
                                </span>
                                {rev.is_featured && (
                                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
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
                                        ? "fill-amber-400 text-amber-400"
                                        : "fill-gray-200 text-gray-300"
                                    }`}
                                    viewBox="0 0 20 20"
                                    fill="currentColor"
                                  >
                                    <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                                  </svg>
                                ))}
                                <span className="text-[11px] text-gray-400 ml-1">
                                  {new Date(rev.created_at).toLocaleDateString()}
                                </span>
                              </div>
                            </div>

                            <button
                              type="button"
                              onClick={() =>
                                setExpandedReviews((prev) => ({ ...prev, [rev.id]: !isExpanded }))
                              }
                              className="px-3 py-1.5 rounded-xl bg-gray-100 hover:bg-gray-200 text-[11px] font-bold text-gray-700 cursor-pointer transition-colors"
                            >
                              {isExpanded
                                ? `Hide Replies (${comments.length})`
                                : `Comments / Replies (${comments.length})`}
                            </button>
                          </div>

                          <p className="text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                            {rev.comment_text}
                          </p>

                          {isExpanded && (
                            <div className="pt-3 border-t border-gray-100 space-y-3">
                              {comments.length > 0 ? (
                                <div className="space-y-2">
                                  {comments.map((c) => (
                                    <div
                                      key={c.id}
                                      className="p-3 rounded-2xl bg-gray-50 border border-gray-200/80 space-y-1"
                                    >
                                      <div className="flex flex-wrap items-center justify-between gap-2">
                                        <div className="flex items-center gap-1.5">
                                          <span className="text-[11px] font-extrabold text-gray-900">
                                            {c.display_name}
                                          </span>
                                          {c.role_badge && (
                                            <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
                                              {c.role_badge}
                                            </span>
                                          )}
                                        </div>
                                        <span className="text-[10px] text-gray-400">
                                          {new Date(c.created_at).toLocaleDateString()}
                                        </span>
                                      </div>
                                      <p className="text-xs text-gray-700">{c.comment_text}</p>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <p className="text-[11px] text-gray-400">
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
                                  className="flex-1 px-3 py-2 border border-gray-300 rounded-xl text-xs bg-white text-gray-900 focus:border-blue-500 outline-none"
                                />
                                <button
                                  type="submit"
                                  disabled={submittingReplyId === rev.id}
                                  className="px-4 py-2 bg-gray-900 hover:bg-gray-800 text-white font-bold rounded-xl text-xs cursor-pointer disabled:opacity-50 shrink-0"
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

        {/* Tab 3: Analytics View */}
        {mainTab === "analytics" && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 animate-in fade-in duration-300">
            <div className="bg-white p-6 rounded-3xl border border-gray-200 shadow-sm space-y-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Average ATS Score</span>
              <div className="text-3xl font-black text-gray-900">84%</div>
              <p className="text-xs text-emerald-600 font-semibold">+18% higher than non-tailored CVs</p>
            </div>

            <div className="bg-white p-6 rounded-3xl border border-gray-200 shadow-sm space-y-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Unlocked Managers</span>
              <div className="text-3xl font-black text-purple-600">
                {applications.filter((a) => a.has_unlocked_manager).length}
              </div>
              <p className="text-xs text-gray-500">Direct executive reachouts sent</p>
            </div>

            <div className="bg-white p-6 rounded-3xl border border-gray-200 shadow-sm space-y-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Simulation Readiness</span>
              <div className="text-3xl font-black text-blue-600">8.8/10</div>
              <p className="text-xs text-gray-500">Average communication score</p>
            </div>
          </div>
        )}
      </main>

      {/* PAGE 4: PACKAGE MODAL (OVERLAY) */}
      {selectedApp && (() => {
        const isPackageReady =
          selectedApp.status === "package_ready" || selectedApp.status === "outreach_sent";
        const isPreparingOrAnalyzing =
          selectedApp.status === "preparing" || selectedApp.status === "analyzing";

        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 animate-in fade-in duration-200">
            <div className="bg-white rounded-3xl max-w-4xl w-full max-h-[88vh] flex flex-col shadow-2xl overflow-hidden border border-gray-100 animate-in slide-in-from-bottom-6 duration-300">
              {/* Modal Header */}
              <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/60">
                <div>
                  <h2 className="text-base font-bold text-gray-900">
                    {selectedApp.job_posting?.job_title || "Target Application"} Package
                  </h2>
                  <p className="text-xs text-gray-500">
                    {selectedApp.job_posting?.company_name} • Synthesized by Bot 4 (PrepBot)
                  </p>
                </div>
                <button
                  onClick={() => setSelectedApp(null)}
                  className="text-gray-400 hover:text-gray-700 text-lg font-bold p-1 hover:scale-105 active:scale-95 transition-transform"
                >
                  ✕
                </button>
              </div>

              {/* Sliding Underline Tabs */}
              <div className="flex flex-wrap border-b border-gray-200 px-4 sm:px-6 bg-white gap-2 sm:gap-3">
                {selectedApp.assets?.map((asset) => (
                  <button
                    key={asset.asset_type}
                    onClick={() => setActiveAssetTab(asset.asset_type)}
                    className={`py-3 px-3 text-xs font-semibold border-b-2 transition-all capitalize whitespace-nowrap cursor-pointer ${
                      activeAssetTab === asset.asset_type
                        ? "border-blue-600 text-blue-600 font-bold"
                        : "border-transparent text-gray-500 hover:text-gray-800"
                    }`}
                  >
                    {asset.asset_type === "cv" && "CV"}
                    {asset.asset_type === "cover_letter" && "Cover Letter"}
                    {asset.asset_type === "prep_pack" && "Prep & Simulator 🎙️"}
                    {asset.asset_type === "brief" && "Role Brief"}
                    {asset.ats_score && ` (${asset.ats_score}% ATS)`}
                  </button>
                ))}

                <button
                  key="direct_contact"
                  onClick={() => setActiveAssetTab("direct_contact")}
                  className={`py-3 px-3 text-xs font-semibold border-b-2 transition-all flex items-center gap-1.5 whitespace-nowrap cursor-pointer ${
                    activeAssetTab === "direct_contact"
                      ? "border-purple-600 text-purple-700 font-bold"
                      : "border-transparent text-gray-500 hover:text-gray-800"
                  }`}
                >
                  <span>👔</span> Line Manager
                  {!selectedApp.has_unlocked_manager && !managerUnlocked && (
                    <span className="text-[10px] bg-purple-100 text-purple-700 px-1.5 py-0.5 rounded font-bold uppercase ml-1">
                      {isAdmin ? "Free" : contactCreditsLeft > 0 ? "1 Contact" : "10 AED"}
                    </span>
                  )}
                </button>

                {(selectedApp.has_unlocked_manager ||
                  Boolean(managerUnlocked?.linkedin_url) ||
                  Boolean(selectedApp.line_manager_info?.linkedin_url)) && (
                  <button
                    key="outreach_sniper"
                    onClick={() => setActiveAssetTab("outreach")}
                    className={`py-3 px-3 text-xs font-semibold border-b-2 transition-all flex items-center gap-1.5 whitespace-nowrap cursor-pointer ${
                      activeAssetTab === "outreach"
                        ? "border-emerald-600 text-emerald-700 font-bold"
                        : "border-transparent text-gray-500 hover:text-gray-800"
                    }`}
                  >
                    <span>🎯</span> Outreach
                    <span className="text-[10px] bg-emerald-100 text-emerald-800 px-1.5 py-0.5 rounded font-bold uppercase ml-1">
                      Sniper
                    </span>
                  </button>
                )}
              </div>

              {/* Modal Body */}
              <div className="p-6 flex-1 overflow-y-auto bg-gray-50/40 space-y-6">
                {/* Status Polling Banner */}
                {isPreparingOrAnalyzing && (
                  <div className="bg-blue-50 border border-blue-200 p-4 rounded-2xl flex items-center justify-between animate-pulse">
                    <div className="flex items-center gap-3">
                      <span className="w-5 h-5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin shrink-0" />
                      <div>
                        <p className="text-xs font-bold text-blue-900">
                          Bot 4 is synthesizing your customized application assets...
                        </p>
                        <p className="text-[11px] text-blue-700">
                          Live polling every 3 seconds. Assets and email dispatch will unlock automatically when finished.
                        </p>
                      </div>
                    </div>
                    <span className="text-[10px] font-mono font-bold bg-blue-100 text-blue-800 px-2.5 py-1 rounded-full uppercase">
                      {selectedApp.status}
                    </span>
                  </div>
                )}

                {/* Empty state while preparing */}
                {(!selectedApp.assets || selectedApp.assets.length === 0) && isPreparingOrAnalyzing && activeAssetTab !== "direct_contact" && (
                  <div className="text-center py-16 bg-white rounded-3xl border border-gray-200 space-y-3">
                    <div className="w-10 h-10 border-3 border-blue-600 border-t-transparent rounded-full animate-spin mx-auto" />
                    <p className="text-xs font-bold text-gray-800">Generating ATS-optimized CV, Cover Letter, and STAR Prep Pack...</p>
                    <p className="text-[11px] text-gray-500">Auto-refreshing until synthesis completes.</p>
                  </div>
                )}
              {/* Direct Contact Tab */}
              {activeAssetTab === "direct_contact" && (() => {
                const currentManager = managerUnlocked || selectedApp.line_manager_info || managerPreview;

                // Check if linkedin_url is present and non-null (paid/unlocked)
                const isPaid = Boolean(
                  (managerUnlocked && managerUnlocked.linkedin_url) ||
                  (selectedApp.line_manager_info && selectedApp.line_manager_info.linkedin_url)
                );

                const activeUnlocked = managerUnlocked || (
                  selectedApp.line_manager_info?.linkedin_url
                    ? {
                        name: selectedApp.line_manager_info.name,
                        title: selectedApp.line_manager_info.title,
                        linkedin_url: selectedApp.line_manager_info.linkedin_url,
                        linkedin_search_url: selectedApp.line_manager_info.linkedin_search_url || null,
                        email: selectedApp.line_manager_info.email || "",
                        mx_valid: selectedApp.line_manager_info.mx_valid ?? null,
                        email_pattern: selectedApp.line_manager_info.email_pattern || null,
                        verification_status: selectedApp.line_manager_info.verification_status || null,
                        drafted_message: draftedMessage || "",
                        followup_message: null,
                        is_fallback: Boolean(selectedApp.line_manager_info.is_fallback),
                      }
                    : null
                );

                const previewInfo =
                  managerPreview ||
                  (selectedApp.line_manager_info
                    ? {
                        name: selectedApp.line_manager_info.name,
                        title: selectedApp.line_manager_info.title,
                        is_fallback: Boolean(selectedApp.line_manager_info.is_fallback),
                        note: selectedApp.line_manager_info.note || (selectedApp.line_manager_info.is_fallback ? "(Fallback: Executive level)" : null),
                      }
                    : null);

                // If linkedin_url is not null (paid), show contact details, MX badge, LinkedIn People search, and Open in Gmail
                if (isPaid && activeUnlocked?.linkedin_url) {
                  const companyLabel = selectedApp.job_posting?.company_name || "the company";
                  const roleLabel = selectedApp.job_posting?.job_title || "the open role";
                  const linkedInPeopleUrl =
                    activeUnlocked.linkedin_search_url ||
                    `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
                      `${activeUnlocked.title || ""} ${companyLabel}`.trim()
                    )}`;
                  const outreachText =
                    (activeUnlocked as any).drafted_message ||
                    draftedMessage ||
                    `Hi ${(activeUnlocked.name || "there").split(" ")[0]}, saw ${companyLabel} is hiring for ${roleLabel}. Would love to connect for a quick 15-minute chat next week.`;
                  const emailSubject = `quick note re: ${roleLabel} at ${companyLabel}`;
                  const directGmailUrl = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
                    activeUnlocked.email || ""
                  )}&su=${encodeURIComponent(emailSubject)}&body=${encodeURIComponent(outreachText)}`;
                  const day3Text =
                    (activeUnlocked as any).followup_message ||
                    `Hey ${(activeUnlocked.name || "there").split(" ")[0]}, quick bump on my note below in case it got buried. Still very keen on helping ${companyLabel} with ${roleLabel} - happy to share a brief overview this week.`;
                  const day3GmailUrl = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
                    activeUnlocked.email || ""
                  )}&su=${encodeURIComponent(`Re: ${emailSubject}`)}&body=${encodeURIComponent(day3Text)}`;

                  return (
                    <div className="space-y-5 max-w-2xl mx-auto animate-in fade-in duration-300">
                      <div className="bg-white border border-purple-100 rounded-3xl p-6 shadow-sm space-y-4">
                        <div className="pb-3 border-b border-gray-100 flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-[10px] font-bold text-emerald-700 bg-emerald-100 px-2.5 py-0.5 rounded-full uppercase">
                                Direct Line Unlocked
                              </span>
                              {activeUnlocked.mx_valid === true && (
                                <span className="text-[10px] font-bold text-blue-700 bg-blue-100 px-2.5 py-0.5 rounded-full uppercase">
                                  MX Mail Server Active
                                </span>
                              )}
                              {activeUnlocked.email_pattern && (
                                <span className="text-[10px] font-semibold text-gray-600 bg-gray-100 px-2 py-0.5 rounded-full">
                                  Pattern: {activeUnlocked.email_pattern}
                                </span>
                              )}
                            </div>
                            <h3 className="text-base font-bold text-gray-900 mt-1.5">{activeUnlocked.name}</h3>
                            <p className="text-xs text-gray-600">{activeUnlocked.title} at {companyLabel}</p>
                          </div>

                          <a
                            href={linkedInPeopleUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="px-3 py-1.5 rounded-xl bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 text-[11px] font-bold transition-colors"
                          >
                            Find Decision-Makers on LinkedIn ↗
                          </a>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div className="bg-gray-50 p-3.5 rounded-2xl border border-gray-200 space-y-1">
                            <span className="text-[10px] font-bold uppercase text-gray-400 block">LinkedIn Lookup URL</span>
                            <a href={activeUnlocked.linkedin_url} target="_blank" rel="noreferrer" className="text-blue-600 font-semibold break-all hover:underline">
                              {activeUnlocked.linkedin_url}
                            </a>
                            <button
                              onClick={() => {
                                navigator.clipboard.writeText(activeUnlocked.linkedin_url);
                                setCopiedLinkedIn(true);
                                setTimeout(() => setCopiedLinkedIn(false), 2000);
                              }}
                              className="text-[11px] text-gray-700 hover:text-gray-900 font-medium block pt-1 cursor-pointer"
                            >
                              {copiedLinkedIn ? "Copied" : "Copy Profile URL"}
                            </button>
                          </div>

                          <div className="bg-gray-50 p-3.5 rounded-2xl border border-gray-200 space-y-1">
                            <span className="text-[10px] font-bold uppercase text-gray-400 block">Target Work Email</span>
                            <a href={`mailto:${activeUnlocked.email || ''}`} className="text-purple-700 font-semibold break-all hover:underline">
                              {activeUnlocked.email || "Available via LinkedIn"}
                            </a>
                            {activeUnlocked.email && (
                              <button
                                onClick={() => {
                                  navigator.clipboard.writeText(activeUnlocked.email);
                                  setCopiedEmail(true);
                                  setTimeout(() => setCopiedEmail(false), 2000);
                                }}
                                className="text-[11px] text-gray-700 hover:text-gray-900 font-medium block pt-1 cursor-pointer"
                              >
                                {copiedEmail ? "Copied" : "Copy Email"}
                              </button>
                            )}
                          </div>
                        </div>

                        {/* Tailored 3-Sentence Message + 1-Click Open in Gmail */}
                        <div className="bg-purple-50/70 p-4 rounded-2xl border border-purple-200 space-y-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-bold text-purple-900">Humanized Direct Note (Send from Your Gmail):</span>
                            <div className="flex items-center gap-2">
                              <button
                                onClick={() => copyToClipboard(outreachText)}
                                className="px-3 py-1 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-xs font-bold shadow-2xs transition-all cursor-pointer"
                              >
                                {copied ? "Copied" : "Copy Message"}
                              </button>
                              <a
                                href={directGmailUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="px-3 py-1 bg-red-600 hover:bg-red-700 text-white rounded-lg text-xs font-bold shadow-2xs transition-all"
                              >
                                Open in Gmail ↗
                              </a>
                            </div>
                          </div>
                          <p className="text-xs text-gray-800 italic bg-white p-3 rounded-xl border border-purple-100">
                            &quot;{outreachText}&quot;
                          </p>
                        </div>

                        {/* Day-3 Follow-Up Draft */}
                        <div className="bg-gray-50 p-4 rounded-2xl border border-gray-200 space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-bold text-gray-800">Day-3 Same-Thread Follow-Up Bump:</span>
                            <a
                              href={day3GmailUrl}
                              target="_blank"
                              rel="noreferrer"
                              className="px-3 py-1 bg-white hover:bg-gray-100 border border-gray-300 text-gray-800 rounded-lg text-[11px] font-bold"
                            >
                              Open Follow-Up in Gmail ↗
                            </a>
                          </div>
                          <p className="text-xs text-gray-700 bg-white p-3 rounded-xl border border-gray-100">
                            {day3Text}
                          </p>
                        </div>

                        {/* Report an Issue Link */}
                        <div className="pt-3 border-t border-purple-100 flex items-center justify-between">
                          <span className="text-[11px] text-gray-500">Contact information inaccurate or outdated?</span>
                          <button
                            type="button"
                            onClick={() => setShowSupportModal(true)}
                            className="text-xs font-semibold text-amber-700 hover:text-amber-900 underline cursor-pointer"
                          >
                            Report an Issue / Request Refund
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                }

                // If linkedin_url is null (free preview), show the blurred placeholder and the "Unlock Details (10 AED / 1 Contact Credit)" button
                if (previewInfo) {
                  return (
                    <div className="bg-white border border-purple-100 rounded-3xl p-6 shadow-sm max-w-xl mx-auto space-y-5 animate-in fade-in duration-300">
                      <div>
                        <span className="text-[10px] font-bold text-purple-700 bg-purple-100 px-2.5 py-0.5 rounded-full uppercase">
                          Decision Maker Found
                        </span>
                        <h3 className="text-base font-bold text-gray-900 mt-1">{previewInfo.name}</h3>
                        <p className="text-xs text-gray-600">{previewInfo.title} at {selectedApp.job_posting?.company_name} {previewInfo.note}</p>
                      </div>

                      {/* Blurred Placeholders */}
                      <div className="p-4 bg-gray-50 rounded-2xl border border-dashed border-gray-200 space-y-2 filter blur-xs select-none text-xs">
                        <div>LinkedIn: linkedin.com/in/{previewInfo.name.toLowerCase().replace(/\s+/g, "-")}••••</div>
                        <div>Email: {previewInfo.name.split(" ")[0].toLowerCase()}••••@company.com</div>
                      </div>

                      <div className="text-center pt-2">
                        <button
                          onClick={() => handleUnlockManager(selectedApp.id)}
                          disabled={unlockingManager}
                          className="px-6 py-2.5 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center justify-center gap-2 mx-auto cursor-pointer"
                        >
                          {unlockingManager ? (
                            <>
                              <span className="inline-block animate-spin">⏳</span>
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
                  <div className="bg-white border border-purple-100 rounded-3xl p-8 text-center max-w-md mx-auto space-y-4">
                    <div className="w-14 h-14 bg-purple-50 text-purple-600 rounded-2xl flex items-center justify-center text-2xl mx-auto shadow-inner">
                      👔
                    </div>
                    <div>
                      <h3 className="text-base font-bold text-gray-900">Find the Hiring Manager</h3>
                      <p className="text-xs text-gray-500 mt-1">Locate the exact department decision-maker and preview name & title for free.</p>
                    </div>
                    <button
                      onClick={() => handlePreviewManager(selectedApp.id)}
                      disabled={previewingManager}
                      className="px-5 py-2.5 bg-purple-600 hover:bg-purple-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer"
                    >
                      {previewingManager ? "Searching Apollo..." : "🔍 Find Hiring Manager"}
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
                const email = activeUnlocked?.email || selectedApp.line_manager_info?.email || "";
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
                  <div className="space-y-6 max-w-3xl mx-auto animate-in fade-in duration-300">
                    {/* Header Card with 5-Day Cadence Tracker */}
                    <div className="bg-gradient-to-r from-emerald-50 via-teal-50 to-blue-50 border border-emerald-200 rounded-3xl p-5 shadow-xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="text-[10px] font-black uppercase tracking-wider bg-emerald-600 text-white px-2 py-0.5 rounded-full">
                            Bot 5 Active
                          </span>
                          <span className="text-xs font-bold text-gray-900">High-Velocity Outreach Sniper</span>
                        </div>
                        <p className="text-xs text-gray-600">
                          Direct pitches tailored for <strong>{managerName}</strong> ({managerTitle}) at <strong>{company}</strong>.
                        </p>
                        {isSent ? (
                          <div className="pt-1 flex items-center gap-2">
                            {isFollowUpDue ? (
                              <span className="text-xs font-bold text-red-700 bg-red-100 border border-red-200 px-3 py-1 rounded-full animate-pulse flex items-center gap-1">
                                ⚠️ Follow-up Needed: {diffDays} days since dispatch! Send a polite check-in.
                              </span>
                            ) : (
                              <span className="text-xs font-semibold text-emerald-800 bg-emerald-100 border border-emerald-200 px-3 py-1 rounded-full">
                                ✓ Outreach Logged {diffDays} day(s) ago • Day-3 follow-up in {Math.max(1, 3 - diffDays)} day(s)
                              </span>
                            )}
                          </div>
                        ) : (
                          <p className="text-[11px] text-gray-500 pt-0.5">
                            Send from your own Gmail, then click <strong>Mark as Sent</strong> to activate your Day-3 same-thread follow-up tracker.
                          </p>
                        )}
                      </div>

                      <button
                        type="button"
                        onClick={() => handleMarkOutreach(selectedApp.id)}
                        disabled={markingOutreach || isSent}
                        className={`px-4 py-2.5 rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-2 cursor-pointer shrink-0 ${
                          isSent
                            ? "bg-emerald-600 text-white cursor-default"
                            : "bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 text-white"
                        }`}
                      >
                        {markingOutreach ? (
                          <>
                            <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                            <span>Logging...</span>
                          </>
                        ) : isSent ? (
                          <span>✓ Outreach Marked as Sent</span>
                        ) : (
                          <span>🚀 Mark as Sent</span>
                        )}
                      </button>
                    </div>

                    {/* Three Distinct Draft Cards */}
                    <div className="grid grid-cols-1 gap-5">
                      {/* CARD 1: WhatsApp Sniper (< 50 words) */}
                      <div className="bg-white border border-emerald-200 rounded-3xl p-5 shadow-xs space-y-3 hover:border-emerald-400 transition-colors">
                        <div className="flex items-center justify-between pb-2 border-b border-gray-100">
                          <div className="flex items-center gap-2">
                            <span className="text-lg">💬</span>
                            <div>
                              <h4 className="text-xs font-bold text-gray-900">WhatsApp Direct Hook</h4>
                              <span className="text-[10px] text-emerald-700 font-semibold bg-emerald-50 px-2 py-0.5 rounded-full">
                                &lt; 50 Words • High Conversion
                              </span>
                            </div>
                          </div>
                          <span className="text-[11px] text-gray-400 font-mono">wa.me Deep Link</span>
                        </div>

                        <div className="p-3.5 bg-emerald-50/50 rounded-2xl border border-emerald-100 text-xs text-gray-800 leading-relaxed font-sans">
                          {whatsappDraft}
                        </div>

                        <div className="flex items-center justify-between pt-1">
                          <span className="text-[11px] text-gray-500">Opens personal WhatsApp chat with pre-filled message</span>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                navigator.clipboard.writeText(whatsappDraft);
                                setCopiedDraft("whatsapp");
                                setTimeout(() => setCopiedDraft(null), 2000);
                              }}
                              className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-xl text-xs font-semibold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                            >
                              {copiedDraft === "whatsapp" ? "✓ Copied" : "Copy Draft"}
                            </button>
                            {whatsappDigits ? (
                              <a
                                href={`https://wa.me/${whatsappDigits}?text=${encodeURIComponent(whatsappDraft)}`}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="px-4 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all inline-flex items-center gap-1.5 cursor-pointer"
                              >
                                <span>💬</span> Send via WhatsApp
                              </a>
                            ) : (
                              <span className="px-4 py-1.5 bg-gray-100 text-gray-400 rounded-xl text-xs font-semibold cursor-not-allowed inline-flex items-center gap-1.5">
                                <span>💬</span> No WhatsApp on record
                              </span>
                            )}
                          </div>
                        </div>
                      </div>

                      {/* CARD 2: LinkedIn DM Sniper (< 100 words) */}
                      <div className="bg-white border border-blue-200 rounded-3xl p-5 shadow-xs space-y-3 hover:border-blue-400 transition-colors">
                        <div className="flex items-center justify-between pb-2 border-b border-gray-100">
                          <div className="flex items-center gap-2">
                            <span className="text-lg">🔗</span>
                            <div>
                              <h4 className="text-xs font-bold text-gray-900">LinkedIn InMail / DM Pitch</h4>
                              <span className="text-[10px] text-blue-700 font-semibold bg-blue-50 px-2 py-0.5 rounded-full">
                                &lt; 100 Words • Professional
                              </span>
                            </div>
                          </div>
                          <span className="text-[11px] text-gray-400 font-mono">Profile Direct</span>
                        </div>

                        <pre className="p-3.5 bg-blue-50/40 rounded-2xl border border-blue-100 text-xs text-gray-800 leading-relaxed font-sans whitespace-pre-wrap">
                          {linkedinDraft}
                        </pre>

                        <div className="flex items-center justify-between pt-1">
                          <span className="text-[11px] text-gray-500">Opens manager&apos;s LinkedIn profile page</span>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                navigator.clipboard.writeText(linkedinDraft);
                                setCopiedDraft("linkedin");
                                setTimeout(() => setCopiedDraft(null), 2000);
                              }}
                              className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-xl text-xs font-semibold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                            >
                              {copiedDraft === "linkedin" ? "✓ Copied" : "Copy Draft"}
                            </button>
                            <a
                              href={linkedinUrl || `https://www.linkedin.com/search/results/all/?keywords=${encodeURIComponent(managerName)}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-4 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all inline-flex items-center gap-1.5 cursor-pointer"
                            >
                              <span>🔗</span> Send via LinkedIn
                            </a>
                          </div>
                        </div>
                      </div>

                      {/* CARD 3: Humanized Gmail Pitch + Day-3 Same-Thread Follow-Up */}
                      <div className="bg-white border border-purple-200 rounded-3xl p-5 shadow-xs space-y-3 hover:border-purple-400 transition-colors">
                        <div className="flex items-center justify-between pb-2 border-b border-gray-100">
                          <div className="flex items-center gap-2">
                            <span className="text-lg">✉️</span>
                            <div>
                              <h4 className="text-xs font-bold text-gray-900">Humanized Direct Email (Your Gmail)</h4>
                              <span className="text-[10px] text-purple-700 font-semibold bg-purple-50 px-2 py-0.5 rounded-full">
                                &lt; 75 Words • Anti-AI-Slop
                              </span>
                            </div>
                          </div>
                          <span className="text-[11px] text-gray-400 font-mono">Gmail Compose + mailto:</span>
                        </div>

                        <div className="text-[11px] font-semibold text-purple-900 bg-purple-50 px-3 py-1.5 rounded-xl border border-purple-100">
                          Subject: {emailSubject}
                        </div>

                        <pre className="p-3.5 bg-purple-50/30 rounded-2xl border border-purple-100 text-xs text-gray-800 leading-relaxed font-sans whitespace-pre-wrap">
                          {emailBody}
                        </pre>

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                          <span className="text-[11px] text-gray-500">
                            Sends from your own Gmail to {email || "decision maker"}
                          </span>
                          <div className="flex flex-wrap items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                navigator.clipboard.writeText(`Subject: ${emailSubject}\n\n${emailBody}`);
                                setCopiedDraft("email");
                                setTimeout(() => setCopiedDraft(null), 2000);
                              }}
                              className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-xl text-xs font-semibold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                            >
                              {copiedDraft === "email" ? "✓ Copied" : "Copy Draft"}
                            </button>
                            <a
                              href={gmailComposeUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-4 py-1.5 bg-gradient-to-r from-purple-600 to-blue-600 hover:from-purple-700 hover:to-blue-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all inline-flex items-center gap-1.5 cursor-pointer"
                            >
                              <span>✉️</span> Open in Gmail
                            </a>
                            <a
                              href={`mailto:${email || "hiring@company.com"}?subject=${encodeURIComponent(emailSubject)}&body=${encodeURIComponent(emailBody)}`}
                              className="px-3 py-1.5 bg-purple-50 hover:bg-purple-100 text-purple-700 border border-purple-200 rounded-xl text-xs font-bold transition-all inline-flex items-center gap-1 cursor-pointer"
                            >
                              Mail App
                            </a>
                          </div>
                        </div>

                        {/* Day-3 Same-Thread Follow-Up Bump */}
                        <div className="mt-3 pt-3 border-t border-purple-100 space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-bold text-gray-800">
                              Day-3 Same-Thread Follow-Up Draft
                            </span>
                            <span className="text-[10px] font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full">
                              Send 3 days later in same thread
                            </span>
                          </div>
                          <pre className="p-3 bg-amber-50/40 rounded-xl border border-amber-100 text-xs text-gray-700 leading-relaxed font-sans whitespace-pre-wrap">
                            {followUpBody}
                          </pre>
                          <div className="flex items-center justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                navigator.clipboard.writeText(`Subject: ${followUpSubject}\n\n${followUpBody}`);
                                setCopiedDraft("followup");
                                setTimeout(() => setCopiedDraft(null), 2000);
                              }}
                              className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-xl text-xs font-semibold cursor-pointer"
                            >
                              {copiedDraft === "followup" ? "✓ Copied Bump" : "Copy Follow-Up"}
                            </button>
                            <a
                              href={gmailFollowUpUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-3.5 py-1.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold shadow-sm inline-flex items-center gap-1.5 cursor-pointer"
                            >
                              Send Day-3 Bump in Gmail
                            </a>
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
                    <div key={currentAsset.asset_type} className="space-y-5 animate-in fade-in duration-200">
                      {/* Embed Simulation Mode inside Prep Pack */}
                      {currentAsset.asset_type === "prep_pack" && (
                        <SimulationChat
                          applicationId={selectedApp.id}
                          jobTitle={selectedApp.job_posting?.job_title}
                          companyName={selectedApp.job_posting?.company_name}
                        />
                      )}

                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <h4 className="text-xs font-bold uppercase tracking-wider text-gray-500">
                            {currentAsset.asset_type === "cv" && "ATS-Optimized CV"}
                            {currentAsset.asset_type === "cover_letter" && "STAR Tailored Cover Letter"}
                            {currentAsset.asset_type === "prep_pack" && "Written STAR Strategy & Mock Questions"}
                            {currentAsset.asset_type === "brief" && "Company Intelligence Brief"}
                          </h4>
                          {currentAsset.ats_score && (
                            <span className="text-[11px] font-bold text-emerald-800 bg-emerald-100 px-2.5 py-0.5 rounded-full">
                              ATS Score: {currentAsset.ats_score}%
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          {/* Download PDF Button */}
                          <button
                            type="button"
                            onClick={() => handleDownloadPdf(selectedApp.id, currentAsset.asset_type)}
                            disabled={Boolean(downloadingPdf) || isPreparingOrAnalyzing}
                            className="px-3 py-1.5 bg-white border border-gray-300 hover:bg-gray-50 disabled:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed text-gray-700 rounded-lg text-xs font-semibold hover:scale-105 active:scale-95 transition-all shadow-2xs flex items-center gap-1.5 cursor-pointer"
                          >
                            {downloadingPdf === currentAsset.asset_type ? (
                              <>
                                <span className="w-3 h-3 border-2 border-gray-500 border-t-transparent rounded-full animate-spin" />
                                <span>Generating...</span>
                              </>
                            ) : (
                              <>
                                <span>📄</span>
                                <span>Download PDF</span>
                              </>
                            )}
                          </button>

                          {/* Email Me Button */}
                          <button
                            onClick={() => handleEmailPackage(selectedApp.id)}
                            disabled={emailingPackage || isPreparingOrAnalyzing || !isPackageReady}
                            className="px-3 py-1.5 bg-white border border-gray-300 hover:bg-gray-50 disabled:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed text-gray-700 rounded-lg text-xs font-semibold hover:scale-105 active:scale-95 transition-all shadow-2xs"
                          >
                            {emailingPackage
                              ? "Sending..."
                              : isPreparingOrAnalyzing
                              ? "⏳ Preparing Assets..."
                              : emailedSuccess
                              ? "✓ Sent to Email"
                              : "✉️ Email Me This Package"}
                          </button>

                          {/* Copy Button */}
                          <button
                            onClick={() => copyToClipboard(content)}
                            className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all shadow-2xs"
                          >
                            {copied ? "✓ Copied!" : "Copy to Clipboard"}
                          </button>
                        </div>
                      </div>

                      <div className="bg-white border border-gray-200 rounded-2xl p-5 shadow-2xs">
                        <pre className="text-xs text-gray-800 whitespace-pre-wrap font-sans leading-relaxed">
                          {content}
                        </pre>
                      </div>
                    </div>
                  );
                })}
            </div>

            {/* Modal Bottom Action Bar */}
            <div className="px-6 py-4 bg-gray-50 border-t border-gray-200 flex flex-col sm:flex-row items-center justify-between gap-3">
              <div className="text-xs text-gray-500">
                {user?.email && (
                  <span>Package will be delivered to <strong className="text-gray-800">{user.email}</strong></span>
                )}
              </div>
              <div className="flex items-center gap-3 w-full sm:w-auto justify-end">
                <button
                  type="button"
                  onClick={() => handleDownloadPdf(selectedApp.id, activeAssetTab)}
                  disabled={Boolean(downloadingPdf) || isPreparingOrAnalyzing || activeAssetTab === "direct_contact" || activeAssetTab === "outreach"}
                  className="px-4 py-2.5 bg-white border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:bg-gray-100 disabled:text-gray-400 rounded-xl text-xs font-semibold hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
                >
                  {downloadingPdf === activeAssetTab ? (
                    <>
                      <span className="w-3.5 h-3.5 border-2 border-gray-500 border-t-transparent rounded-full animate-spin" />
                      <span>Generating PDF...</span>
                    </>
                  ) : (
                    <>
                      <span>📄</span>
                      <span>Download PDF</span>
                    </>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => handleEmailPackage(selectedApp.id)}
                  disabled={emailingPackage || isPreparingOrAnalyzing || !isPackageReady}
                  className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 disabled:text-gray-500 disabled:cursor-not-allowed text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-2 cursor-pointer"
                >
                  {emailingPackage ? (
                    <>
                      <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      <span>Queueing Delivery...</span>
                    </>
                  ) : isPreparingOrAnalyzing ? (
                    <>
                      <span className="w-3.5 h-3.5 border-2 border-gray-500 border-t-transparent rounded-full animate-spin" />
                      <span>Assets Synthesizing (Auto-polling)...</span>
                    </>
                  ) : emailedSuccess ? (
                    <span>✓ Package Emailed!</span>
                  ) : (
                    <span>✉️ Email me this package</span>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedApp(null)}
                  className="px-4 py-2.5 bg-white border border-gray-300 text-gray-700 hover:bg-gray-50 rounded-xl text-xs font-semibold hover:scale-105 active:scale-95 transition-all cursor-pointer"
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
        <div className="fixed bottom-6 right-6 z-50 bg-emerald-600 text-white px-5 py-3 rounded-2xl shadow-xl text-xs font-bold flex items-center gap-2.5 animate-in slide-in-from-bottom-5 duration-300">
          <span className="text-sm">✉️</span>
          <span>{emailToast}</span>
          <button
            onClick={() => setEmailToast(null)}
            className="ml-2 font-black text-emerald-200 hover:text-white cursor-pointer"
          >
            ✕
          </button>
        </div>
      )}

      {/* Outreach Logged Toast Notification */}
      {outreachToast && (
        <div className="fixed bottom-6 right-6 z-50 bg-gradient-to-r from-emerald-600 to-teal-700 text-white px-5 py-3 rounded-2xl shadow-xl text-xs font-bold flex items-center gap-2.5 animate-in slide-in-from-bottom-5 duration-300">
          <span className="text-sm">🚀</span>
          <span>{outreachToast}</span>
          <button
            onClick={() => setOutreachToast(null)}
            className="ml-2 font-black text-emerald-200 hover:text-white cursor-pointer"
          >
            ✕
          </button>
        </div>
      )}

      {/* Pre-Generation "What Your Pack Includes" Transparency Modal */}
      {packPreviewTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl border border-gray-200 shadow-2xl max-w-lg w-full p-6 space-y-4 animate-in zoom-in-95 duration-200">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="text-[10px] font-black uppercase tracking-wider text-blue-700 bg-blue-50 border border-blue-200 px-2.5 py-0.5 rounded-full">
                  Pack Preview
                </span>
                <h3 className="text-base font-extrabold text-gray-900 mt-2">
                  What Your Pack Includes
                </h3>
                <p className="text-xs text-gray-600">
                  {packPreviewTarget.job.job_title} at <span className="font-bold">{packPreviewTarget.job.company_name}</span>
                  {packPreviewTarget.job.location ? ` (${packPreviewTarget.job.location})` : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPackPreviewTarget(null)}
                className="text-gray-400 hover:text-gray-700 text-sm font-bold cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="bg-gray-50 rounded-2xl border border-gray-200 p-4 space-y-2 text-xs text-gray-700">
              <div className="font-bold text-gray-900">100% White-Labeled 5-File Bundle ({docLanguage.toUpperCase()}):</div>
              <ul className="space-y-1.5 list-disc pl-4">
                <li><strong>Fact-Locked Tailored ATS CV</strong> (PDF + editable DOCX, strictly verified against your profile).</li>
                <li><strong>STAR Cover Letter</strong> (PDF + editable DOCX tailored to {packPreviewTarget.job.company_name}).</li>
                <li><strong>Employer Intelligence Brief</strong> (GCC hiring &amp; market brief with 14-day freshness cache).</li>
                <li><strong>Assessment &amp; Visa Prep Pack</strong> (Role questions + GCC visa &amp; notice-period interview answers).</li>
                <li><strong>Direct Portal Apply Link + 1 Free Revision</strong> within 30 days of unlock.</li>
              </ul>
            </div>

            {packPreviewTarget.job.visa_feasibility_note && (
              <div className="bg-blue-50 border border-blue-200 rounded-2xl p-3 text-xs text-blue-900">
                <strong>Visa Feasibility ({profileSummary?.target_country || targetCountry.toUpperCase()}): </strong>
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
                <div className="bg-emerald-50/70 border border-emerald-200 rounded-2xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-emerald-950">
                      1-Click Skill Gap Bridge (Truth-Locked)
                    </span>
                    <span className="text-[11px] font-extrabold text-emerald-800 bg-white px-2 py-0.5 rounded-full border border-emerald-200">
                      Projected Match: {projectedFit}%
                    </span>
                  </div>
                  <p className="text-[11px] text-emerald-900/80">
                    Top keywords requested in this JD. Tap only skills you genuinely possess to Confirm &amp; Include Truthfully:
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
                          className={`px-2.5 py-1 rounded-full text-[11px] font-bold border transition-all cursor-pointer ${
                            selected
                              ? "bg-emerald-600 text-white border-emerald-600"
                              : "bg-white text-emerald-900 border-emerald-300 hover:border-emerald-500"
                          }`}
                        >
                          {selected ? `Included: ${skill}` : `+ Confirm & Include Truthfully: ${skill}`}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })()}

            {/* Optional Text-Only UAE CV Header Metadata Toggles */}
            <div className="bg-slate-50 border border-slate-200 rounded-2xl p-3.5 space-y-2">
              <div className="text-xs font-bold text-slate-900">
                UAE CV Header Metadata (Optional, Text-Only ATS Header)
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <div>
                  <label className="block text-[10px] font-bold text-slate-600 mb-1">Visa Status</label>
                  <select
                    value={cvVisaLabel}
                    onChange={(e) => setCvVisaLabel(e.target.value)}
                    className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-xl text-gray-900"
                  >
                    <option value="">Omit</option>
                    <option value="UAE Residence Visa">UAE Residence Visa</option>
                    <option value="UAE Visit Visa">UAE Visit Visa</option>
                    <option value="Golden Visa Holder">Golden Visa Holder</option>
                    <option value="GCC Transferable Visa">GCC Transferable Visa</option>
                    <option value="Requires Employment Visa">Requires Employment Visa</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-bold text-slate-600 mb-1">Availability</label>
                  <select
                    value={cvAvailability}
                    onChange={(e) => setCvAvailability(e.target.value)}
                    className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-xl text-gray-900"
                  >
                    <option value="">Omit</option>
                    <option value="Immediate Joiner">Immediate Joiner</option>
                    <option value="1 Month Notice">1 Month Notice</option>
                    <option value="2 Months Notice">2 Months Notice</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-bold text-slate-600 mb-1">Languages Spoken</label>
                  <input
                    type="text"
                    value={cvLanguages}
                    onChange={(e) => setCvLanguages(e.target.value)}
                    placeholder="e.g. English, Arabic"
                    className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-xl text-gray-900"
                  />
                </div>
              </div>
            </div>

            <div className="flex items-center justify-between gap-3 pt-2 border-t border-gray-100">
              <div className="text-xs text-gray-600">
                {isAdmin ? (
                  <span className="font-bold text-emerald-700">Cost: 0 AED (Admin Mode)</span>
                ) : (user?.free_unlocks_used ?? 0) === 0 ? (
                  <span className="font-bold text-emerald-700">Cost: 0 AED (Your 1st Pack is Free)</span>
                ) : hasSub ? (
                  <span className="font-bold text-emerald-700">Cost: Included in Active Plan</span>
                ) : vacancyCreditsLeft >= 10 ? (
                  <span className="font-bold text-blue-700">Cost: 10 Wallet Credits (Balance: {vacancyCreditsLeft})</span>
                ) : (
                  <span className="font-bold text-amber-700">Cost: 10 AED (+ 1.50 AED gateway fee)</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setPackPreviewTarget(null)}
                  className="px-4 py-2 border border-gray-300 text-gray-700 hover:bg-gray-50 rounded-xl text-xs font-semibold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const target = packPreviewTarget;
                    setPackPreviewTarget(null);
                    if (target) handleGenerateApplication(target.job, target.cardIndex);
                  }}
                  className="px-5 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-xs cursor-pointer"
                >
                  Confirm &amp; Generate Pack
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
              /* Non-fatal: wallet state refreshes on next mount */
            });
        }}
      />

      {/* Reusable Support / Dispute Modal */}
      <SupportModal
        isOpen={showSupportModal}
        onClose={() => setShowSupportModal(false)}
        applicationId={selectedApp?.id}
        defaultSubject={`Dispute Line Manager for ${selectedApp?.job_posting?.job_title} at ${selectedApp?.job_posting?.company_name}`}
      />
    </div>
  );
}
