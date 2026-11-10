// frontend/src/app/dashboard/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import SimulationChat from "@/components/SimulationChat";
import PaymentModal from "@/components/PaymentModal";
import SupportModal from "@/components/SupportModal";
import Logo from "@/components/Logo";
import {
  api,
  ApplicationDetail,
  JobApplication,
  MatchedJobVacancy,
  ManagerPreviewResponse,
  ManagerUnlockResponse,
  UserResponse,
} from "@/lib/api";

type MainTab = "analyze" | "community" | "analytics";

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
      const filename = `Fexr_${assetType.toUpperCase()}_${cleanRole}_${cleanComp}.pdf`;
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
  const [showSupportModal, setShowSupportModal] = useState(false);

  // Job Form state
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
        const [me, apps, matchedRes] = await Promise.all([
          api.getMe(),
          api.listApplications(),
          api.getMatchedJobs().catch((err) => {
            console.warn("Matched jobs load:", err);
            return null;
          }),
        ]);
        setUser(me);
        setApplications(apps);
        if (matchedRes?.vacancies) {
          setMatchedVacancies(matchedRes.vacancies);
          if (matchedRes.candidate_name) setCandidateName(matchedRes.candidate_name);
        }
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
          email: detail.line_manager_info.email || "",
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
          email: res.email || "",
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

    // If no contact credits and no vacancy credits, prompt payment modal
    if (contactCredits < 1 && vacancyCredits < 1) {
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
            email: res.email,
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
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const triggerWalletPulse = () => {
    setWalletPulsing(true);
    setTimeout(() => setWalletPulsing(false), 1200);
  };

  const isAdmin = Boolean(
    user?.is_admin || (user?.email && (user.email.startsWith("admin") || user.email.endsWith("@fexr.io")))
  );

  const vacancyCreditsLeft = user?.vacancy_credits ?? user?.credits ?? 0;
  const contactCreditsLeft = user?.contact_credits ?? 0;
  const hasSub = user?.subscription_tier === "pro_monthly";

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 text-xs text-gray-500">
        Initializing Fexr.io workspace...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-16">
      {/* Top Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-20 shadow-2xs">
        <div className="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Logo size="md" />
            <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full font-mono font-semibold border border-blue-100">
              GCC Co-Pilot
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Dual Wallet Badges */}
            <div
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs font-bold transition-all duration-300 ${
                walletPulsing
                  ? "bg-blue-100 border-blue-400 text-blue-900 scale-105 shadow-md"
                  : "bg-blue-50/80 border-blue-100 text-blue-700"
              }`}
              title="Credits used to run Bot 3 & Bot 4 for job applications"
            >
              <span>🎯</span>
              <span>{hasSub ? "Vacancies: Unlimited" : `Vacancies: ${vacancyCreditsLeft}`}</span>
            </div>

            <div
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-purple-100 bg-purple-50/80 text-purple-700 text-xs font-bold"
              title="Credits used to unlock Line Manager WhatsApp, Email & LinkedIn"
            >
              <span>📇</span>
              <span>Contacts: {contactCreditsLeft}</span>
            </div>

            {/* Top Up Button */}
            <button
              onClick={() => setShowPaymentModal(true)}
              className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-2xs hover:scale-105 active:scale-95 transition-all cursor-pointer whitespace-nowrap ml-1"
            >
              + Buy Credits
            </button>

            {/* Quick Navigation Links */}
            <Link
              href="/simulator"
              className="text-xs font-semibold text-gray-600 hover:text-blue-600 hover:bg-gray-100 px-2.5 py-1.5 rounded-lg transition-colors hidden sm:inline-flex items-center gap-1"
            >
              <span>🎙️</span> Simulator
            </Link>

            <Link
              href="/settings"
              className="text-xs font-semibold text-gray-600 hover:text-blue-600 hover:bg-gray-100 px-2.5 py-1.5 rounded-lg transition-colors hidden sm:inline-flex items-center gap-1"
            >
              <span>⚙️</span> Settings
            </Link>

            {isAdmin && (
              <Link
                href="/admin"
                className="text-xs font-bold text-red-700 bg-red-50 hover:bg-red-100 px-2.5 py-1.5 rounded-lg border border-red-200 transition-colors flex items-center gap-1"
              >
                <span>👑</span> Admin
              </Link>
            )}

            <button
              onClick={() => api.logout()}
              className="text-xs text-gray-500 hover:text-gray-900 font-medium transition-colors"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-6xl mx-auto px-4 py-8 space-y-8 animate-in fade-in duration-300">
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

        {/* Top Tabs: Analyze Job / Community / Analytics with Fade Transition */}
        <div className="flex border-b border-gray-200 space-x-6">
          <button
            onClick={() => setMainTab("analyze")}
            className={`pb-3 text-xs font-bold transition-all border-b-2 flex items-center gap-2 cursor-pointer ${
              mainTab === "analyze"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            <span>🎯</span> Analyze Job (Bot 3)
          </button>

          <button
            onClick={() => setMainTab("community")}
            className={`pb-3 text-xs font-bold transition-all border-b-2 flex items-center gap-2 cursor-pointer ${
              mainTab === "community"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            <span>🌐</span> Community Board
          </button>

          <button
            onClick={() => setMainTab("analytics")}
            className={`pb-3 text-xs font-bold transition-all border-b-2 flex items-center gap-2 cursor-pointer ${
              mainTab === "analytics"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            <span>📊</span> Analytics & Match Rates
          </button>
        </div>

        {/* Tab 1: Analyze Job View */}
        {mainTab === "analyze" && (
          <div className="space-y-6 animate-in fade-in duration-300">
            {/* Mode Switcher: CV-Matched Feed vs Custom JD */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white p-2.5 rounded-2xl border border-gray-200 shadow-2xs">
              <div className="flex items-center gap-1.5 p-1 bg-gray-100/90 rounded-xl">
                <button
                  type="button"
                  onClick={() => setOpportunityMode("feed")}
                  className={`px-4 py-2 rounded-lg text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${
                    opportunityMode === "feed"
                      ? "bg-white text-blue-600 shadow-xs border border-gray-200"
                      : "text-gray-600 hover:text-gray-900"
                  }`}
                >
                  <span>🎯</span>
                  <span>GCC CV-Matched Vacancies</span>
                  <span className="bg-blue-100 text-blue-800 text-[10px] px-1.5 py-0.5 rounded-full font-extrabold">
                    {filteredVacancies.length} LIVE
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => setOpportunityMode("custom")}
                  className={`px-4 py-2 rounded-lg text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${
                    opportunityMode === "custom"
                      ? "bg-white text-blue-600 shadow-xs border border-gray-200"
                      : "text-gray-600 hover:text-gray-900"
                  }`}
                >
                  <span>📋</span>
                  <span>Paste Custom JD / URL</span>
                </button>
              </div>

              <div className="text-[11px] text-gray-500 px-2 flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                <span>
                  Candidate Profile: <strong className="text-gray-900 font-semibold">{candidateName || user?.full_name || "Muhammed Ansheed"}</strong>
                </span>
                <span className="text-gray-300">•</span>
                <span className="bg-emerald-50 text-emerald-700 font-semibold px-2 py-0.5 rounded-full text-[10px] border border-emerald-100">
                  Michelin & Luxury Hospitality Verified
                </span>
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

            {/* View A: CV-Matched Opportunities Board */}
            {opportunityMode === "feed" && (
              <section className="space-y-5">
                {/* Search & Filter Control Bar */}
                <div className="bg-white p-5 rounded-3xl border border-gray-200 shadow-sm space-y-4">
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                    <div>
                      <h2 className="text-base font-bold text-gray-900 flex items-center gap-2">
                        <span>🔍</span>
                        <span>GCC Luxury Hospitality & Culinary Vacancies</span>
                      </h2>
                      <p className="text-xs text-gray-500 mt-0.5">
                        Scanned from LinkedIn, Indeed, Naukrigulf, Bayt & CatererGlobal • Auto-ranked by ATS fit with your CV.
                      </p>
                    </div>

                    <div className="text-xs text-gray-500 font-medium">
                      Showing <strong className="text-blue-600 font-bold">{filteredVacancies.length}</strong> opportunities
                    </div>
                  </div>

                  {/* Search Input */}
                  <div className="relative">
                    <input
                      type="text"
                      placeholder="Search companies (e.g., Mandarin Oriental, Jumeirah, Atlantis, Four Seasons) or roles (e.g. Demi Chef, Butchery)..."
                      value={jobSearchQuery}
                      onChange={(e) => setJobSearchQuery(e.target.value)}
                      className="w-full pl-10 pr-10 py-3 bg-gray-50/70 border border-gray-200 rounded-2xl text-xs focus:bg-white focus:ring-2 focus:ring-blue-600 focus:border-blue-600 outline-none transition-all placeholder:text-gray-400"
                    />
                    <span className="absolute left-3.5 top-3.5 text-gray-400 text-sm">🔍</span>
                    {jobSearchQuery && (
                      <button
                        onClick={() => setJobSearchQuery("")}
                        className="absolute right-3.5 top-3 text-gray-400 hover:text-gray-600 text-xs font-bold cursor-pointer"
                      >
                        ✕
                      </button>
                    )}
                  </div>

                  {/* Platform & Location Filter Chips */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1 border-t border-gray-100">
                    {/* Platform Filter */}
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="text-[11px] font-bold text-gray-400 uppercase tracking-wider mr-1">Platform:</span>
                      {[
                        { label: "All Platforms", val: "all" },
                        { label: "LinkedIn", val: "linkedin" },
                        { label: "Indeed", val: "indeed" },
                        { label: "Naukrigulf", val: "naukrigulf" },
                        { label: "CatererGlobal", val: "catererglobal" },
                        { label: "Bayt", val: "bayt" },
                      ].map((item) => (
                        <button
                          key={item.val}
                          type="button"
                          onClick={() => setSelectedPlatform(item.val)}
                          className={`px-3 py-1 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
                            selectedPlatform === item.val
                              ? "bg-blue-600 text-white shadow-xs font-bold"
                              : "bg-gray-100 text-gray-600 hover:bg-gray-200 hover:text-gray-900"
                          }`}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>

                    {/* Location Filter */}
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="text-[11px] font-bold text-gray-400 uppercase tracking-wider mr-1">Location:</span>
                      {[
                        { label: "All GCC", val: "all" },
                        { label: "Abu Dhabi", val: "abu dhabi" },
                        { label: "Dubai", val: "dubai" },
                        { label: "Riyadh", val: "riyadh" },
                      ].map((item) => (
                        <button
                          key={item.val}
                          type="button"
                          onClick={() => setSelectedLocation(item.val)}
                          className={`px-2.5 py-1 rounded-xl text-[11px] font-semibold transition-all cursor-pointer ${
                            selectedLocation === item.val
                              ? "bg-gray-900 text-white shadow-xs font-bold"
                              : "bg-gray-100 text-gray-600 hover:bg-gray-200 hover:text-gray-900"
                          }`}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Vacancies Feed Cards */}
                {filteredVacancies.length === 0 ? (
                  <div className="text-center py-12 bg-white rounded-3xl border border-gray-200 space-y-3">
                    <span className="text-3xl">🔍</span>
                    <p className="text-gray-700 text-xs font-semibold">No vacancies found matching your current filter.</p>
                    <button
                      type="button"
                      onClick={() => {
                        setJobSearchQuery("");
                        setSelectedPlatform("all");
                        setSelectedLocation("all");
                      }}
                      className="px-4 py-2 bg-blue-50 text-blue-700 hover:bg-blue-100 rounded-xl text-xs font-bold cursor-pointer transition-all"
                    >
                      Reset All Filters
                    </button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-4">
                    {filteredVacancies.map((v) => {
                      const isApplying = oneClickStartingId === v.id;
                      const platformBadgeStyle =
                        v.platform === "LinkedIn"
                          ? "bg-sky-50 text-sky-700 border-sky-200"
                          : v.platform === "Indeed"
                          ? "bg-indigo-50 text-indigo-700 border-indigo-200"
                          : v.platform === "Naukrigulf"
                          ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                          : v.platform === "CatererGlobal"
                          ? "bg-amber-50 text-amber-800 border-amber-200"
                          : "bg-rose-50 text-rose-700 border-rose-200";

                      return (
                        <div
                          key={v.id}
                          className="bg-white p-5 rounded-3xl border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all space-y-4 animate-in slide-in-from-bottom-2 duration-200"
                        >
                          {/* Card Header */}
                          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                            <div className="space-y-1">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="font-black text-gray-900 text-sm tracking-tight">{v.company_name}</span>
                                <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold border ${platformBadgeStyle}`}>
                                  {v.platform === "LinkedIn" ? "🔵 LinkedIn GCC" :
                                   v.platform === "Indeed" ? "🟣 Indeed UAE" :
                                   v.platform === "Naukrigulf" ? "🟢 Naukrigulf" :
                                   v.platform === "CatererGlobal" ? "🟡 CatererGlobal" : "🔴 Bayt.com"}
                                </span>
                                <span className="text-[11px] text-gray-500 flex items-center gap-1">
                                  <span>📍</span> {v.location}
                                </span>
                                <span className="text-[10px] text-gray-400 font-medium">
                                  ⏱ {v.posted_at}
                                </span>
                              </div>
                              <h3 className="font-extrabold text-blue-900 text-base">{v.job_title}</h3>
                            </div>

                            {/* Fit Score Badge */}
                            <div className="shrink-0 flex items-center gap-2 bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-2xl shadow-2xs">
                              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                              <div className="text-right">
                                <div className="text-xs font-black text-emerald-800">{v.ats_fit_score}% ATS Fit</div>
                                <div className="text-[9px] font-bold text-emerald-600 uppercase tracking-tight">Verified CV Match</div>
                              </div>
                            </div>
                          </div>

                          {/* Compensation & Snippet */}
                          {v.salary_range && (
                            <div className="inline-flex items-center gap-1.5 bg-amber-50 text-amber-900 border border-amber-200 px-3 py-1 rounded-xl text-xs font-bold">
                              <span>💰</span>
                              <span>Est: {v.salary_range}</span>
                            </div>
                          )}

                          <p className="text-xs text-gray-600 leading-relaxed font-sans line-clamp-2">
                            {v.description_snippet}
                          </p>

                          {/* Skills & Transferable Strengths */}
                          <div className="space-y-2 pt-1 border-t border-gray-100">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mr-1">Required:</span>
                              {v.required_skills.map((skill) => (
                                <span
                                  key={skill}
                                  className="text-[10px] font-semibold bg-gray-100 text-gray-700 px-2.5 py-0.5 rounded-lg border border-gray-200"
                                >
                                  ✓ {skill}
                                </span>
                              ))}
                            </div>

                            {v.transferable_strengths && v.transferable_strengths.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="text-[10px] font-bold text-indigo-500 uppercase tracking-wider mr-1">Candidate Strengths:</span>
                                {v.transferable_strengths.map((str) => (
                                  <span
                                    key={str}
                                    className="text-[10px] font-bold bg-indigo-50 text-indigo-800 px-2.5 py-0.5 rounded-lg border border-indigo-100"
                                  >
                                    ★ {str}
                                  </span>
                                ))}
                              </div>
                            )}

                            {v.hiring_manager_teaser && (
                              <div className="flex items-center gap-2 text-[11px] text-purple-700 bg-purple-50/70 border border-purple-100 px-2.5 py-1 rounded-xl font-medium">
                                <span>👤</span>
                                <span>Target Line Manager: <strong>{v.hiring_manager_teaser}</strong> (Direct contact unlockable)</span>
                              </div>
                            )}
                          </div>

                          {/* Card Actions */}
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-gray-100">
                            <a
                              href={v.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 text-xs font-bold text-gray-600 hover:text-blue-600 transition-colors cursor-pointer"
                            >
                              <span>👉 View Vacancy on {v.platform}</span>
                              <span className="text-[10px]">↗</span>
                            </a>

                            <button
                              type="button"
                              disabled={isApplying || (!hasSub && vacancyCreditsLeft < 1)}
                              onClick={() => handleOneClickApply(v)}
                              className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center justify-center gap-2 cursor-pointer"
                            >
                              {isApplying ? (
                                <>
                                  <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                                  <span>Generating Tailored Package...</span>
                                </>
                              ) : (
                                <>
                                  <span>⚡ 1-Click Match & Prep Package</span>
                                  <span className="text-[10px] opacity-80">({hasSub ? "Unlimited" : "1 Credit"})</span>
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            )}

            {/* View B: Manual Custom JD / URL Analyzer Form */}
            {opportunityMode === "custom" && (
              <section className="bg-white p-6 rounded-3xl shadow-sm border border-gray-200 space-y-4">
                <div>
                  <h2 className="text-base font-bold text-gray-900">Paste Custom Job Description (Bot 3)</h2>
                  <p className="text-xs text-gray-500 mt-0.5">
                    Paste any GCC job description or company careers link. Bot 3 computes your ATS fit score, uncovers skill gaps, and prepares your application.
                  </p>
                </div>

                <form onSubmit={handleAnalyze} className="space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <input
                      type="text"
                      placeholder="Target Job Title (e.g. Demi Chef De Partie / Senior Sous Chef)"
                      value={jobTitle}
                      onChange={(e) => setJobTitle(e.target.value)}
                      required
                      className="px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                    />
                    <input
                      type="text"
                      placeholder="Company Name (e.g. Mandarin Oriental / Jumeirah / Atlantis)"
                      value={company}
                      onChange={(e) => setCompany(e.target.value)}
                      required
                      className="px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                    />
                  </div>

                  <input
                    type="url"
                    placeholder="Direct Job URL (e.g. LinkedIn or company careers portal)"
                    value={sourceUrl}
                    onChange={(e) => setSourceUrl(e.target.value)}
                    required
                    className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                  />

                  <textarea
                    placeholder="Paste the full job description text here (requirements, duties, skills)..."
                    value={jdText}
                    onChange={(e) => setJdText(e.target.value)}
                    required
                    rows={5}
                    className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none resize-none font-sans"
                  />
                  <div className="flex justify-between items-center text-[11px] text-gray-400 -mt-2 px-1">
                    <span>💡 Tip: Paste full requirements or duties for 90%+ ATS precision.</span>
                    <span>{jdText.length} chars</span>
                  </div>

                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pt-2">
                    <span className="text-[11px] text-gray-500">
                      {hasSub ? "Unlimited Plan active" : "Consumes 1 Vacancy Credit upon analysis"}
                    </span>
                    <button
                      type="submit"
                      disabled={analyzing || (!hasSub && vacancyCreditsLeft < 1)}
                      className="px-6 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center justify-center gap-2 cursor-pointer"
                    >
                      {analyzing ? (
                        <>
                          <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                          <span>Bot 3 is reading the JD...</span>
                        </>
                      ) : (
                        <span>{hasSub ? "Analyze Match (Unlimited) →" : "Analyze Match (1 Vacancy Credit) →"}</span>
                      )}
                    </button>
                  </div>
                </form>
              </section>
            )}

            {/* Application Cards List */}
            <section className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-gray-900">Your Application Pipeline</h2>
                <div className="flex items-center gap-3">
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
                  {applications.map((app) => {
                    const radius = 22;
                    const circumference = 2 * Math.PI * radius;
                    const ringColor =
                      app.fit_score >= 80 ? "stroke-emerald-500" : app.fit_score >= 60 ? "stroke-amber-500" : "stroke-red-500";

                    return (
                      <div
                        key={app.id}
                        className="bg-white p-5 rounded-3xl border border-gray-200 shadow-sm hover:border-blue-400 hover:shadow-md transition-all flex flex-col md:flex-row md:items-center justify-between gap-5 animate-in slide-in-from-bottom-3 duration-300"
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
                            <button
                              onClick={() => viewDetail(app.id)}
                              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
                            >
                              <span>📦</span> View Package
                            </button>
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
          <div className="bg-white p-8 rounded-3xl border border-gray-200 shadow-sm text-center space-y-4 animate-in fade-in duration-300">
            <div className="w-16 h-16 bg-blue-50 text-blue-600 rounded-3xl flex items-center justify-center text-3xl mx-auto shadow-inner">
              🌐
            </div>
            <div className="max-w-md mx-auto space-y-1">
              <h3 className="text-base font-bold text-gray-900">GCC Community Job Feed</h3>
              <p className="text-xs text-gray-500">
                Browse verified openings shared by peer candidates in UAE, KSA, and Qatar. Analyze any posting with 1-click.
              </p>
            </div>
            <Link
              href="/community"
              className="inline-flex px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-xl text-xs shadow-md hover:scale-105 active:scale-95 transition-all"
            >
              Open Full Community Board →
            </Link>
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
              <div className="flex border-b border-gray-200 px-6 bg-white gap-3 overflow-x-auto">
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
                      {contactCreditsLeft > 0 ? "1 Contact" : "5 AED"}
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
                        email: selectedApp.line_manager_info.email || "",
                        drafted_message: draftedMessage || "",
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

                // If linkedin_url is not null (paid), show the actual URL and the "Copy" button
                if (isPaid && activeUnlocked?.linkedin_url) {
                  return (
                    <div className="space-y-5 max-w-2xl mx-auto animate-in fade-in duration-300">
                      <div className="bg-white border border-purple-100 rounded-3xl p-6 shadow-sm space-y-4">
                        <div className="pb-3 border-b border-gray-100">
                          <span className="text-[10px] font-bold text-emerald-700 bg-emerald-100 px-2.5 py-0.5 rounded-full uppercase">
                            ✓ Direct Line Unlocked
                          </span>
                          <h3 className="text-base font-bold text-gray-900 mt-1">{activeUnlocked.name}</h3>
                          <p className="text-xs text-gray-600">{activeUnlocked.title} at {selectedApp.job_posting?.company_name}</p>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div className="bg-gray-50 p-3.5 rounded-2xl border border-gray-200 space-y-1">
                            <span className="text-[10px] font-bold uppercase text-gray-400 block">LinkedIn URL</span>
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
                              {copiedLinkedIn ? "✓ Copied" : "Copy Profile URL"}
                            </button>
                          </div>

                          <div className="bg-gray-50 p-3.5 rounded-2xl border border-gray-200 space-y-1">
                            <span className="text-[10px] font-bold uppercase text-gray-400 block">Verified Email</span>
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
                                {copiedEmail ? "✓ Copied" : "Copy Email"}
                              </button>
                            )}
                          </div>
                        </div>

                        {/* Tailored 3-Sentence Message */}
                        <div className="bg-purple-50/70 p-4 rounded-2xl border border-purple-200 space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-purple-900">Tailored 3-Sentence Hook (Gemini):</span>
                            <button
                              onClick={() => {
                                const msg = (activeUnlocked as any).drafted_message || draftedMessage;
                                if (msg) copyToClipboard(msg);
                              }}
                              className="px-3 py-1 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-xs font-bold shadow-2xs hover:scale-105 active:scale-95 transition-all cursor-pointer"
                            >
                              {copied ? "✓ Copied" : "Copy Message"}
                            </button>
                          </div>
                          <p className="text-xs text-gray-800 italic bg-white p-3 rounded-xl border border-purple-100">
                            &quot;{(activeUnlocked as any).drafted_message || draftedMessage || 'Ready to reach out directly.'}&quot;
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
                            ⚠️ Report an Issue / Request Refund
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                }

                // If linkedin_url is null (free preview), show the blurred placeholder and the "Unlock Details ($1)" button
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
                              🔒 Unlock Details ({contactCreditsLeft > 0 ? "1 Contact Credit" : "5 AED"})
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
                const rawWhatsapp = (selectedApp.line_manager_info as any)?.whatsapp || "971501234567";
                const whatsappDigits = rawWhatsapp.replace(/[^0-9]/g, "");

                // 1. WhatsApp Draft (< 50 words)
                const whatsappDraft = `Hi ${managerName}, I saw the ${jobTitle} opening on your team at ${company}. My background delivering measurable results aligns with your department roadmap. Would welcome connecting briefly—happy to continue on LinkedIn or Email if preferred: ${linkedinUrl || "my profile"}.`;

                // 2. LinkedIn Draft (< 100 words)
                const linkedinDraft = `Hi ${managerName},

I noticed the ${jobTitle} opening with your team at ${company} and wanted to reach out directly.

My background closely aligns with the deliverables and core challenges your group is driving this quarter. I would welcome a brief 5-minute conversation to explore how my experience can add immediate value to your group.

Best regards,
${user?.email?.split("@")[0] || "Candidate"}`;

                // 3. Executive Email Draft (< 150 words)
                const emailSubject = `Application for ${jobTitle} - Direct Inquiry`;
                const emailBody = `Dear ${managerName},

I am writing to express my strong interest in the ${jobTitle} position at ${company}.

Having followed ${company}'s growth across the GCC, I have developed specialized expertise that directly addresses the operational requirements of this role. My background allows me to onboard rapidly and contribute from day one.

I have attached my tailored ATS-optimized CV for your review and would welcome an introductory conversation this week.

Sincerely,
${user?.email || "Candidate"}`;

                // Cadence calculation
                const isSent = selectedApp.status === "outreach_sent";
                const sentAtStr = selectedApp.line_manager_info?.outreach_sent_at || selectedApp.created_at;
                const diffDays = isSent
                  ? Math.floor((Date.now() - new Date(sentAtStr).getTime()) / (1000 * 60 * 60 * 24))
                  : 0;
                const isFollowUpDue = isSent && diffDays >= 5;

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
                                ✓ Outreach Logged {diffDays} day(s) ago • Next check-in due in {5 - diffDays} day(s)
                              </span>
                            )}
                          </div>
                        ) : (
                          <p className="text-[11px] text-gray-500 pt-0.5">
                            Send via your choice of channel, then click <strong>Mark as Sent</strong> to activate your 5-day cadence tracker.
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
                            <a
                              href={`https://wa.me/${whatsappDigits}?text=${encodeURIComponent(whatsappDraft)}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-4 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all inline-flex items-center gap-1.5 cursor-pointer"
                            >
                              <span>💬</span> Send via WhatsApp
                            </a>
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

                      {/* CARD 3: Executive Email Sniper (< 150 words) */}
                      <div className="bg-white border border-purple-200 rounded-3xl p-5 shadow-xs space-y-3 hover:border-purple-400 transition-colors">
                        <div className="flex items-center justify-between pb-2 border-b border-gray-100">
                          <div className="flex items-center gap-2">
                            <span className="text-lg">✉️</span>
                            <div>
                              <h4 className="text-xs font-bold text-gray-900">Executive Email Pitch</h4>
                              <span className="text-[10px] text-purple-700 font-semibold bg-purple-50 px-2 py-0.5 rounded-full">
                                &lt; 150 Words • High Impact
                              </span>
                            </div>
                          </div>
                          <span className="text-[11px] text-gray-400 font-mono">mailto: Deep Link</span>
                        </div>

                        <div className="text-[11px] font-semibold text-purple-900 bg-purple-50 px-3 py-1.5 rounded-xl border border-purple-100">
                          Subject: {emailSubject}
                        </div>

                        <pre className="p-3.5 bg-purple-50/30 rounded-2xl border border-purple-100 text-xs text-gray-800 leading-relaxed font-sans whitespace-pre-wrap">
                          {emailBody}
                        </pre>

                        <div className="flex items-center justify-between pt-1">
                          <span className="text-[11px] text-gray-500">
                            Delivers to {email || "decision maker"} via default email client
                          </span>
                          <div className="flex items-center gap-2">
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
                              href={`mailto:${email || "hiring@company.com"}?subject=${encodeURIComponent(emailSubject)}&body=${encodeURIComponent(emailBody)}`}
                              className="px-4 py-1.5 bg-purple-600 hover:bg-purple-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all inline-flex items-center gap-1.5 cursor-pointer"
                            >
                              <span>✉️</span> Send via Email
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
                  disabled={Boolean(downloadingPdf) || isPreparingOrAnalyzing}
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

      {/* Reusable Payment Modal */}
      <PaymentModal
        isOpen={showPaymentModal}
        onClose={() => setShowPaymentModal(false)}
        title="Add Funds to Fexr.io Wallet"
        onSuccess={() => {
          api.getMe().then((u) => {
            setUser(u);
            triggerWalletPulse();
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
