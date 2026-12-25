// frontend/src/app/profile/page.tsx
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  ApplicationDetail,
  DefaultCVDocument,
  JobApplication,
  ManagerUnlockResponse,
  MatchedJobVacancy,
  UserResponse,
} from "@/lib/api";
import ProfileView from "@/components/profile/ProfileView";

const PENDING_APPLY_KEY = "flexir_pending_apply";
const PENDING_MANAGER_KEY = "flexir_pending_manager";

const readPendingApply = (): MatchedJobVacancy | null => {
  try {
    const raw = window.sessionStorage.getItem(PENDING_APPLY_KEY);
    return raw ? (JSON.parse(raw) as MatchedJobVacancy) : null;
  } catch {
    return null;
  }
};

const writePendingApply = (vacancy: MatchedJobVacancy | null) => {
  try {
    if (vacancy) {
      window.sessionStorage.setItem(PENDING_APPLY_KEY, JSON.stringify(vacancy));
    } else {
      window.sessionStorage.removeItem(PENDING_APPLY_KEY);
    }
  } catch {
    // Storage can be unavailable in private mode; the flow degrades gracefully.
  }
};

const readPendingManager = (): string | null => {
  try {
    return window.sessionStorage.getItem(PENDING_MANAGER_KEY);
  } catch {
    return null;
  }
};

const writePendingManager = (applicationId: string | null) => {
  try {
    if (applicationId) {
      window.sessionStorage.setItem(PENDING_MANAGER_KEY, applicationId);
    } else {
      window.sessionStorage.removeItem(PENDING_MANAGER_KEY);
    }
  } catch {
    // Storage can be unavailable in private mode; the flow degrades gracefully.
  }
};

export default function ProfileViewPage() {
  const router = useRouter();

  const [cv, setCv] = useState<DefaultCVDocument | null>(null);
  const [jobs, setJobs] = useState<MatchedJobVacancy[]>([]);
  const [jobsTotal, setJobsTotal] = useState(0);
  const [user, setUser] = useState<UserResponse | null>(null);
  const [applications, setApplications] = useState<JobApplication[]>([]);
  const [applicationDetails, setApplicationDetails] = useState<Record<string, ApplicationDetail>>({});
  const [expandedApplicationId, setExpandedApplicationId] = useState<string | null>(null);
  const [loadingApplicationId, setLoadingApplicationId] = useState<string | null>(null);
  const [managerUnlocks, setManagerUnlocks] = useState<Record<string, ManagerUnlockResponse>>({});

  const [loading, setLoading] = useState(true);
  const [jobsLoading, setJobsLoading] = useState(true);
  const [profileMissing, setProfileMissing] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");

  const [downloading, setDownloading] = useState(false);
  const [generatingId, setGeneratingId] = useState<string | null>(null);
  const [showPayment, setShowPayment] = useState(false);
  const [paymentMode, setPaymentMode] = useState<"cv" | "apply" | "manager">("cv");
  const [pendingApply, setPendingApply] = useState<MatchedJobVacancy | null>(null);
  const [pendingManagerId, setPendingManagerId] = useState<string | null>(null);

  const returnHandled = useRef(false);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const flashToast = useCallback((message: string) => {
    setToast(message);
    if (toastTimer.current) clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(""), 6000);
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimer.current) clearTimeout(toastTimer.current);
    };
  }, []);

  const loadUser = useCallback(async () => {
    const me = await api.getMe().catch(() => null);
    if (me) setUser(me);
    return me;
  }, []);

  const loadCv = useCallback(async () => {
    try {
      const document = await api.getDefaultCv();
      setCv(document);
      setProfileMissing(false);
      return document;
    } catch (err) {
      const message = err instanceof Error ? err.message : "Could not load your CV.";
      if (/profile not found|onboarding/i.test(message)) {
        setProfileMissing(true);
      } else {
        setError(message);
      }
      return null;
    }
  }, []);

  const loadJobs = useCallback(async () => {
    setJobsLoading(true);
    try {
      const response = await api.getMatchedJobs();
      setJobs(response.vacancies || []);
      setJobsTotal(response.total_matched || response.vacancies?.length || 0);
    } catch {
      // Matched jobs are a bonus surface — a failure must never block the CV.
      setJobs([]);
    } finally {
      setJobsLoading(false);
    }
  }, []);

  const loadApplications = useCallback(async () => {
    try {
      setApplications(await api.listApplications());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your application history.");
    }
  }, []);

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login?next=%2Fprofile");
      return;
    }
    let cancelled = false;
    (async () => {
      await Promise.all([loadCv(), loadUser(), loadJobs(), loadApplications()]);
      if (!cancelled) setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [router, loadCv, loadUser, loadJobs, loadApplications]);

  const handleViewDocuments = useCallback(async (applicationId: string) => {
    if (expandedApplicationId === applicationId) {
      setExpandedApplicationId(null);
      return;
    }
    setExpandedApplicationId(applicationId);
    if (applicationDetails[applicationId]) return;

    setLoadingApplicationId(applicationId);
    try {
      const detail = await api.getApplicationDetail(applicationId);
      setApplicationDetails((previous) => ({ ...previous, [applicationId]: detail }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load application documents.");
    } finally {
      setLoadingApplicationId(null);
    }
  }, [applicationDetails, expandedApplicationId]);

  const handleUnlockManager = useCallback(async (applicationId: string) => {
    setError("");
    try {
      const result = await api.unlockLineManager(applicationId);
      setManagerUnlocks((previous) => ({ ...previous, [applicationId]: result }));
      await loadApplications();
    } catch (err) {
      const message = err instanceof Error ? err.message : "Could not unlock hiring manager details.";
      if (/insufficient credits|payment required|credit.*required/i.test(message)) {
        setPendingManagerId(applicationId);
        setPaymentMode("manager");
        setShowPayment(true);
      } else {
        setError(message);
      }
    }
  }, [loadApplications]);

  const completeManagerUnlock = useCallback(
    async (applicationId: string, attempts = 8) => {
      for (let attempt = 0; attempt < attempts; attempt += 1) {
        try {
          const result = await api.unlockLineManager(applicationId);
          setManagerUnlocks((previous) => ({ ...previous, [applicationId]: result }));
          setPendingManagerId(null);
          await loadApplications();
          flashToast("Hiring manager contact unlocked. Review the draft and send it yourself.");
          return true;
        } catch (err) {
          const message = err instanceof Error ? err.message : "Could not unlock manager details.";
          if (!/insufficient credits|payment required|credit.*required/i.test(message)) {
            setError(message);
            return false;
          }
          if (attempt + 1 < attempts) {
            await new Promise((resolve) => setTimeout(resolve, 1500));
          }
        }
      }
      flashToast("Payment is processing. Try the manager unlock again in a minute.");
      return false;
    },
    [flashToast, loadApplications]
  );

  // ---------------------------------------------------------------- generate

  const generateFor = useCallback(
    async (vacancy: MatchedJobVacancy) => {
      setError("");
      setGeneratingId(vacancy.id || vacancy.job_title);
      try {
        const response = await api.generateApplicationFromDiscovery({
          job_title: vacancy.job_title,
          company_name: vacancy.company_name,
          job_description: vacancy.full_description || vacancy.description_snippet || "",
          source_url: vacancy.source_url || null,
          publisher: vacancy.platform || null,
          location: vacancy.location || null,
        });

        if (response.payment_required) {
          setPendingApply(vacancy);
          setPaymentMode("apply");
          setShowPayment(true);
          return;
        }

        flashToast(
          response.message ||
            `Application package ready for ${vacancy.job_title} at ${vacancy.company_name}.`
        );
        await Promise.all([loadUser(), loadApplications()]);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "We could not prepare this application."
        );
      } finally {
        setGeneratingId(null);
      }
    },
    [flashToast, loadApplications, loadUser]
  );

  // ---------------------------------------------------------------- payment return

  const confirmCvUnlock = useCallback(async (attempts = 8) => {
    for (let i = 0; i < attempts; i += 1) {
      const document = await api.getDefaultCv().catch(() => null);
      if (document) {
        setCv(document);
        if (document.cv_download_unlocked) return true;
      }
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
    return false;
  }, []);

  useEffect(() => {
    if (loading || returnHandled.current) return;
    const params = new URLSearchParams(window.location.search);
    if (params.get("payment") !== "success") return;
    returnHandled.current = true;

    // Clear the query string so a refresh does not replay this branch.
    window.history.replaceState({}, "", "/profile");

    (async () => {
      flashToast("Payment pending verification.");
      if (!(await api.confirmPendingCheckout())) {
        setError("Payment unconfirmed. Check your wallet before retrying.");
        return;
      }
      await loadUser();

      const pending = readPendingApply();
      if (pending) {
        writePendingApply(null);
        setPendingApply(pending);
        for (let i = 0; i < 6; i += 1) {
          const freshMe = await api.getMe().catch(() => null);
          const creditsNow = freshMe ? (freshMe.vacancy_credits ?? freshMe.credits ?? 0) : 0;
          const isSubNow = freshMe?.subscription_tier === "pro_monthly";
          const isFirstNow = freshMe ? (freshMe.free_unlocks_used ?? 0) === 0 : false;
          if (isSubNow || isFirstNow || creditsNow >= 10) {
            break;
          }
          await new Promise((resolve) => setTimeout(resolve, 1500));
        }
        await loadUser();
        await generateFor(pending);
        return;
      }

      const managerApplicationId = readPendingManager();
      if (managerApplicationId) {
        writePendingManager(null);
        setPendingManagerId(managerApplicationId);
        await completeManagerUnlock(managerApplicationId);
        return;
      }

      const unlocked = await confirmCvUnlock();
      if (unlocked) {
        await emailAndDownloadCv();
      } else {
        flashToast("Payment is still processing. Refresh in a minute to download your CV.");
      }
    })();
    // The payment return is handled once after the profile loads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading]);

  const emailAndDownloadCv = useCallback(async () => {
    let deliveryMessage = "Your CV download has started.";
    try {
      const result = await api.emailDefaultCv();
      deliveryMessage = `${result.message} Your download has started.`;
    } catch (err) {
      deliveryMessage = `Download started, but email delivery failed: ${
        err instanceof Error ? err.message : "please try again later."
      }`;
    }
    await api.downloadDefaultCv().catch((err) => {
      setError(err instanceof Error ? err.message : "Could not download your CV.");
      return null;
    });
    flashToast(deliveryMessage);
  }, [flashToast]);

  // ---------------------------------------------------------------- actions

  const handleDownload = async () => {
    setError("");
    setDownloading(true);
    try {
      const result = await api.downloadDefaultCv();
      if (result.status === "payment_required") {
        setPaymentMode("cv");
        setShowPayment(true);
        return;
      }
      let deliveryMessage = "Your CV download has started.";
      try {
        const emailResult = await api.emailDefaultCv();
        deliveryMessage = `${emailResult.message} Your download has started.`;
      } catch (err) {
        deliveryMessage = `Download started, but email delivery failed: ${
          err instanceof Error ? err.message : "please try again later."
        }`;
      }
      flashToast(deliveryMessage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "We could not prepare your CV download.");
    } finally {
      setDownloading(false);
    }
  };

  const handleApply = async (vacancy: MatchedJobVacancy) => {
    if (!user) {
      setError("Still loading your account details — please wait a second and try again.");
      return;
    }
    const isAdmin = Boolean(user.is_admin || user.is_super_admin);
    const isFirstFree = (user.free_unlocks_used ?? 0) === 0;
    const credits = user.vacancy_credits ?? user.credits ?? 0;
    const hasSubscription = user.subscription_tier === "pro_monthly";

    if (!isAdmin && !hasSubscription && !isFirstFree && credits < 10) {
      setPendingApply(vacancy);
      setPaymentMode("apply");
      setShowPayment(true);
      return;
    }

    await generateFor(vacancy);
  };

  const handlePaymentSuccess = async () => {
    setShowPayment(false);
    if (paymentMode === "cv") {
      const unlocked = await confirmCvUnlock(4);
      if (unlocked) {
        await emailAndDownloadCv();
      }
      return;
    }

    await loadUser();
    if (paymentMode === "manager" && pendingManagerId) {
      const applicationId = pendingManagerId;
      setPendingManagerId(null);
      writePendingManager(null);
      await completeManagerUnlock(applicationId, 4);
      return;
    }
    if (pendingApply) {
      const job = pendingApply;
      setPendingApply(null);
      await generateFor(job);
    }
  };

  const handleClosePayment = () => {
    setShowPayment(false);
    setPendingApply(null);
    setPendingManagerId(null);
    writePendingApply(null);
    writePendingManager(null);
  };

  const handlePaymentStart = () => {
    if (paymentMode === "apply") writePendingApply(pendingApply);
    if (paymentMode === "manager") writePendingManager(pendingManagerId);
  };

  return (
    <ProfileView
      cv={cv}
      jobs={jobs}
      jobsTotal={jobsTotal}
      user={user}
      applications={applications}
      applicationDetails={applicationDetails}
      expandedApplicationId={expandedApplicationId}
      loadingApplicationId={loadingApplicationId}
      managerUnlocks={managerUnlocks}
      loading={loading}
      jobsLoading={jobsLoading}
      profileMissing={profileMissing}
      error={error}
      toast={toast}
      downloading={downloading}
      generatingId={generatingId}
      showPayment={showPayment}
      paymentMode={paymentMode}
      onDismissError={() => setError("")}
      onDownload={handleDownload}
      onApply={handleApply}
      onViewDocuments={handleViewDocuments}
      onUnlockManager={handleUnlockManager}
      onClosePayment={handleClosePayment}
      onPaymentSuccess={handlePaymentSuccess}
      onPaymentStart={handlePaymentStart}
    />
  );
}
