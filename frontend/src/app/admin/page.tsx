// frontend/src/app/admin/page.tsx
"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import VerifyExtractedDetailsPanel from "@/components/VerifyExtractedDetailsPanel";
import {
  api,
  AdminActivityEvent,
  AdminCandidateProfile,
  AdminFunnelSummary,
  AdminUserItem,
  CandidateOverridePayload,
  CandidateProfile,
  DiscoveryGenerateResponse,
  HunterJob,
  PhotoMode,
  SupportTicket,
  UserResponse,
  UserReviewItem,
} from "@/lib/api";

interface AdminUserRow extends AdminUserItem {
  flashedGreen?: boolean;
}

export default function AdminDashboardPage() {
  const router = useRouter();
  const [currentUser, setCurrentUser] = useState<UserResponse | null>(null);
  const [godModeEnabled, setGodModeEnabled] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [loadingTickets, setLoadingTickets] = useState(false);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [resolvedTickets, setResolvedTickets] = useState<Record<string, boolean>>({});
  const [adminTab, setAdminTab] = useState<"proxy" | "system" | "reviews" | "activity">("proxy");
  const [adminReviews, setAdminReviews] = useState<UserReviewItem[]>([]);
  const [moderatingReviewId, setModeratingReviewId] = useState<string | null>(null);
  const [activityEvents, setActivityEvents] = useState<AdminActivityEvent[]>([]);
  const [funnelSummary, setFunnelSummary] = useState<AdminFunnelSummary | null>(null);
  const [loadingActivity, setLoadingActivity] = useState(false);
  const [selectedCandidateProfile, setSelectedCandidateProfile] = useState<AdminCandidateProfile | null>(null);
  const [loadingCandidateId, setLoadingCandidateId] = useState<string | null>(null);
  const [resolvingTicketId, setResolvingTicketId] = useState<string | null>(null);
  const [addingCreditsUserId, setAddingCreditsUserId] = useState<string | null>(null);
  const [downloadingProxyAsset, setDownloadingProxyAsset] = useState<string | null>(null);

  // Candidate Proxy Mode state
  const cvFileInputRef = useRef<HTMLInputElement>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  const [proxyForm, setProxyForm] = useState<CandidateOverridePayload>({
    full_name: "",
    email: "",
    phone: "",
    location: "Dubai, UAE",
    linkedin_url: "",
    target_job_title: "",
    raw_cv_text: "",
    skills: [],
    experience_summary: "",
    photo_mode: "none",
    photo_data: null,
    verified_profile: null,
  });
  const [proxyVerifiedProfile, setProxyVerifiedProfile] = useState<CandidateProfile | null>(null);
  const [proxyVerifyWarnings, setProxyVerifyWarnings] = useState<string[]>([]);
  const [proxySkillsText, setProxySkillsText] = useState("");
  const [proxyWorldwide, setProxyWorldwide] = useState(false);
  const [proxyRegionLabel, setProxyRegionLabel] = useState("United Arab Emirates");
  const [deliveryMode, setDeliveryMode] = useState<"candidate" | "admin" | "custom">("candidate");
  const [customDeliveryEmail, setCustomDeliveryEmail] = useState("");
  const [includeManagerAddon, setIncludeManagerAddon] = useState(true);
  const [proxyLanguage, setProxyLanguage] = useState<"en" | "ar" | "bilingual">("en");
  const [parsingProxyCv, setParsingProxyCv] = useState(false);
  const [searchingProxyJobs, setSearchingProxyJobs] = useState(false);
  const [proxyJobs, setProxyJobs] = useState<HunterJob[]>([]);
  const [generatingProxyKey, setGeneratingProxyKey] = useState<string | null>(null);
  const [generatedBundles, setGeneratedBundles] = useState<Record<string, DiscoveryGenerateResponse>>({});
  const [proxyStatusMsg, setProxyStatusMsg] = useState<string | null>(null);
  const [proxyErrorMsg, setProxyErrorMsg] = useState<string | null>(null);

  // Live user list fetched from backend
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [newAdminEmail, setNewAdminEmail] = useState("");
  const [managingAdmin, setManagingAdmin] = useState(false);
  const [adminToast, setAdminToast] = useState<string | null>(null);
  const [adminError, setAdminError] = useState<string | null>(null);

  const handleToggleFeatureReview = async (reviewId: string, currentFeatured: boolean) => {
    setModeratingReviewId(reviewId);
    setAdminError(null);
    try {
      const updated = await api.adminFeatureReview(reviewId, !currentFeatured);
      setAdminReviews((prev) => prev.map((r) => (r.id === reviewId ? updated : r)));
      setAdminToast(
        updated.is_featured
          ? `Featured review by ${updated.display_name} on public /match showcase.`
          : `Unfeatured review by ${updated.display_name}.`
      );
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Could not update featured status.");
    } finally {
      setModeratingReviewId(null);
    }
  };

  const handleDeleteAdminReview = async (reviewId: string, authorName: string) => {
    setModeratingReviewId(reviewId);
    setAdminError(null);
    try {
      await api.adminDeleteReview(reviewId);
      setAdminReviews((prev) => prev.filter((r) => r.id !== reviewId));
      setAdminToast(`Deleted review by ${authorName}.`);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Could not delete review.");
    } finally {
      setModeratingReviewId(null);
    }
  };

  const loadActivity = async () => {
    setLoadingActivity(true);
    setAdminError(null);
    try {
      const [events, funnel] = await Promise.all([
        api.adminGetActivity(),
        api.adminGetFunnelSummary(30).catch(() => null),
      ]);
      setActivityEvents(events);
      if (funnel) setFunnelSummary(funnel);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Could not load activity history.");
    } finally {
      setLoadingActivity(false);
    }
  };

  const handleOpenCandidateProfile = async (userId: string) => {
    setLoadingCandidateId(userId);
    setAdminError(null);
    try {
      setSelectedCandidateProfile(await api.adminGetCandidateProfile(userId));
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Could not load candidate profile.");
    } finally {
      setLoadingCandidateId(null);
    }
  };

  const isSuperAdmin = Boolean(
    currentUser?.is_super_admin || currentUser?.email?.toLowerCase() === "chefanshid@gmail.com"
  );

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        const me = await api.getMe();
        if (!me.is_admin && !me.is_super_admin && me.role !== "admin") {
          router.replace("/dashboard");
          return;
        }
        setCurrentUser(me);

        // Fetch live users and support tickets concurrently
        setLoadingUsers(true);
        setLoadingTickets(true);
        setAdminError(null);

        const loadFailures: string[] = [];
        const [userList, ticketList, reviewList, funnelData] = await Promise.all([
          api.adminGetUsers().catch((e) => {
            console.error("Failed to load admin users:", e);
            loadFailures.push("users");
            return [] as AdminUserItem[];
          }),
          api.adminGetTickets().catch((e) => {
            console.error("Failed to load admin tickets:", e);
            loadFailures.push("tickets");
            return [] as SupportTicket[];
          }),
          api.adminListReviews().catch((e) => {
            console.error("Failed to load admin reviews:", e);
            loadFailures.push("reviews");
            return [] as UserReviewItem[];
          }),
          api.adminGetFunnelSummary(30).catch((e) => {
            console.error("Failed to load admin funnel summary:", e);
            loadFailures.push("funnel");
            return null;
          }),
        ]);

        setUsers(userList);
        setTickets(ticketList);
        setAdminReviews(reviewList);
        if (funnelData) setFunnelSummary(funnelData);
        if (loadFailures.length > 0) {
          setAdminError(`Some admin data failed to load (${loadFailures.join(", ")}). Try refreshing.`);
        }
      } catch (err) {
        console.warn("Could not load admin data:", err);
        setAdminError(err instanceof Error ? err.message : "Could not load admin dashboard.");
      } finally {
        setLoadingUsers(false);
        setLoadingTickets(false);
      }
    }

    loadData();
  }, [router]);

  const handleAddCredits = async (userId: string) => {
    setAddingCreditsUserId(userId);
    setAdminError(null);
    try {
      const updated = await api.adminUpdateUser(userId, { credits_to_add: 100 });
      setUsers((prev) =>
        prev.map((u) => {
          if (u.id === userId) {
            return {
              ...u,
              credits: updated.credits,
              flashedGreen: true,
            };
          }
          return u;
        })
      );
      setAdminToast(`Added 100 credits to ${updated.email}.`);

      // Remove green flash after 1.5s
      setTimeout(() => {
        setUsers((prev) =>
          prev.map((u) => (u.id === userId ? { ...u, flashedGreen: false } : u))
        );
      }, 1500);
    } catch (err) {
      console.error("Failed to add credits via admin API:", err);
      setAdminError(err instanceof Error ? err.message : "Failed to add credits to user.");
    } finally {
      setAddingCreditsUserId(null);
    }
  };

  const handlePromoteAdmin = async (userId: string) => {
    setAdminError(null);
    try {
      const updated = await api.adminUpdateUser(userId, { is_admin: true });
      setUsers((prev) =>
        prev.map((u) => (u.id === userId ? { ...u, is_admin: updated.is_admin, role: updated.role } : u))
      );
      setAdminToast(`Granted admin access to ${updated.email}.`);
      setTimeout(() => setAdminToast(null), 5000);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Failed to promote user to admin.");
    }
  };

  const handleGrantAdminByEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetEmail = newAdminEmail.trim().toLowerCase();
    if (!targetEmail) return;
    setAdminError(null);
    setManagingAdmin(true);
    try {
      const updated = await api.adminPromoteByEmail(targetEmail);
      setUsers((prev) => {
        const exists = prev.some((u) => u.id === updated.id);
        return exists
          ? prev.map((u) => (u.id === updated.id ? { ...u, ...updated } : u))
          : [updated, ...prev];
      });
      setNewAdminEmail("");
      setAdminToast(`Granted Admin privileges to ${updated.email}.`);
      setTimeout(() => setAdminToast(null), 5000);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Failed to grant admin role.");
    } finally {
      setManagingAdmin(false);
    }
  };

  const handleRemoveAdmin = async (userId: string, email: string) => {
    setAdminError(null);
    setManagingAdmin(true);
    try {
      const updated = await api.adminRemoveAdmin(userId);
      setUsers((prev) =>
        prev.map((u) => (u.id === userId ? { ...u, ...updated, is_admin: false, role: "user" } : u))
      );
      setAdminToast(`Removed Admin privileges from ${email}.`);
      setTimeout(() => setAdminToast(null), 5000);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Failed to remove admin.");
    } finally {
      setManagingAdmin(false);
    }
  };

  const handleRefundAndResolve = async (ticketId: string) => {
    setResolvingTicketId(ticketId);
    setAdminError(null);
    try {
      await api.resolveSupportTicket(ticketId, {
        refund: true,
        admin_notes: "Admin God Mode instant refund & resolved.",
      });
      setResolvedTickets((prev) => ({ ...prev, [ticketId]: true }));
      setTickets((prev) =>
        prev.map((t) => (t.id === ticketId ? { ...t, status: "resolved" } : t))
      );
      setAdminToast("Support ticket resolved and 1 credit refunded.");
    } catch (err) {
      setAdminError(
        err instanceof Error ? err.message : "Failed to refund and resolve support ticket."
      );
    } finally {
      setResolvingTicketId(null);
    }
  };

  const handleProxyDownload = async (
    applicationId: string,
    assetType: "cv" | "cover_letter" | "prep_pack",
    format: "pdf" | "docx",
    filename: string
  ) => {
    const key = `${applicationId}-${assetType}-${format}`;
    setDownloadingProxyAsset(key);
    setProxyErrorMsg(null);
    try {
      if (format === "docx" && (assetType === "cv" || assetType === "cover_letter")) {
        await api.downloadAssetDocx(applicationId, assetType, filename);
      } else {
        await api.downloadAssetPdf(applicationId, assetType, filename);
      }
    } catch (err) {
      setProxyErrorMsg(err instanceof Error ? err.message : "Failed to download bundle file.");
    } finally {
      setDownloadingProxyAsset(null);
    }
  };

  const filteredUsers = users.filter((u) =>
    u.email.toLowerCase().includes(searchQuery.toLowerCase().trim())
  );

  const handleProxyCvUpload = async (file?: File) => {
    if (!file) return;
    setProxyErrorMsg(null);
    setProxyStatusMsg(null);
    setParsingProxyCv(true);
    try {
      const parsed = await api.adminProxyParseCv(file);
      const vp = parsed.verified_profile
        ? {
            ...parsed.verified_profile,
            photo_mode: (proxyForm.photo_data ? "uploaded" : "none") as PhotoMode,
            photo_url: proxyForm.photo_data || null,
          }
        : null;
      setProxyVerifiedProfile(vp);
      setProxyVerifyWarnings(parsed.warnings || []);
      setProxyForm((prev) => ({
        ...prev,
        full_name: parsed.full_name || prev.full_name,
        email: parsed.email || prev.email || "",
        phone: parsed.phone || prev.phone || "",
        location: parsed.location || prev.location || "Dubai, UAE",
        linkedin_url: parsed.linkedin_url || prev.linkedin_url || "",
        target_job_title: parsed.target_job_title || prev.target_job_title,
        raw_cv_text: parsed.raw_cv_text || "",
        skills: parsed.skills || [],
        experience_summary: parsed.experience_summary || "",
        photo_mode: prev.photo_data ? "uploaded" : "none",
        verified_profile: vp,
      }));
      setProxySkillsText((parsed.skills || []).join(", "));
      setProxyStatusMsg(`Extracted CV details for ${parsed.full_name}. Verify roles, dates, and photo below before searching jobs.`);
    } catch (err) {
      setProxyErrorMsg(err instanceof Error ? err.message : "Failed to parse candidate CV.");
    } finally {
      setParsingProxyCv(false);
    }
  };

  const handleProxyPhotoUpload = (file?: File) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : null;
      const mode: PhotoMode = result ? "uploaded" : "none";
      setProxyForm((prev) => ({
        ...prev,
        photo_mode: mode,
        photo_data: result,
        verified_profile: prev.verified_profile
          ? { ...prev.verified_profile, photo_mode: mode, photo_url: result }
          : null,
      }));
      setProxyVerifiedProfile((prev) =>
        prev ? { ...prev, photo_mode: mode, photo_url: result } : prev
      );
    };
    reader.readAsDataURL(file);
  };

  const handleProxyVerifiedChange = (nextVp: CandidateProfile) => {
    setProxyVerifiedProfile(nextVp);
    const nextPhoto = nextVp.photo_mode === "none" ? null : nextVp.photo_url || null;
    const formattedSummary = nextVp.experience
      .map((item) => {
        const range = [item.start_date, item.end_date].filter(Boolean).join(" – ");
        const extra = item.additional_date_ranges?.length
          ? ` (${[range, ...item.additional_date_ranges].filter(Boolean).join("; ")})`
          : range
            ? ` (${range})`
            : "";
        return `${item.job_title} at ${item.employer}${extra}`;
      })
      .join("; ");
    setProxyForm((prev) => ({
      ...prev,
      photo_mode: nextVp.photo_mode,
      photo_data: nextPhoto,
      experience_summary: formattedSummary || prev.experience_summary,
      verified_profile: nextVp,
    }));
  };

  const handleProxySearchJobs = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!proxyForm.target_job_title.trim()) {
      setProxyErrorMsg("Please enter a Target Job Title before searching jobs.");
      return;
    }
    setProxyErrorMsg(null);
    setSearchingProxyJobs(true);
    try {
      const jobs = await api.adminProxySearchJobs({
        target_job_title: proxyForm.target_job_title.trim(),
        location: proxyWorldwide ? "Worldwide" : proxyRegionLabel,
        worldwide: proxyWorldwide,
        limit: 15,
      });
      setProxyJobs(jobs);
      setProxyStatusMsg(`Found ${jobs.length} matching jobs for ${proxyForm.target_job_title.trim()}.`);
    } catch (err) {
      setProxyErrorMsg(err instanceof Error ? err.message : "Failed to search jobs for candidate.");
    } finally {
      setSearchingProxyJobs(false);
    }
  };

  const resolveProxyDeliveryEmail = (): string => {
    if (deliveryMode === "admin") return currentUser?.email || "";
    if (deliveryMode === "custom" && customDeliveryEmail.trim()) return customDeliveryEmail.trim();
    return (proxyForm.email || "").trim() || (currentUser?.email || "");
  };

  const handleProxyGenerateBundle = async (job: HunterJob, idx: number) => {
    if (!proxyForm.full_name.trim() || !proxyForm.target_job_title.trim()) {
      setProxyErrorMsg("Candidate Full Name and Target Job Title are required.");
      return;
    }
    const key = `${job.company_name}-${job.job_title}-${idx}`;
    setGeneratingProxyKey(key);
    setProxyErrorMsg(null);
    try {
      const parsedSkills = proxySkillsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const effectivePhotoMode: PhotoMode =
        proxyVerifiedProfile?.photo_mode || proxyForm.photo_mode || (proxyForm.photo_data ? "uploaded" : "none");
      const effectivePhotoData =
        effectivePhotoMode === "none" ? null : proxyVerifiedProfile?.photo_url || proxyForm.photo_data || null;
      const syncedVerifiedProfile: CandidateProfile | null = proxyVerifiedProfile
        ? {
            ...proxyVerifiedProfile,
            full_name: proxyForm.full_name.trim() || proxyVerifiedProfile.full_name,
            headline_role: proxyForm.target_job_title.trim() || proxyVerifiedProfile.headline_role,
            email: proxyForm.email || proxyVerifiedProfile.email,
            phone: proxyForm.phone || proxyVerifiedProfile.phone,
            location: proxyForm.location || proxyVerifiedProfile.location,
            skills: parsedSkills.length ? parsedSkills : proxyVerifiedProfile.skills,
            photo_mode: effectivePhotoMode,
            photo_url: effectivePhotoData,
          }
        : null;
      const overridePayload: CandidateOverridePayload = {
        ...proxyForm,
        skills: parsedSkills.length ? parsedSkills : proxyForm.skills,
        photo_mode: effectivePhotoMode,
        photo_data: effectivePhotoData,
        verified_profile: syncedVerifiedProfile,
      };
      const deliveryEmail = resolveProxyDeliveryEmail();
      const res = await api.adminProxyGenerateBundle({
        job_title: job.job_title,
        company_name: job.company_name,
        location: job.location || proxyForm.location || "Dubai, UAE",
        job_description: job.job_description || "",
        apply_url: job.apply_url || job.job_url || "",
        source: job.publisher || "Direct",
        include_manager_addon: includeManagerAddon,
        language: proxyLanguage,
        delivery_email: deliveryEmail,
        candidate_override: overridePayload,
      });
      setGeneratedBundles((prev) => ({ ...prev, [key]: res }));
      setProxyStatusMsg(
        `Generated 100% white-label bundle for ${proxyForm.full_name} at 0 AED and prepared dispatch to ${res.delivery_email || deliveryEmail}.`
      );
    } catch (err) {
      setProxyErrorMsg(err instanceof Error ? err.message : "Failed to generate candidate bundle.");
    } finally {
      setGeneratingProxyKey(null);
    }
  };

  const handleOpenInDashboardProxy = () => {
    const parsedSkills = proxySkillsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const effectivePhotoMode: PhotoMode =
      proxyVerifiedProfile?.photo_mode || proxyForm.photo_mode || (proxyForm.photo_data ? "uploaded" : "none");
    const effectivePhotoData =
      effectivePhotoMode === "none" ? null : proxyVerifiedProfile?.photo_url || proxyForm.photo_data || null;
    const payload = {
      candidate_override: {
        ...proxyForm,
        skills: parsedSkills.length ? parsedSkills : proxyForm.skills,
        photo_mode: effectivePhotoMode,
        photo_data: effectivePhotoData,
        verified_profile: proxyVerifiedProfile
          ? {
              ...proxyVerifiedProfile,
              full_name: proxyForm.full_name.trim() || proxyVerifiedProfile.full_name,
              headline_role: proxyForm.target_job_title.trim() || proxyVerifiedProfile.headline_role,
              location: proxyForm.location || proxyVerifiedProfile.location,
              skills: parsedSkills.length ? parsedSkills : proxyVerifiedProfile.skills,
              photo_mode: effectivePhotoMode,
              photo_url: effectivePhotoData,
            }
          : null,
      },
      delivery_email: resolveProxyDeliveryEmail(),
    };
    if (typeof window !== "undefined") {
      sessionStorage.setItem("flexir_proxy_candidate", JSON.stringify(payload));
    }
    router.push("/dashboard");
  };

  const handleExitProxyMode = () => {
    if (typeof window !== "undefined") {
      sessionStorage.removeItem("flexir_proxy_candidate");
    }
    setProxyForm({
      full_name: "",
      email: "",
      phone: "",
      location: "Dubai, UAE",
      linkedin_url: "",
      target_job_title: "",
      raw_cv_text: "",
      skills: [],
      experience_summary: "",
      photo_mode: "none",
      photo_data: null,
      verified_profile: null,
    });
    setProxyVerifiedProfile(null);
    setProxyVerifyWarnings([]);
    setProxySkillsText("");
    setProxyJobs([]);
    setGeneratedBundles({});
    setProxyStatusMsg(null);
    setProxyErrorMsg(null);
  };

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-24 sm:pb-16 overflow-x-hidden max-w-full">
      {/* Header */}
      <header className="bg-gray-900 text-white border-b border-gray-800 sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-3 sm:px-4 py-3 flex flex-wrap items-center justify-between gap-2.5 min-w-0">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <Logo size="md" variant="light" />
            <span className="text-[10px] sm:text-xs bg-red-500/20 text-red-400 border border-red-500/30 px-2.5 py-0.5 rounded-full font-bold uppercase tracking-wider flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
              Shadow Admin Panel
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 sm:gap-4">
            {/* God Mode Toggle Switch */}
            <div className="flex items-center gap-2 bg-gray-800 px-2.5 sm:px-3 py-1.5 rounded-xl border border-gray-700">
              <span className="text-[11px] sm:text-xs font-bold text-gray-300">God Mode:</span>
              <button
                type="button"
                onClick={() => setGodModeEnabled(!godModeEnabled)}
                className={`w-10 h-5 flex items-center rounded-full p-0.5 cursor-pointer transition-colors ${
                  godModeEnabled ? "bg-red-600 justify-end" : "bg-gray-600 justify-start"
                }`}
              >
                <div className="bg-white w-4 h-4 rounded-full shadow-sm" />
              </button>
            </div>

            <button
              type="button"
              onClick={() => window.open("/admin/monitor", "_blank", "noopener,noreferrer")}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-red-600 hover:bg-red-500 text-white text-[11px] sm:text-xs font-bold transition-colors shadow-sm cursor-pointer whitespace-nowrap"
              title="Open System Health & Bug Monitor in a new window"
            >
              System Health &amp; Bug Monitor
              <span aria-hidden="true">↗</span>
            </button>

            <Link
              href="/dashboard"
              className="text-xs font-semibold text-gray-300 hover:text-white transition-colors whitespace-nowrap"
            >
              Exit to Dashboard &rarr;
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-3 sm:px-4 py-6 sm:py-8 space-y-6 sm:space-y-8 min-w-0 animate-in fade-in duration-300">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black text-gray-900 tracking-tight">System & Account Control</h1>
            <p className="text-xs text-gray-500">Upload &amp; apply on behalf of third-party candidates (0 AED) or manage accounts.</p>
          </div>

          <div className="flex flex-wrap items-center gap-2 bg-white border border-gray-200 p-1 rounded-2xl shadow-2xs max-w-full">
            <button
              type="button"
              onClick={() => setAdminTab("proxy")}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                adminTab === "proxy" ? "bg-blue-600 text-white shadow-sm" : "text-gray-600 hover:text-gray-900"
              }`}
            >
              Search &amp; Apply Behalf of Candidate
            </button>
            <button
              type="button"
              onClick={() => setAdminTab("system")}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                adminTab === "system" ? "bg-gray-900 text-white shadow-sm" : "text-gray-600 hover:text-gray-900"
              }`}
            >
              Users, God Mode &amp; Support
            </button>
            <button
              type="button"
              onClick={() => setAdminTab("reviews")}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                adminTab === "reviews" ? "bg-amber-600 text-white shadow-sm" : "text-gray-600 hover:text-gray-900"
              }`}
            >
              Reviews Moderation ({adminReviews.length})
            </button>
            <button
              type="button"
              onClick={() => {
                setAdminTab("activity");
                void loadActivity();
              }}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                adminTab === "activity" ? "bg-indigo-700 text-white shadow-sm" : "text-gray-600 hover:text-gray-900"
              }`}
            >
              Activity &amp; Profiles
            </button>
          </div>
        </div>

        {adminError && adminTab !== "activity" && (
          <div role="alert" className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
            <span>{adminError}</span>
            <button type="button" onClick={() => setAdminError(null)} className="font-bold">Dismiss</button>
          </div>
        )}

        {adminTab === "activity" && (
          <section className="space-y-5">
            {adminError && (
              <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
                {adminError}
              </div>
            )}
            {funnelSummary && (
              <div className="rounded-3xl border border-gray-200 bg-white p-5 shadow-sm space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-bold text-gray-900">
                      Conversion Funnel ({funnelSummary.window_days}d · Zero PII)
                    </h2>
                    <p className="text-xs text-gray-500">
                      Match → Signup → First Pack → Checkout → Paid → Download
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2 text-[11px] font-semibold">
                    <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-emerald-700">
                      Match→Signup: {funnelSummary.match_to_signup_pct}%
                    </span>
                    <span className="rounded-full bg-blue-50 border border-blue-200 px-2.5 py-0.5 text-blue-700">
                      Signup→1st Pack: {funnelSummary.signup_to_first_pack_pct}%
                    </span>
                    <span className="rounded-full bg-amber-50 border border-amber-200 px-2.5 py-0.5 text-amber-800">
                      Checkout→Paid: {funnelSummary.checkout_to_payment_pct}%
                    </span>
                  </div>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
                  {[
                    { label: "Matches", val: funnelSummary.match_completed },
                    { label: "Signups", val: funnelSummary.signup_completed },
                    { label: "First Packs", val: funnelSummary.first_pack_generated },
                    { label: "Checkouts", val: funnelSummary.checkout_started },
                    { label: "Paid", val: funnelSummary.payment_succeeded },
                    { label: "Downloads", val: funnelSummary.pack_downloaded },
                  ].map((metric) => (
                    <div key={metric.label} className="rounded-2xl border border-gray-100 bg-gray-50 p-3">
                      <div className="text-[11px] text-gray-500 font-medium">{metric.label}</div>
                      <div className="text-lg font-black text-gray-900 tabular-nums mt-0.5">{metric.val}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
            <div className="overflow-hidden rounded-3xl border border-gray-200 bg-white shadow-sm">
              <div className="flex items-center justify-between border-b border-gray-100 p-5">
                <div>
                  <h2 className="text-sm font-bold text-gray-900">Recent platform activity</h2>
                  <p className="mt-1 text-xs text-gray-500">Signup, sign-in, and page visits. Raw IP addresses are not collected.</p>
                </div>
                <button type="button" onClick={() => void loadActivity()} className="rounded-xl border border-gray-200 px-3 py-2 text-xs font-semibold hover:bg-gray-50">
                  Refresh
                </button>
              </div>
              {loadingActivity ? (
                <p className="p-6 text-sm text-gray-500">Loading activity…</p>
              ) : activityEvents.length === 0 ? (
                <p className="p-6 text-sm text-gray-500">No recent events found.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs text-gray-700">
                    <thead className="bg-gray-50 text-[10px] uppercase tracking-wider text-gray-500">
                      <tr>
                        <th className="px-5 py-3">Event</th>
                        <th className="px-4 py-3">Account / actor</th>
                        <th className="px-4 py-3">Page</th>
                        <th className="px-4 py-3">Coarse location</th>
                        <th className="px-5 py-3">Date &amp; time</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {activityEvents.map((event) => (
                        <tr key={event.id}>
                          <td className="px-5 py-3 font-semibold capitalize">{event.event_type.replace(/_/g, " ")}</td>
                          <td className="px-4 py-3">
                            <div>{event.user_email || "Anonymous visitor"}</div>
                            {event.actor_email && <div className="mt-1 text-[10px] text-gray-500">Viewed by {event.actor_email}</div>}
                            {event.user_id && (
                              <button
                                type="button"
                                disabled={Boolean(loadingCandidateId)}
                                onClick={() => void handleOpenCandidateProfile(event.user_id!)}
                                className="mt-1 text-[10px] font-semibold text-indigo-700 hover:underline disabled:opacity-50 disabled:cursor-not-allowed"
                              >
                                {loadingCandidateId === event.user_id
                                  ? "Loading profile..."
                                  : "View read-only profile"}
                              </button>
                            )}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px]">{event.page_path || "—"}</td>
                          <td className="px-4 py-3">{[event.city, event.country].filter(Boolean).join(", ") || "Unknown"}</td>
                          <td className="px-5 py-3 whitespace-nowrap">{new Date(event.created_at).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>
        )}

        {/* Tab 1: Admin Candidate Proxy Mode */}
        {adminTab === "proxy" && (
          <section className="space-y-6">
            <div className="bg-white rounded-3xl border border-blue-200 shadow-sm p-6 space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-gray-100 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-black uppercase tracking-wider bg-blue-600 text-white px-2.5 py-0.5 rounded-full">
                      Admin Proxy Mode (0 AED)
                    </span>
                    <h2 className="text-base font-extrabold text-gray-900">
                      Upload Candidate CV &amp; Search Jobs Behalf of Others
                    </h2>
                  </div>
                  <p className="text-xs text-gray-500 mt-1">
                    Generates 100% white-labeled PDF &amp; DOCX bundles without altering your Admin Profile.
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  {proxyForm.full_name.trim() && (
                    <button
                      type="button"
                      onClick={handleOpenInDashboardProxy}
                      className="px-3.5 py-2 rounded-xl bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-indigo-800 text-xs font-bold cursor-pointer"
                    >
                      Open in Dashboard Proxy View
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={handleExitProxyMode}
                    className="px-3.5 py-2 rounded-xl bg-gray-100 hover:bg-gray-200 text-gray-700 text-xs font-bold cursor-pointer"
                  >
                    Exit Proxy Mode
                  </button>
                </div>
              </div>

              {proxyErrorMsg && (
                <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-xl text-xs flex items-center justify-between">
                  <span>{proxyErrorMsg}</span>
                  <button type="button" onClick={() => setProxyErrorMsg(null)} className="font-bold ml-3 cursor-pointer">Close</button>
                </div>
              )}

              {proxyStatusMsg && (
                <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-2.5 rounded-xl text-xs flex items-center justify-between">
                  <span>{proxyStatusMsg}</span>
                  <button type="button" onClick={() => setProxyStatusMsg(null)} className="font-bold ml-3 cursor-pointer">Close</button>
                </div>
              )}

              {/* Upload Row: CV PDF/DOCX + Optional Headshot */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <button
                  type="button"
                  disabled={parsingProxyCv}
                  onClick={() => cvFileInputRef.current?.click()}
                  className="border-2 border-dashed border-blue-300 hover:border-blue-500 bg-blue-50/40 rounded-2xl p-5 text-center cursor-pointer transition-colors disabled:opacity-60"
                >
                  <input
                    ref={cvFileInputRef}
                    type="file"
                    accept=".pdf,.doc,.docx,.txt"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) handleProxyCvUpload(f);
                      e.target.value = "";
                    }}
                  />
                  <div className="text-xs font-bold text-blue-900">
                    {parsingProxyCv ? "Parsing Candidate CV..." : "Upload Candidate Resume (PDF / DOCX / TXT)"}
                  </div>
                  <p className="text-[11px] text-gray-500 mt-1">
                    Auto-extracts Name, Email, Phone, LinkedIn, Skills, and Experience.
                  </p>
                </button>

                <button
                  type="button"
                  onClick={() => photoInputRef.current?.click()}
                  className="border-2 border-dashed border-gray-300 hover:border-gray-400 bg-gray-50 rounded-2xl p-5 text-center cursor-pointer transition-colors"
                >
                  <input
                    ref={photoInputRef}
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) handleProxyPhotoUpload(f);
                      e.target.value = "";
                    }}
                  />
                  <div className="text-xs font-bold text-gray-800">
                    {proxyForm.photo_data ? "Cover Letter Photo Loaded (Click to Replace)" : "Optional Candidate Photo (Cover Letter Only)"}
                  </div>
                  <p className="text-[11px] text-gray-500 mt-1">
                    Never added to ATS CV. Included only in white-label STAR Cover Letter header.
                  </p>
                </button>
              </div>

              {proxyVerifiedProfile && (
                <VerifyExtractedDetailsPanel
                  profile={proxyVerifiedProfile}
                  warnings={proxyVerifyWarnings}
                  allowOriginalPhoto={false}
                  title="Verify Extracted Details (Proxy Candidate)"
                  subtitle="Review parsed roles, dates, and candidate photo mode before searching or generating documents."
                  onChange={handleProxyVerifiedChange}
                />
              )}

              {/* Editable Candidate Fields */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">Candidate Full Name *</label>
                  <input
                    type="text"
                    value={proxyForm.full_name}
                    onChange={(e) => setProxyForm((p) => ({ ...p, full_name: e.target.value }))}
                    placeholder="e.g. Sarah Al-Hashimi"
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">Target Job Title *</label>
                  <input
                    type="text"
                    value={proxyForm.target_job_title}
                    onChange={(e) => setProxyForm((p) => ({ ...p, target_job_title: e.target.value }))}
                    placeholder="e.g. Software Engineer, Accountant, Nurse"
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">Candidate Email</label>
                  <input
                    type="email"
                    value={proxyForm.email || ""}
                    onChange={(e) => setProxyForm((p) => ({ ...p, email: e.target.value }))}
                    placeholder="candidate@gmail.com"
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">Phone</label>
                  <input
                    type="text"
                    value={proxyForm.phone || ""}
                    onChange={(e) => setProxyForm((p) => ({ ...p, phone: e.target.value }))}
                    placeholder="+971 50 123 4567"
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">Current Location</label>
                  <input
                    type="text"
                    value={proxyForm.location || ""}
                    onChange={(e) => setProxyForm((p) => ({ ...p, location: e.target.value }))}
                    placeholder="Dubai, UAE"
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">LinkedIn URL</label>
                  <input
                    type="text"
                    value={proxyForm.linkedin_url || ""}
                    onChange={(e) => setProxyForm((p) => ({ ...p, linkedin_url: e.target.value }))}
                    placeholder="https://linkedin.com/in/..."
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">Skills (comma-separated)</label>
                  <input
                    type="text"
                    value={proxySkillsText}
                    onChange={(e) => setProxySkillsText(e.target.value)}
                    placeholder="Python, FastAPI, IFRS, Patient Care..."
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="font-semibold text-gray-700 block mb-1">Experience Summary</label>
                  <input
                    type="text"
                    value={proxyForm.experience_summary || ""}
                    onChange={(e) => setProxyForm((p) => ({ ...p, experience_summary: e.target.value }))}
                    placeholder="Key roles, years, and measurable achievements"
                    className="w-full px-3.5 py-2 bg-gray-50 border border-gray-200 rounded-xl outline-none focus:border-blue-600"
                  />
                </div>
              </div>

              {/* Delivery Recipient + Search Controls */}
              <form onSubmit={handleProxySearchJobs} className="bg-gray-50 border border-gray-200 rounded-2xl p-4 grid grid-cols-1 md:grid-cols-12 gap-3 items-end text-xs">
                <div className="md:col-span-4 space-y-1">
                  <label className="font-bold text-gray-700 block">Send 5-File Bundle To</label>
                  <select
                    value={deliveryMode}
                    onChange={(e) => setDeliveryMode(e.target.value as "candidate" | "admin" | "custom")}
                    className="w-full px-3 py-2 bg-white border border-gray-200 rounded-xl outline-none"
                  >
                    <option value="candidate">Candidate&apos;s Gmail ({proxyForm.email || "fill email above"})</option>
                    <option value="admin">My Admin Gmail ({currentUser?.email})</option>
                    <option value="custom">Custom Delivery Email</option>
                  </select>
                </div>

                <div className="md:col-span-3 space-y-1">
                  <label className="font-bold text-gray-700 block">Search Region</label>
                  <select
                    value={proxyWorldwide ? "worldwide" : proxyRegionLabel}
                    onChange={(e) => {
                      if (e.target.value === "worldwide") {
                        setProxyWorldwide(true);
                      } else {
                        setProxyWorldwide(false);
                        setProxyRegionLabel(e.target.value);
                      }
                    }}
                    className="w-full px-3 py-2 bg-white border border-gray-200 rounded-xl outline-none"
                  >
                    <option value="United Arab Emirates">UAE / GCC (Abu Dhabi / Dubai)</option>
                    <option value="Saudi Arabia">Saudi Arabia (KSA)</option>
                    <option value="Qatar">Qatar (Doha)</option>
                    <option value="United Kingdom">United Kingdom</option>
                    <option value="worldwide">Worldwide</option>
                  </select>
                </div>

                {deliveryMode === "custom" && (
                  <div className="md:col-span-12 space-y-1">
                    <label className="font-bold text-gray-700 block">Custom Recipient Email</label>
                    <input
                      type="email"
                      value={customDeliveryEmail}
                      onChange={(e) => setCustomDeliveryEmail(e.target.value)}
                      placeholder="recipient@gmail.com"
                      className="w-full px-3 py-2 bg-white border border-gray-200 rounded-xl outline-none"
                    />
                  </div>
                )}

                <div className="md:col-span-2 flex flex-col gap-1.5 pb-1">
                  <div className="flex items-center gap-2">
                    <input
                      id="proxy-mgr-toggle"
                      type="checkbox"
                      checked={includeManagerAddon}
                      onChange={(e) => setIncludeManagerAddon(e.target.checked)}
                      className="rounded border-gray-300"
                    />
                    <label htmlFor="proxy-mgr-toggle" className="text-[11px] font-semibold text-gray-700">
                      Include Manager (0 AED)
                    </label>
                  </div>
                  <div className="inline-flex rounded-lg border border-gray-200 bg-white p-0.5 text-[10px] font-bold w-fit">
                    {(
                      [
                        { id: "en", label: "English" },
                        { id: "ar", label: "العربية" },
                        { id: "bilingual", label: "Bilingual" },
                      ] as const
                    ).map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setProxyLanguage(opt.id)}
                        className={`px-2 py-0.5 rounded-md cursor-pointer ${
                          proxyLanguage === opt.id ? "bg-blue-600 text-white" : "text-gray-600"
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="md:col-span-3">
                  <button
                    type="submit"
                    disabled={searchingProxyJobs}
                    className="w-full py-2.5 px-4 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white font-bold rounded-xl text-xs cursor-pointer"
                  >
                    {searchingProxyJobs ? "Searching Jobs..." : "Search Jobs for This Candidate"}
                  </button>
                </div>
              </form>
            </div>

            {/* Discovered Proxy Job Results */}
            {proxyJobs.length > 0 && (
              <div className="grid grid-cols-1 gap-4">
                {proxyJobs.map((job, idx) => {
                  const key = `${job.company_name}-${job.job_title}-${idx}`;
                  const bundle = generatedBundles[key];
                  const isGen = generatingProxyKey === key;
                  const mgr = bundle?.line_manager;
                  const gmailHref =
                    mgr?.email && bundle?.drafted_message
                      ? `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
                          mgr.email
                        )}&su=${encodeURIComponent(`quick note re: ${job.job_title} at ${job.company_name}`)}&body=${encodeURIComponent(
                          bundle.drafted_message
                        )}`
                      : null;

                  return (
                    <div key={key} className="bg-white border border-gray-200 rounded-3xl p-5 shadow-2xs space-y-3">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <h3 className="text-sm font-extrabold text-gray-900">{job.job_title}</h3>
                            <span className="text-[10px] font-bold bg-gray-100 text-gray-700 px-2 py-0.5 rounded-full">
                              {job.source_board || job.publisher}
                            </span>
                            {job.external_job_id && (
                              <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-800 border border-slate-300">
                                ID: {job.external_job_id} ({job.source_board || job.publisher})
                              </span>
                            )}
                          </div>
                          <p className="text-xs font-bold text-gray-900 mt-0.5">
                            {job.company_name} <span className="font-normal text-gray-500">• {job.location || "UAE"}</span>
                          </p>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          {(job.apply_url || job.job_url) && (
                            <a
                              href={job.apply_url || job.job_url || "#"}
                              target="_blank"
                              rel="noreferrer"
                              className="px-3 py-2 bg-gray-100 hover:bg-gray-200 text-gray-800 rounded-xl text-xs font-bold"
                            >
                              Apply Link
                            </a>
                          )}
                          <button
                            type="button"
                            disabled={isGen}
                            onClick={() => handleProxyGenerateBundle(job, idx)}
                            className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 disabled:bg-emerald-300 text-white rounded-xl text-xs font-bold cursor-pointer"
                          >
                            {isGen ? "Generating..." : "Generate & Send Bundle (0 AED)"}
                          </button>
                        </div>
                      </div>

                      {bundle && (
                        <div className="bg-emerald-50/70 border border-emerald-200 rounded-2xl p-4 space-y-3 text-xs">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-bold text-emerald-900">
                                White-Label Bundle Ready • Sent to {bundle.delivery_email}
                              </span>
                              {(() => {
                                const jobFit = bundle.job_fit_score ?? bundle.fit_score;
                                const hasFit = typeof jobFit === "number" && Number.isFinite(jobFit);
                                const hasBaseline =
                                  typeof bundle.baseline_ats_score === "number" &&
                                  Number.isFinite(bundle.baseline_ats_score);
                                const hasTailored =
                                  typeof bundle.tailored_ats_score === "number" &&
                                  Number.isFinite(bundle.tailored_ats_score);
                                const coverage = bundle.ats_keyword_coverage ?? bundle.tailored_ats_score;
                                const hasCoverage = typeof coverage === "number" && Number.isFinite(coverage);
                                const isInsufficient =
                                  bundle.score_status === "insufficient_data" || (!hasFit && !hasCoverage);

                                if (isInsufficient) {
                                  return (
                                    <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-gray-100 text-gray-600 border border-gray-300">
                                      Insufficient data
                                    </span>
                                  );
                                }

                                const parts: string[] = [];
                                if (hasFit) parts.push(`Job Fit: ${Math.round(jobFit)}%`);
                                if (hasBaseline && hasTailored) {
                                  parts.push(
                                    `ATS Coverage: ${Math.round(bundle.baseline_ats_score!)}% → ${Math.round(bundle.tailored_ats_score!)}%`
                                  );
                                } else if (hasCoverage) {
                                  parts.push(`ATS Coverage: ${Math.round(coverage!)}%`);
                                }

                                return (
                                  <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300">
                                    {parts.join(" • ")}
                                  </span>
                                );
                              })()}
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <button
                                type="button"
                                disabled={downloadingProxyAsset === `${bundle.application_id}-cv-pdf`}
                                onClick={() => void handleProxyDownload(bundle.application_id, "cv", "pdf", "Candidate_CV.pdf")}
                                className="px-2.5 py-1 bg-white border border-emerald-300 rounded-lg font-bold text-emerald-800 cursor-pointer disabled:opacity-50"
                              >
                                {downloadingProxyAsset === `${bundle.application_id}-cv-pdf` ? "Downloading..." : "Download CV (PDF)"}
                              </button>
                              <button
                                type="button"
                                disabled={downloadingProxyAsset === `${bundle.application_id}-cv-docx`}
                                onClick={() => void handleProxyDownload(bundle.application_id, "cv", "docx", "Candidate_CV.docx")}
                                className="px-2.5 py-1 bg-white border border-emerald-300 rounded-lg font-bold text-emerald-800 cursor-pointer disabled:opacity-50"
                              >
                                {downloadingProxyAsset === `${bundle.application_id}-cv-docx` ? "Downloading..." : "CV (DOCX)"}
                              </button>
                              <button
                                type="button"
                                disabled={downloadingProxyAsset === `${bundle.application_id}-cover_letter-pdf`}
                                onClick={() => void handleProxyDownload(bundle.application_id, "cover_letter", "pdf", "Candidate_Cover_Letter.pdf")}
                                className="px-2.5 py-1 bg-white border border-emerald-300 rounded-lg font-bold text-emerald-800 cursor-pointer disabled:opacity-50"
                              >
                                {downloadingProxyAsset === `${bundle.application_id}-cover_letter-pdf` ? "Downloading..." : "Cover Letter (PDF)"}
                              </button>
                              <button
                                type="button"
                                disabled={downloadingProxyAsset === `${bundle.application_id}-prep_pack-pdf`}
                                onClick={() => void handleProxyDownload(bundle.application_id, "prep_pack", "pdf", "Candidate_Prep_Pack.pdf")}
                                className="px-2.5 py-1 bg-white border border-emerald-300 rounded-lg font-bold text-emerald-800 cursor-pointer disabled:opacity-50"
                              >
                                {downloadingProxyAsset === `${bundle.application_id}-prep_pack-pdf` ? "Downloading..." : "Prep Pack (PDF)"}
                              </button>
                            </div>
                          </div>

                          {(bundle.matched_keywords?.length || bundle.matched_skills?.length) ? (
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-[10px] font-bold uppercase tracking-wide text-emerald-800 mr-1">
                                Top Added Keywords:
                              </span>
                              {(bundle.matched_keywords?.length ? bundle.matched_keywords : bundle.matched_skills)
                                .slice(0, 6)
                                .map((kw) => (
                                  <span
                                    key={kw}
                                    className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-white text-emerald-800 border border-emerald-200"
                                  >
                                    + {kw}
                                  </span>
                                ))}
                            </div>
                          ) : null}

                          {mgr && (() => {
                            const isUnavailable = mgr.contact_status === "no_verified_contact_found" || !mgr.name;
                            const liHref = (mgr.linkedin_search_url || mgr.linkedin_url) ?? undefined;
                            const careersHref = mgr.official_careers_url ?? undefined;
                            return (
                              <div className="bg-white border border-gray-200 rounded-xl p-3 space-y-1.5">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <div>
                                    <span className="font-bold text-gray-900">
                                      {isUnavailable
                                        ? `No verified contact found (${mgr.title || "Hiring Team"})`
                                        : `Decision Maker: ${mgr.name} (${mgr.title || "Hiring Lead"})`}
                                    </span>
                                    {mgr.mx_valid && (
                                      <span className="ml-2 text-[10px] font-bold text-amber-800 bg-amber-100 px-2 py-0.5 rounded-full">
                                        {mgr.verification_tier === "source_verified"
                                          ? (mgr.mx_status_label || "Source Verified")
                                          : "Domain MX active — mailbox unverified"}
                                        {mgr.email_pattern ? ` (${mgr.email_pattern})` : ""}
                                      </span>
                                    )}
                                    {!isUnavailable && mgr.email && (
                                      <div className="text-[11px] text-purple-700 font-semibold mt-0.5">
                                        Email: {mgr.email}
                                      </div>
                                    )}
                                  </div>
                                  <div className="flex flex-wrap gap-2">
                                    {careersHref && (
                                      <a
                                        href={careersHref}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="px-2.5 py-1 bg-gray-100 border border-gray-300 text-gray-800 rounded-lg text-[11px] font-bold"
                                      >
                                        Official Careers ↗
                                      </a>
                                    )}
                                    {liHref && (
                                      <a
                                        href={liHref}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="px-2.5 py-1 bg-blue-50 border border-blue-200 text-blue-700 rounded-lg text-[11px] font-bold"
                                      >
                                        Find Decision-Makers on LinkedIn ↗
                                      </a>
                                    )}
                                    {!isUnavailable && mgr.email && gmailHref && (
                                      <a
                                        href={gmailHref}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="px-2.5 py-1 bg-red-600 text-white rounded-lg text-[11px] font-bold"
                                      >
                                        Review &amp; Send in Gmail ↗
                                      </a>
                                    )}
                                  </div>
                                </div>
                                {!isUnavailable && bundle.drafted_message && (
                                  <p className="text-[11px] text-gray-700 italic">&quot;{bundle.drafted_message}&quot;</p>
                                )}
                              </div>
                            );
                          })()}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {/* Tab 2: Users, God Mode & Support */}
        {adminTab === "system" && (
          <div className="space-y-8">
          <div className="flex justify-end">
            {/* User Search Bar */}
            <div className="relative w-full sm:w-72">
              <input
                type="text"
                placeholder="Search users by email..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-9 pr-4 py-2 bg-white border border-gray-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-blue-600 shadow-2xs"
              />
              <span className="absolute left-3 top-2.5 text-gray-400 text-xs">🔍</span>
            </div>
          </div>

        {/* Super-Admin Manage Admins (God Mode) Panel */}
        {isSuperAdmin && (
          <section className="bg-slate-900 text-white rounded-3xl border border-slate-800 shadow-lg p-6 space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-black uppercase tracking-wider bg-red-600 text-white px-2.5 py-0.5 rounded-full">
                    God Mode Exclusive
                  </span>
                  <h2 className="text-base font-extrabold tracking-tight">Manage Admins (God Mode)</h2>
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Grant or revoke Admin privileges across FLEXIR.AI. Secondary admins get unlimited free unlocks but cannot add or remove other admins.
                </p>
              </div>
            </div>

            {adminError && (
              <div className="bg-red-950/70 border border-red-700 text-red-200 px-4 py-2.5 rounded-xl text-xs flex items-center justify-between">
                <span>{adminError}</span>
                <button onClick={() => setAdminError(null)} className="font-bold ml-3 cursor-pointer">Close</button>
              </div>
            )}

            {adminToast && (
              <div className="bg-emerald-950/70 border border-emerald-700 text-emerald-200 px-4 py-2.5 rounded-xl text-xs flex items-center justify-between">
                <span>{adminToast}</span>
                <button onClick={() => setAdminToast(null)} className="font-bold ml-3 cursor-pointer">Close</button>
              </div>
            )}

            <form onSubmit={handleGrantAdminByEmail} className="flex flex-col sm:flex-row gap-3">
              <input
                type="email"
                required
                placeholder="Enter email address to grant Admin role (e.g. partner@gmail.com)"
                value={newAdminEmail}
                onChange={(e) => setNewAdminEmail(e.target.value)}
                className="flex-1 px-4 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 outline-none focus:ring-2 focus:ring-red-500"
              />
              <button
                type="submit"
                disabled={managingAdmin || !newAdminEmail.includes("@")}
                className="px-5 py-2.5 bg-red-600 hover:bg-red-700 disabled:bg-red-900 disabled:text-slate-400 text-white rounded-xl text-xs font-bold transition-all cursor-pointer whitespace-nowrap"
              >
                {managingAdmin ? "Updating..." : "Make Admin"}
              </button>
            </form>

            <div className="space-y-2">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Active Admin Accounts ({users.filter((u) => u.is_admin).length})
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {users
                  .filter((u) => u.is_admin)
                  .map((adm) => {
                    const isOwner = Boolean(adm.is_super_admin || adm.email.toLowerCase() === "chefanshid@gmail.com");
                    return (
                      <div
                        key={adm.id}
                        className="flex items-center justify-between gap-3 bg-slate-950/80 border border-slate-800 px-4 py-3 rounded-2xl"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-white truncate">{adm.email}</div>
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full inline-block mt-1 ${
                              isOwner
                                ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                                : "bg-blue-500/20 text-blue-300 border border-blue-500/40"
                            }`}
                          >
                            {isOwner ? "Super-Admin (Owner)" : "Secondary Admin"}
                          </span>
                        </div>
                        {!isOwner && (
                          <button
                            type="button"
                            disabled={managingAdmin}
                            onClick={() => handleRemoveAdmin(adm.id, adm.email)}
                            className="px-3 py-1.5 bg-red-950 hover:bg-red-900 text-red-300 border border-red-800 rounded-xl text-xs font-bold transition-all cursor-pointer shrink-0"
                          >
                            Remove Admin
                          </button>
                        )}
                      </div>
                    );
                  })}
              </div>
            </div>
          </section>
        )}

        {/* User Management Table */}
        <section className="bg-white rounded-3xl border border-gray-200 shadow-sm overflow-hidden">
          <div className="p-5 border-b border-gray-100 flex items-center justify-between">
            <h2 className="text-sm font-bold text-gray-900">User Ledger & Permissions</h2>
            <span className="text-xs text-gray-500">{filteredUsers.length} user accounts found</span>
          </div>

          <div
            aria-hidden={!godModeEnabled}
            className={`overflow-x-auto transition-all duration-300 ${!godModeEnabled ? "filter blur-sm select-none pointer-events-none opacity-40" : ""}`}
          >
            <table className="w-full text-left text-xs text-gray-700">
              <thead className="bg-gray-50/80 text-[11px] uppercase tracking-wider text-gray-500 border-b border-gray-100">
                <tr>
                  <th className="py-3 px-5">User Email</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Tier</th>
                  <th className="py-3 px-4">Credits</th>
                  <th className="py-3 px-5 text-right">Quick Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 font-sans">
                {filteredUsers.map((u) => {
                  const rowIsSuper = Boolean(u.is_super_admin || u.email.toLowerCase() === "chefanshid@gmail.com");
                  return (
                    <tr
                      key={u.id}
                      className={`transition-colors ${
                        u.flashedGreen ? "bg-emerald-100/70" : "hover:bg-gray-50"
                      }`}
                    >
                      <td className="py-3.5 px-5 font-semibold text-gray-900">{u.email}</td>
                      <td className="py-3.5 px-4">
                        {rowIsSuper ? (
                          <span className="text-[10px] font-bold text-red-900 bg-red-100 border border-red-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1">
                            Super-Admin
                          </span>
                        ) : u.is_admin ? (
                          <span className="text-[10px] font-bold text-amber-900 bg-amber-100 border border-amber-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1">
                            Admin
                          </span>
                        ) : (
                          <span className="text-[10px] font-semibold text-gray-500 bg-gray-100 px-2 py-0.5 rounded-full">
                            Candidate
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 capitalize font-medium text-gray-600">{(u.subscription_tier || "free").replace("_", " ")}</td>
                      <td className="py-3.5 px-4 font-black text-gray-900">
                        {u.credits} {u.flashedGreen && <span className="text-emerald-700 font-bold ml-1 animate-bounce">+100!</span>}
                      </td>
                      <td className="py-3.5 px-5 text-right space-x-2">
                        <button
                          type="button"
                          disabled={!godModeEnabled || loadingCandidateId === u.id}
                          tabIndex={godModeEnabled ? undefined : -1}
                          onClick={() => void handleOpenCandidateProfile(u.id)}
                          className="px-2.5 py-1.5 bg-indigo-50 hover:bg-indigo-100 disabled:opacity-50 text-indigo-800 border border-indigo-200 rounded-lg text-xs font-bold cursor-pointer"
                        >
                          {loadingCandidateId === u.id ? "Loading…" : "View profile"}
                        </button>
                        {(!rowIsSuper || isSuperAdmin) && (
                          <button
                            type="button"
                            disabled={!godModeEnabled || addingCreditsUserId === u.id}
                            tabIndex={godModeEnabled ? undefined : -1}
                            onClick={() => handleAddCredits(u.id)}
                            className="px-2.5 py-1.5 bg-emerald-50 hover:bg-emerald-100 disabled:opacity-50 text-emerald-800 border border-emerald-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                          >
                            {addingCreditsUserId === u.id ? "Adding..." : "+100 Credits"}
                          </button>
                        )}
                        {isSuperAdmin && !u.is_admin && (
                          <button
                            type="button"
                            disabled={!godModeEnabled}
                            tabIndex={godModeEnabled ? undefined : -1}
                            onClick={() => handlePromoteAdmin(u.id)}
                            className="px-2.5 py-1.5 bg-purple-50 hover:bg-purple-100 disabled:opacity-50 text-purple-800 border border-purple-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                          >
                            Promote to Admin
                          </button>
                        )}
                        {isSuperAdmin && u.is_admin && !rowIsSuper && (
                          <button
                            type="button"
                            disabled={!godModeEnabled}
                            tabIndex={godModeEnabled ? undefined : -1}
                            onClick={() => handleRemoveAdmin(u.id, u.email)}
                            className="px-2.5 py-1.5 bg-red-50 hover:bg-red-100 disabled:opacity-50 text-red-800 border border-red-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                          >
                            Remove Admin
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        {/* Support & Dispute Resolution Table */}
        <section className="bg-white rounded-3xl border border-gray-200 shadow-sm overflow-hidden">
          <div className="p-5 border-b border-gray-100 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-gray-900">Customer Support & Dispute Queue</h2>
              <p className="text-xs text-gray-500">Automated 1-credit refund on line manager dispute approval.</p>
            </div>
            <span className="text-xs font-bold text-amber-700 bg-amber-50 px-2.5 py-1 rounded-full border border-amber-200">
              {tickets.length} Tickets
            </span>
          </div>

          <div className="divide-y divide-gray-100">
            {tickets.length === 0 ? (
              <div className="p-8 text-center text-xs text-gray-500">No active support tickets in queue.</div>
            ) : (
              tickets.map((t) => {
                const isResolved = resolvedTickets[t.id] || t.status === "resolved";
                return (
                  <div
                    key={t.id}
                    className={`p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-all duration-300 ${
                      isResolved ? "bg-gray-50 opacity-60" : "bg-white hover:bg-amber-50/20"
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                            isResolved ? "bg-green-100 text-green-800" : "bg-amber-100 text-amber-800"
                          }`}
                        >
                          {isResolved ? "✓ Resolved" : "Open"}
                        </span>
                        <h4 className="text-xs font-bold text-gray-900">{t.subject}</h4>
                      </div>
                      <p className="text-xs text-gray-700 italic font-sans bg-gray-50 p-2.5 rounded-lg border border-gray-100 max-w-xl">
                        &quot;{t.message}&quot;
                      </p>
                      <span className="text-[10px] text-gray-400">
                        Candidate: {t.user_email || t.user_id} • ID: {t.id}
                      </span>
                    </div>

                    <div className="shrink-0 flex items-center gap-2">
                      {isResolved ? (
                        <span className="text-xs font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-xl">
                          ✓ 1 Credit Refunded
                        </span>
                      ) : (
                        <button
                          type="button"
                          disabled={resolvingTicketId === t.id}
                          onClick={() => handleRefundAndResolve(t.id)}
                          className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-xl text-xs font-bold shadow-sm hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
                        >
                          <span>✓</span> {resolvingTicketId === t.id ? "Resolving..." : "Refund & Resolve (1 Credit)"}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </section>
          </div>
        )}

        {/* Tab 3: Reviews & Comments Moderation */}
        {adminTab === "reviews" && (
          <section className="space-y-6">
            {adminToast && (
              <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center justify-between">
                <span>{adminToast}</span>
                <button type="button" onClick={() => setAdminToast(null)} className="font-bold cursor-pointer">Close</button>
              </div>
            )}
            {adminError && (
              <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center justify-between">
                <span>{adminError}</span>
                <button type="button" onClick={() => setAdminError(null)} className="font-bold cursor-pointer">Close</button>
              </div>
            )}

            <div className="bg-white rounded-3xl border border-gray-200 shadow-sm p-6 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-gray-100 pb-4">
                <div>
                  <h2 className="text-base font-black text-gray-900">
                    Candidate Reviews &amp; Comments Moderation
                  </h2>
                  <p className="text-xs text-gray-500">
                    Feature top verified outcomes on the public /match showcase or remove inappropriate reviews.
                  </p>
                </div>
                <span className="px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-xs font-bold text-amber-800 self-start sm:self-auto">
                  {adminReviews.filter((r) => r.is_featured).length} Featured / {adminReviews.length} Total
                </span>
              </div>

              {adminReviews.length === 0 ? (
                <div className="p-8 rounded-2xl bg-gray-50 border border-dashed border-gray-200 text-center text-xs text-gray-500">
                  No candidate reviews have been posted yet.
                </div>
              ) : (
                <div className="space-y-3">
                  {adminReviews.map((rev) => (
                    <div
                      key={rev.id}
                      className="p-4 rounded-2xl border border-gray-200 bg-gray-50/60 flex flex-col md:flex-row md:items-start justify-between gap-4"
                    >
                      <div className="space-y-1.5 min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-extrabold text-gray-900">{rev.display_name}</span>
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-50 text-blue-700 border border-blue-200">
                            {rev.target_role}
                          </span>
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-white border border-gray-200 text-gray-700">
                            {rev.city}
                          </span>
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800">
                            {rev.rating} / 5 Stars
                          </span>
                          {rev.is_featured && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">
                              Featured Publicly
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-gray-700 leading-relaxed">{rev.comment_text}</p>
                        <div className="text-[11px] text-gray-400">
                          Posted {new Date(rev.created_at).toLocaleString()} • {(rev.comments || []).length} replies
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          disabled={moderatingReviewId === rev.id}
                          onClick={() => handleToggleFeatureReview(rev.id, rev.is_featured)}
                          className={`px-3.5 py-2 rounded-xl text-xs font-bold cursor-pointer transition-colors disabled:opacity-50 ${
                            rev.is_featured
                              ? "bg-emerald-600 hover:bg-emerald-700 text-white"
                              : "bg-amber-500 hover:bg-amber-600 text-white"
                          }`}
                        >
                          {rev.is_featured ? "Unfeature" : "Feature on /match"}
                        </button>
                        <button
                          type="button"
                          disabled={moderatingReviewId === rev.id}
                          onClick={() => handleDeleteAdminReview(rev.id, rev.display_name)}
                          className="px-3.5 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-bold cursor-pointer transition-colors disabled:opacity-50"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        )}
      </main>
      {selectedCandidateProfile && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-3 sm:p-6"
          role="dialog"
          aria-modal="true"
          aria-label="Read-only candidate profile"
        >
          <section className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-3xl bg-white shadow-2xl">
            <header className="sticky top-0 z-10 flex items-center justify-between border-b border-gray-200 bg-white p-5">
              <div>
                <h2 className="text-lg font-bold text-gray-900">Read-only candidate profile</h2>
                <p className="text-xs text-gray-500">{selectedCandidateProfile.email}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedCandidateProfile(null)}
                className="rounded-xl border border-gray-200 px-3 py-2 text-xs font-semibold hover:bg-gray-50"
              >
                Close
              </button>
            </header>
            <div className="space-y-6 p-5 sm:p-7">
              {selectedCandidateProfile.profile ? (
                <div className="flex flex-col gap-5 sm:flex-row">
                  {selectedCandidateProfile.profile.photo_data && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={selectedCandidateProfile.profile.photo_data}
                      alt="Candidate profile"
                      className="h-24 w-24 rounded-2xl border border-gray-200 object-cover"
                    />
                  )}
                  <div className="grid flex-1 gap-3 text-xs sm:grid-cols-2">
                    <p><strong>Name:</strong> {[selectedCandidateProfile.profile.first_name, selectedCandidateProfile.profile.last_name].filter(Boolean).join(" ") || "—"}</p>
                    <p><strong>Phone:</strong> {selectedCandidateProfile.profile.phone || "—"}</p>
                    <p><strong>Location:</strong> {selectedCandidateProfile.profile.current_location || "—"}</p>
                    <p><strong>Target role:</strong> {selectedCandidateProfile.profile.target_job_title || "—"}</p>
                    <p><strong>LinkedIn:</strong> {selectedCandidateProfile.profile.linkedin_url || "—"}</p>
                    <p><strong>Profile strength:</strong> {selectedCandidateProfile.profile.completion_percentage}%</p>
                    <p className="sm:col-span-2"><strong>Skills:</strong> {selectedCandidateProfile.profile.skills.join(", ") || "—"}</p>
                  </div>
                </div>
              ) : (
                <p className="text-sm text-gray-500">No completed profile has been submitted.</p>
              )}
              <section>
                <h3 className="mb-3 text-sm font-bold text-gray-900">Generated application documents</h3>
                {selectedCandidateProfile.applications.length === 0 ? (
                  <p className="text-xs text-gray-500">No application packs found.</p>
                ) : (
                  <div className="space-y-3">
                    {selectedCandidateProfile.applications.map((application) => (
                      <details key={application.id} className="rounded-2xl border border-gray-200 p-4">
                        <summary className="cursor-pointer text-xs font-semibold text-gray-800">
                          {application.job_posting?.job_title || "Application"} at {application.job_posting?.company_name || "Employer"} · {application.status}
                        </summary>
                        <div className="mt-3 space-y-2">
                          {application.assets.map((asset) => (
                            <details key={`${asset.asset_type}-${asset.version}`} className="rounded-xl bg-gray-50 p-3">
                              <summary className="cursor-pointer text-xs font-semibold capitalize">{asset.asset_type.replace(/_/g, " ")} · v{asset.version}</summary>
                              <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words border-t border-gray-200 pt-2 text-[11px] text-gray-700">
                                {asset.content_text || JSON.stringify(asset.content_json || {}, null, 2)}
                              </pre>
                            </details>
                          ))}
                        </div>
                      </details>
                    ))}
                  </div>
                )}
              </section>
              <p className="text-[11px] text-gray-500">Profile access is read-only and has been recorded in the platform activity ledger.</p>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

