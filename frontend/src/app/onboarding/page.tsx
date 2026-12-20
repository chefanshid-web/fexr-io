// frontend/src/app/onboarding/page.tsx
"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, CandidateProfile, PhotoMode, ProfileIntakePayload } from "@/lib/api";
import Logo from "@/components/Logo";
import JourneyStepper from "@/components/JourneyStepper";
import VerifyExtractedDetailsPanel from "@/components/VerifyExtractedDetailsPanel";

/** Only same-origin, absolute paths are allowed as a post-onboarding destination. */
function safeNextPath(value: string | null): string | null {
  if (!value) return null;
  if (!value.startsWith("/") || value.startsWith("//")) return null;
  if (value.includes("\\") || value.includes("\n") || value.includes("\r")) return null;
  return value;
}

const GCC_COUNTRIES = [
  { id: "uae", label: "United Arab Emirates 🇦🇪" },
  { id: "saudi_arabia", label: "Saudi Arabia 🇸🇦" },
  { id: "qatar", label: "Qatar 🇶🇦" },
  { id: "kuwait", label: "Kuwait 🇰🇼" },
  { id: "bahrain", label: "Bahrain 🇧🇭" },
  { id: "oman", label: "Oman 🇴🇲" },
];

const TARGET_COUNTRY_CODES = [
  { code: "AE", label: "United Arab Emirates (AE)" },
  { code: "SA", label: "Saudi Arabia (SA)" },
  { code: "QA", label: "Qatar (QA)" },
  { code: "KW", label: "Kuwait (KW)" },
  { code: "BH", label: "Bahrain (BH)" },
  { code: "OM", label: "Oman (OM)" },
];

const VISA_STATUS_OPTIONS = [
  { value: "transferable_residence", label: "Inside GCC - Transferable Residence / Employment Visa" },
  { value: "inside_uae_visit", label: "Inside UAE / GCC - Visit Visa (Immediate Joiner)" },
  { value: "outside_gcc_needs_sponsorship", label: "Outside GCC - Needs Visa Sponsorship" },
];

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState<1 | 2>(1);
  const [isDragOver, setIsDragOver] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const normalizeLinkedInUrl = (raw?: string | null): string => {
    const trimmed = (raw || "").trim();
    if (!trimmed) return "";
    const slugMatch = trimmed.match(/linkedin\.com\/(?:mwlite\/)?(?:in|pub)\/([^/?#]+)/i);
    if (slugMatch && slugMatch[1]) {
      return `https://www.linkedin.com/in/${decodeURIComponent(slugMatch[1]).trim().toLowerCase()}`;
    }
    return /^https?:\/\//i.test(trimmed)
      ? trimmed.split("?")[0].split("#")[0]
      : `https://${trimmed.replace(/^\/+/, "").split("?")[0].split("#")[0]}`;
  };

  const [form, setForm] = useState<ProfileIntakePayload>({
    first_name: "",
    last_name: "",
    phone: "",
    current_location: "Dubai, UAE",
    linkedin_url: "",
    target_countries: ["uae", "saudi_arabia"],
    target_country: "AE",
    nationality: "",
    visa_status: "transferable_residence",
    notice_period_days: 30,
    is_fresher: false,
    target_job_title: "",
    target_company_type: "MNC / Multinational",
    target_industry: "",
    skills_raw: "",
    experience_raw: "",
    education_raw: "",
  });

  const [academicProjects, setAcademicProjects] = useState("");
  const [verifiedProfile, setVerifiedProfile] = useState<CandidateProfile | null>(null);
  const [verifyWarnings, setVerifyWarnings] = useState<string[]>([]);
  const [originalPhotoUrl, setOriginalPhotoUrl] = useState<string | null>(null);

  const formatVerifiedExperienceText = (vp: CandidateProfile): string => {
    return vp.experience
      .map((item) => {
        const range = [item.start_date, item.end_date].filter(Boolean).join(" – ");
        const extra = item.additional_date_ranges?.length
          ? ` (${[range, ...item.additional_date_ranges].filter(Boolean).join("; ")})`
          : range
            ? ` (${range})`
            : "";
        const employerPart = item.outlet_or_department
          ? `${item.employer} (${item.outlet_or_department})`
          : item.employer;
        const header = `${item.job_title} at ${employerPart}${extra}`;
        const bullets = item.bullets?.length ? `\n${item.bullets.map((b) => `- ${b}`).join("\n")}` : "";
        return `${header}${bullets}`;
      })
      .join("\n\n");
  };

  const handleVerifiedProfileChange = (nextVp: CandidateProfile) => {
    setVerifiedProfile(nextVp);
    setForm((prev) => ({
      ...prev,
      photo_mode: nextVp.photo_mode,
      photo_data: nextVp.photo_mode === "none" ? undefined : (nextVp.photo_url || undefined),
      experience_raw: nextVp.experience.length
        ? formatVerifiedExperienceText(nextVp)
        : prev.experience_raw,
    }));
  };

  const expRef = useRef<HTMLTextAreaElement>(null);
  const eduRef = useRef<HTMLTextAreaElement>(null);
  const skillsRef = useRef<HTMLTextAreaElement>(null);
  const projRef = useRef<HTMLTextAreaElement>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }
    // Pre-fill any instant match handoff captured on /match prior to OTP login
    if (typeof window !== "undefined") {
      try {
        const rawHandoff = sessionStorage.getItem("flexir_match_handoff");
        if (rawHandoff) {
          const handoff = JSON.parse(rawHandoff);
          const nameParts = String(handoff.candidate_name || "").trim().split(/\s+/);
          setForm((prev) => ({
            ...prev,
            first_name: prev.first_name || nameParts[0] || "",
            last_name: prev.last_name || nameParts.slice(1).join(" ") || "",
            linkedin_url: prev.linkedin_url || normalizeLinkedInUrl(handoff.linkedin_url) || "",
            target_job_title: prev.target_job_title || handoff.target_job_title || "",
            skills_raw:
              prev.skills_raw ||
              (Array.isArray(handoff.skills) ? handoff.skills.join(", ") : ""),
          }));
        }
      } catch {
        // Ignore malformed handoff payload
      }
    }
    // Auto-load existing saved profile if available
    api.getProfile().then((existing) => {
      if (existing && existing.completion_percentage && existing.completion_percentage > 0) {
        setForm((prev) => ({
          ...prev,
          first_name: existing.first_name || prev.first_name,
          last_name: existing.last_name || prev.last_name,
          phone: existing.phone || prev.phone,
          current_location: existing.current_location || prev.current_location,
          linkedin_url: normalizeLinkedInUrl(existing.linkedin_url) || prev.linkedin_url,
          target_job_title: existing.target_job_title || prev.target_job_title || "",
          target_industry: existing.target_industry || prev.target_industry || "",
          target_company_type: existing.target_company_type || prev.target_company_type,
          target_country: existing.target_country || prev.target_country,
          target_countries:
            Array.isArray(existing.target_countries) && existing.target_countries.length > 0
              ? existing.target_countries
              : prev.target_countries,
          nationality: existing.nationality || prev.nationality,
          visa_status: existing.visa_status || prev.visa_status,
          notice_period_days:
            typeof existing.notice_period_days === "number"
              ? existing.notice_period_days
              : prev.notice_period_days,
          skills_raw: Array.isArray(existing.skills) ? existing.skills.join(", ") : (existing.skills || prev.skills_raw),
          experience_raw: Array.isArray(existing.experience)
            ? existing.experience
                .map((e: any) => {
                  if (typeof e === "string") return e;
                  if (e?.details && !e?.title && !e?.company) return String(e.details);
                  const role = e?.job_title || e?.title || "";
                  const company = e?.company || "";
                  const header = [role, company].filter(Boolean).join(" at ");
                  const body = Array.isArray(e?.highlights)
                    ? e.highlights.join("; ")
                    : e?.description || e?.details || "";
                  return [header, body].filter(Boolean).join(": ");
                })
                .filter(Boolean)
                .join("\n\n") || prev.experience_raw
            : prev.experience_raw,
          education_raw: Array.isArray(existing.education)
            ? existing.education
                .map((e: any) => {
                  if (typeof e === "string") return e;
                  if (e?.details && !e?.degree && !e?.institution) return String(e.details);
                  return [e?.degree, e?.institution].filter(Boolean).join(" from ") || e?.details || "";
                })
                .filter(Boolean)
                .join("\n") || prev.education_raw
            : prev.education_raw,
          photo_mode: existing.photo_mode || (existing.photo_data ? "original" : "none"),
          photo_data: existing.photo_mode === "none" ? undefined : (existing.photo_data || prev.photo_data),
        }));
        if (existing.photo_data) {
          setOriginalPhotoUrl(existing.photo_data);
        }
        if (existing.verified_profile) {
          setVerifiedProfile(existing.verified_profile);
        }
        setStep(2);
      }
    }).catch(() => {
      // Continue onboarding if no profile found
    });
  }, [router]);

  // Auto-expand textareas
  const handleTextareaInput = (ref: React.RefObject<HTMLTextAreaElement | null>) => {
    if (ref.current) {
      ref.current.style.height = "auto";
      ref.current.style.height = `${ref.current.scrollHeight}px`;
    }
  };

  const handlePhotoUpload = (file?: File) => {
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > 2 * 1024 * 1024) {
      setError("Choose a JPG, PNG, or WebP image under 2 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        const resultStr = reader.result;
        setForm((prev) => ({
          ...prev,
          photo_mode: "uploaded",
          photo_data: resultStr,
        }));
        setVerifiedProfile((prev) =>
          prev ? { ...prev, photo_mode: "uploaded", photo_url: resultStr } : prev
        );
        setError("");
      }
    };
    reader.onerror = () => setError("Could not read the selected image. Please try again.");
    reader.readAsDataURL(file);
  };

  const updateField = (field: keyof ProfileIntakePayload, value: any) => {
    setForm((prev) => ({ ...prev, [field]: value }));
    if (fieldErrors[field]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[field];
        return next;
      });
    }
  };

  const toggleCountry = (countryId: string) => {
    const current = [...form.target_countries];
    const idx = current.indexOf(countryId);
    if (idx > -1) {
      if (current.length > 1) current.splice(idx, 1);
    } else {
      current.push(countryId);
    }
    updateField("target_countries", current);
  };

  const handleFileUpload = async (file?: File) => {
    if (!file) return;
    if (!/\.(pdf|doc|docx)$/i.test(file.name)) {
      setError("Please upload a PDF or Word (.doc/.docx) CV file.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError("CV file must be under 10 MB.");
      return;
    }
    setExtracting(true);
    setError("");
    setFieldErrors({});

    try {
      const currentMode: PhotoMode =
        form.photo_mode || (form.photo_data ? "original" : "none");
      const [parsed, verified] = await Promise.all([
        api.parseCv(file),
        api
          .parseCvVerified(file, {
            photoData: currentMode === "none" ? null : form.photo_data || null,
            photoMode: currentMode,
          })
          .catch(() => null),
      ]);

      if (verified?.profile) {
        setVerifiedProfile(verified.profile);
        setVerifyWarnings(verified.warnings || []);
        if (verified.profile.photo_mode === "original" && verified.profile.photo_url) {
          setOriginalPhotoUrl(verified.profile.photo_url);
        }
      } else {
        setVerifiedProfile(null);
        setVerifyWarnings([]);
      }

      // Prepopulate form based on extracted CV data
      const inferredRole =
        verified?.profile?.headline_role ||
        (parsed as any).target_job_title ||
        (parsed as any).experience_json?.[0]?.title ||
        "";
      const textToScan = `${parsed.experience || ""} ${Array.isArray(parsed.skills) ? parsed.skills.join(" ") : ""}`.toLowerCase();
      const extractedLinkedIn = normalizeLinkedInUrl(parsed.linkedin_url);

      setForm((prev) => {
        let detectedIndustry = prev.target_industry;
        const userEditedRole = (prev.target_job_title || "").trim();
        let detectedRole = userEditedRole || inferredRole;

        if (textToScan.includes("software") || textToScan.includes("developer") || textToScan.includes("python") || textToScan.includes("react") || textToScan.includes("devops") || textToScan.includes("cloud")) {
          if (!detectedIndustry) detectedIndustry = "Technology & Software Engineering";
          if (!detectedRole) detectedRole = "Software Engineer";
        } else if (textToScan.includes("nurse") || textToScan.includes("clinical") || textToScan.includes("hospital") || textToScan.includes("pharmacist") || textToScan.includes("medical")) {
          if (!detectedIndustry) detectedIndustry = "Healthcare & Clinical Services";
          if (!detectedRole) detectedRole = "Registered Nurse";
        } else if (textToScan.includes("accountant") || textToScan.includes("ifrs") || textToScan.includes("audit") || textToScan.includes("finance") || textToScan.includes("vat")) {
          if (!detectedIndustry) detectedIndustry = "Finance, Banking & Accounting";
          if (!detectedRole) detectedRole = "Financial Accountant";
        } else if (textToScan.includes("civil") || textToScan.includes("mechanical") || textToScan.includes("electrical") || textToScan.includes("autocad") || textToScan.includes("bim")) {
          if (!detectedIndustry) detectedIndustry = "Engineering & Construction";
          if (!detectedRole) detectedRole = "Project Engineer";
        } else if (textToScan.includes("sales") || textToScan.includes("marketing") || textToScan.includes("business development") || textToScan.includes("crm")) {
          if (!detectedIndustry) detectedIndustry = "Sales, Marketing & Commercial";
          if (!detectedRole) detectedRole = "Sales & Growth Manager";
        } else if (textToScan.includes("supply chain") || textToScan.includes("logistics") || textToScan.includes("procurement") || textToScan.includes("human resources") || textToScan.includes("recruiter")) {
          if (!detectedIndustry) detectedIndustry = "Operations, Supply Chain & HR";
        } else if (textToScan.includes("chef") || textToScan.includes("culinary") || textToScan.includes("kitchen") || textToScan.includes("barista") || textToScan.includes("hostess") || textToScan.includes("hospitality") || textToScan.includes("hotel")) {
          if (!detectedIndustry) detectedIndustry = "Hospitality, Food & Beverage";
        } else {
          if (!detectedIndustry) detectedIndustry = "GCC Enterprise & Corporate";
        }

        return {
          ...prev,
          first_name: parsed.first_name || prev.first_name,
          last_name: parsed.last_name || prev.last_name,
          current_location: parsed.current_location || prev.current_location,
          phone: parsed.phone || prev.phone,
          linkedin_url: extractedLinkedIn || prev.linkedin_url,
          nationality: parsed.nationality || prev.nationality,
          visa_status: parsed.visa_status || prev.visa_status,
          target_country: parsed.target_country || prev.target_country,
          target_job_title: detectedRole,
          target_industry: detectedIndustry,
          skills_raw: Array.isArray(parsed.skills) ? parsed.skills.join(", ") : parsed.skills || prev.skills_raw,
          experience_raw:
            verified?.profile?.experience?.length
              ? formatVerifiedExperienceText(verified.profile)
              : parsed.experience || prev.experience_raw,
          education_raw: parsed.education || prev.education_raw,
          photo_mode: verified?.profile?.photo_mode || prev.photo_mode || "none",
          photo_data:
            verified?.profile?.photo_mode === "none"
              ? undefined
              : verified?.profile?.photo_url || prev.photo_data,
        };
      });

      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to extract CV contents. Please try another file or choose Build from Scratch.");
    } finally {
      setExtracting(false);
    }
  };

  const handleStartFromScratch = () => {
    setForm({
      first_name: "",
      last_name: "",
      phone: "",
      current_location: "Dubai, UAE",
      linkedin_url: "",
      target_countries: ["uae", "saudi_arabia"],
      target_country: "AE",
      nationality: "",
      visa_status: "transferable_residence",
      notice_period_days: 30,
      is_fresher: false,
      target_job_title: "",
      target_company_type: "MNC / Multinational",
      target_industry: "",
      skills_raw: "",
      experience_raw: "",
      education_raw: "",
    });
    setAcademicProjects("");
    setFieldErrors({});
    setError("");
    setStep(2);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const nextFieldErrors: Record<string, string> = {};

    if (!form.target_job_title?.trim()) {
      nextFieldErrors.target_job_title = "Please enter your target job title (e.g. Software Engineer, Accountant, Nurse, Sales Executive).";
    }
    if (!form.target_industry?.trim()) {
      nextFieldErrors.target_industry = "Please specify your target industry.";
    }
    if (!form.first_name.trim()) {
      nextFieldErrors.first_name = "First name is required.";
    }
    if (!form.last_name.trim()) {
      nextFieldErrors.last_name = "Last name is required.";
    }

    const normalizedLinkedIn = normalizeLinkedInUrl(form.linkedin_url);
    if (normalizedLinkedIn) {
      const lowerLi = normalizedLinkedIn.toLowerCase();
      if (!/linkedin\.com\/in\/[a-z0-9\-_.]+/i.test(lowerLi) || /\/in\/me(?:$|[/?#])/.test(lowerLi)) {
        nextFieldErrors.linkedin_url = "LinkedIn URL must be a public profile link such as linkedin.com/in/your-name.";
      }
    }
    if (!form.is_fresher && !form.experience_raw.trim()) {
      nextFieldErrors.experience_raw = "Please list your work experience or enable Fresh Graduate.";
    }
    if (form.is_fresher && !academicProjects.trim() && !form.experience_raw.trim()) {
      nextFieldErrors.experience_raw = "Please describe your academic projects or work experience.";
    }
    if (!form.education_raw.trim()) {
      nextFieldErrors.education_raw = "Education details are required.";
    }
    if (!form.skills_raw.trim()) {
      nextFieldErrors.skills_raw = "Please list at least one core skill.";
    }

    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      setError(Object.values(nextFieldErrors)[0]);
      return;
    }

    setFieldErrors({});
    setError("");
    setSubmitting(true);

    try {
      const resolvedPhotoMode: PhotoMode =
        verifiedProfile?.photo_mode ||
        form.photo_mode ||
        (form.photo_data ? "uploaded" : "none");
      const resolvedPhotoData =
        resolvedPhotoMode === "none"
          ? undefined
          : verifiedProfile?.photo_url || form.photo_data || undefined;

      const payloadToSend: ProfileIntakePayload = {
        ...form,
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        target_job_title: form.target_job_title?.trim(),
        target_industry: form.target_industry?.trim(),
        linkedin_url: normalizedLinkedIn || undefined,
        portfolio_url: undefined,
        photo_mode: resolvedPhotoMode,
        photo_data: resolvedPhotoData,
        verified_profile: verifiedProfile
          ? {
              ...verifiedProfile,
              full_name: `${form.first_name.trim()} ${form.last_name.trim()}`.trim() || verifiedProfile.full_name,
              headline_role: form.target_job_title?.trim() || verifiedProfile.headline_role,
              phone: form.phone?.trim() || verifiedProfile.phone,
              location: form.current_location?.trim() || verifiedProfile.location,
              skills: form.skills_raw
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean),
              photo_mode: resolvedPhotoMode,
              photo_url: resolvedPhotoData || null,
            }
          : undefined,
        experience_raw: form.is_fresher
          ? `Academic Projects: ${academicProjects}\n${form.experience_raw}`
          : form.experience_raw,
      };

      await api.submitIntake(payloadToSend);
      if (typeof window !== "undefined") {
        sessionStorage.removeItem("flexir_match_handoff");
      }
      const requested =
        typeof window !== "undefined"
          ? safeNextPath(new URLSearchParams(window.location.search).get("next"))
          : null;
      router.replace(requested || "/profile");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not save your profile. Please verify highlighted fields.";
      if (msg.toLowerCase().includes("linkedin")) {
        setFieldErrors({ linkedin_url: msg });
      } else if (msg.toLowerCase().includes("target_job_title")) {
        setFieldErrors({ target_job_title: msg });
      }
      setError(msg);
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col justify-center items-center py-6 sm:py-10 pb-24 sm:pb-12 px-3 sm:px-4 overflow-x-hidden max-w-full">
      <div className="w-full max-w-2xl space-y-6 min-w-0">
        <JourneyStepper currentStep={1} variant="light" />

        {/* Header Branding & Step Indicator */}
        <div className="text-center space-y-2">
          <div className="flex justify-center mb-1">
            <Logo size="md" />
          </div>
          <h1 className="text-3xl font-black text-gray-900 tracking-tight">Career Profile Setup</h1>
          <p className="text-xs text-gray-500">
            Step {step} of 2: {step === 1 ? "Upload your CV or enter details manually" : "Verify your target GCC role & details"}
          </p>

          <div className="w-48 h-1.5 bg-gray-200 rounded-full mx-auto overflow-hidden">
            <div
              className={`h-full bg-blue-600 transition-all duration-500 ${
                step === 1 ? "w-1/2" : "w-full"
              }`}
            />
          </div>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-xs flex justify-between items-center">
            <span>{error}</span>
            <button onClick={() => setError("")} className="font-bold ml-2">✕</button>
          </div>
        )}

        {/* STEP 1: The Choice */}
        {step === 1 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 animate-in fade-in duration-300">
            {/* Upload Card */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragOver(true);
              }}
              onDragLeave={() => setIsDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setIsDragOver(false);
                if (e.dataTransfer.files?.[0]) {
                  handleFileUpload(e.dataTransfer.files[0]);
                }
              }}
              className={`relative bg-white rounded-3xl p-8 border-2 border-dashed transition-all flex flex-col items-center justify-center text-center space-y-4 group cursor-pointer ${
                isDragOver
                  ? "border-blue-600 bg-blue-50/60 ring-4 ring-blue-100 scale-102"
                  : "border-gray-300 hover:border-blue-500 hover:bg-gray-50/50"
              }`}
            >
              <input
                id="onboarding-cv-file"
                name="cv_file"
                aria-label="Upload PDF or Word CV"
                type="file"
                accept=".pdf,.doc,.docx"
                disabled={extracting}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) handleFileUpload(file);
                  e.target.value = "";
                }}
                className="absolute inset-0 opacity-0 cursor-pointer w-full h-full disabled:cursor-wait"
              />

              <div className="w-16 h-16 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center text-3xl group-hover:scale-110 transition-transform">
                {extracting ? "⏳" : "📄"}
              </div>

              <div>
                <h3 className="text-base font-bold text-gray-900">Check My CV &amp; Auto-Fill</h3>
                <p className="text-xs text-gray-500 mt-1">PDF or DOCX format (takes 5 seconds)</p>
              </div>

              {extracting ? (
                <div className="flex items-center gap-2 text-xs font-semibold text-blue-600">
                  <span className="w-3.5 h-3.5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
                  <span>Extracting credentials with AI...</span>
                </div>
              ) : (
                <span className="text-[11px] font-bold text-blue-600 bg-blue-50 px-3 py-1 rounded-full border border-blue-100">
                  Drop file here or browse
                </span>
              )}
            </div>

            {/* Build from Scratch Card */}
            <button
              type="button"
              onClick={handleStartFromScratch}
              className="bg-white rounded-3xl p-8 border-2 border-gray-200 hover:border-blue-500 hover:shadow-xl transition-all flex flex-col items-center justify-center text-center space-y-4 group cursor-pointer hover:scale-105 active:scale-95"
            >
              <div className="w-16 h-16 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center text-3xl group-hover:scale-110 transition-transform">
                ✍️
              </div>
              <div>
                <h3 className="text-base font-bold text-gray-900">Build from Scratch</h3>
                <p className="text-xs text-gray-500 mt-1">Fill in targeted GCC questions step-by-step</p>
              </div>
              <span className="text-[11px] font-bold text-gray-700 bg-gray-100 px-3 py-1 rounded-full">
                Guided Wizard →
              </span>
            </button>
          </div>
        )}

        {/* STEP 2: The Form */}
        {step === 2 && (
          <form
            onSubmit={handleSubmit}
            className="bg-white rounded-3xl p-8 shadow-xl border border-gray-100 space-y-6 animate-in slide-in-from-right-8 duration-300"
          >
            {/* Verify Extracted Details Stage (when CV parsed) */}
            {verifiedProfile && (
              <VerifyExtractedDetailsPanel
                profile={verifiedProfile}
                warnings={verifyWarnings}
                originalPhotoUrl={originalPhotoUrl}
                allowOriginalPhoto={Boolean(originalPhotoUrl)}
                onChange={handleVerifiedProfileChange}
              />
            )}

            {/* Target Career Pivot (Highlighted) */}
            <div className="bg-gradient-to-r from-blue-50 to-indigo-50 border border-blue-200 rounded-2xl p-5 space-y-3 shadow-2xs">
              <div className="flex items-center gap-2">
                <span className="text-xl">🎯</span>
                <div>
                  <h3 className="text-xs font-bold text-blue-950 uppercase tracking-wide">
                    Target Career Pivot & Role Positioning
                  </h3>
                  <p className="text-[11px] text-blue-700">
                    Choose the role and GCC country you want to apply for so we can match live vacancies and calculate your match score accurately.
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
                <div>
                  <label htmlFor="onb-target-role" className="block text-xs font-semibold text-gray-800 mb-1">Target Job Title *</label>
                  <input
                    id="onb-target-role"
                    name="target_job_title"
                    type="text"
                    value={form.target_job_title || ""}
                    onChange={(e) => updateField("target_job_title", e.target.value)}
                    placeholder="e.g. Software Engineer, Accountant, Nurse, Sales Executive"
                    className={`w-full px-3.5 py-2.5 bg-white border rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none font-medium text-gray-900 ${
                      fieldErrors.target_job_title ? "border-red-400" : "border-blue-200"
                    }`}
                  />
                  {fieldErrors.target_job_title && (
                    <p className="text-[11px] text-red-600 mt-1">{fieldErrors.target_job_title}</p>
                  )}
                </div>

                <div>
                  <label htmlFor="onb-target-industry" className="block text-xs font-semibold text-gray-800 mb-1">Target Industry *</label>
                  <input
                    id="onb-target-industry"
                    name="target_industry"
                    type="text"
                    required
                    value={form.target_industry || ""}
                    onChange={(e) => updateField("target_industry", e.target.value)}
                    placeholder="e.g. Technology, Finance, Healthcare, Engineering"
                    className={`w-full px-3.5 py-2.5 bg-white border rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none font-medium text-gray-900 ${
                      fieldErrors.target_industry ? "border-red-400" : "border-blue-200"
                    }`}
                  />
                  {fieldErrors.target_industry && (
                    <p className="text-[11px] text-red-600 mt-1">{fieldErrors.target_industry}</p>
                  )}
                </div>

                <div>
                  <label htmlFor="onb-company-type" className="block text-xs font-semibold text-gray-800 mb-1">Target Company Type</label>
                  <select
                    id="onb-company-type"
                    name="target_company_type"
                    value={form.target_company_type || "MNC / Multinational"}
                    onChange={(e) => updateField("target_company_type", e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-white border border-blue-200 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none font-medium text-gray-900"
                  >
                    <option value="MNC / Multinational">MNC / Multinational</option>
                    <option value="Government / Semi-Government">Government / Semi-Government</option>
                    <option value="Large Enterprise / Conglomerate">Large Enterprise / Conglomerate</option>
                    <option value="Tech Startup / Scaleup">Tech Startup / Scaleup</option>
                    <option value="SME / Private Mid-Market">SME / Private Mid-Market</option>
                    <option value="Boutique Agency / Consultancy">Boutique Agency / Consultancy</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
              </div>
            </div>

            <section className="rounded-2xl border border-gray-200 bg-gray-50 p-4">
              <div className="flex flex-wrap items-center gap-4">
                <div className="h-14 w-14 overflow-hidden rounded-full border border-gray-200 bg-white flex items-center justify-center text-lg font-bold text-gray-400">
                  {form.photo_data ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={form.photo_data} alt="Profile photo preview" className="h-full w-full object-cover" />
                  ) : (
                    "＋"
                  )}
                </div>
                <div className="flex-1">
                  <p className="text-xs font-semibold text-gray-800">Optional profile photo</p>
                  <p className="mt-1 text-[11px] text-gray-500">Shown on your private career profile. Image only, up to 2 MB.</p>
                </div>
                <input
                  id="onb-photo-input"
                  name="photo_file"
                  aria-label="Upload optional profile photo"
                  ref={photoInputRef}
                  type="file"
                  accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                  className="hidden"
                  onChange={(event) => {
                    handlePhotoUpload(event.target.files?.[0]);
                    event.target.value = "";
                  }}
                />
                <button
                  type="button"
                  onClick={() => photoInputRef.current?.click()}
                  className="rounded-xl border border-gray-300 bg-white px-3 py-2 text-xs font-semibold text-gray-700 hover:bg-gray-100"
                >
                  {form.photo_data ? "Change photo" : "Add photo"}
                </button>
              </div>
            </section>

            {/* Identity & Location */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="onb-first-name" className="block text-xs font-semibold text-gray-700 mb-1">First Name *</label>
                <input
                  id="onb-first-name"
                  name="first_name"
                  type="text"
                  value={form.first_name}
                  onChange={(e) => updateField("first_name", e.target.value)}
                  required
                  placeholder="e.g. Tariq"
                  className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>

              <div>
                <label htmlFor="onb-last-name" className="block text-xs font-semibold text-gray-700 mb-1">Last Name *</label>
                <input
                  id="onb-last-name"
                  name="last_name"
                  type="text"
                  value={form.last_name}
                  onChange={(e) => updateField("last_name", e.target.value)}
                  required
                  placeholder="e.g. Al-Mansoor"
                  className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label htmlFor="onb-phone" className="block text-xs font-semibold text-gray-700 mb-1">Phone Number</label>
                <input
                  id="onb-phone"
                  name="phone"
                  type="tel"
                  value={form.phone || ""}
                  onChange={(e) => updateField("phone", e.target.value)}
                  placeholder="+971 50 123 4567"
                  className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>

              <div>
                <label htmlFor="onb-location" className="block text-xs font-semibold text-gray-700 mb-1">Current Location</label>
                <input
                  id="onb-location"
                  name="current_location"
                  type="text"
                  value={form.current_location || ""}
                  onChange={(e) => updateField("current_location", e.target.value)}
                  placeholder="e.g. Dubai, UAE / Riyadh, KSA"
                  className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>

              <div>
                <label htmlFor="onb-notice-days" className="block text-xs font-semibold text-gray-700 mb-1">Notice Period (Days)</label>
                <input
                  id="onb-notice-days"
                  name="notice_period_days"
                  type="number"
                  min={0}
                  max={180}
                  value={form.notice_period_days ?? 30}
                  onChange={(e) => updateField("notice_period_days", Math.max(0, Number(e.target.value) || 0))}
                  className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>
            </div>

            {/* LinkedIn Profile URL (Auto-extracted & normalized) */}
            <div>
              <label htmlFor="onb-linkedin" className="block text-xs font-semibold text-gray-700 mb-1">
                LinkedIn Profile URL <span className="text-gray-400 font-normal">(optional)</span>
              </label>
              <input
                id="onb-linkedin"
                name="linkedin_url"
                type="text"
                value={form.linkedin_url || ""}
                onChange={(e) => updateField("linkedin_url", e.target.value)}
                onBlur={(e) => {
                  const norm = normalizeLinkedInUrl(e.target.value);
                  if (norm !== e.target.value) {
                    updateField("linkedin_url", norm);
                  }
                }}
                placeholder="linkedin.com/in/your-name"
                className={`w-full px-3.5 py-2.5 border rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none ${
                  fieldErrors.linkedin_url ? "border-red-400" : "border-gray-300"
                }`}
              />
              {fieldErrors.linkedin_url && (
                <p className="text-[11px] text-red-600 mt-1">{fieldErrors.linkedin_url}</p>
              )}
            </div>

            {/* Primary GCC Country, Nationality & Visa Status (Expat Filtering & Feasibility) */}
            <div className="bg-blue-50/70 p-4 rounded-2xl border border-blue-100 space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label htmlFor="onb-target-country" className="block text-xs font-semibold text-gray-700 mb-1">
                    Primary Target GCC Country
                  </label>
                  <select
                    id="onb-target-country"
                    name="target_country"
                    value={form.target_country || "AE"}
                    onChange={(e) => updateField("target_country", e.target.value)}
                    className="w-full px-3 py-2.5 border border-gray-300 bg-white rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                  >
                    {TARGET_COUNTRY_CODES.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="onb-nationality" className="block text-xs font-semibold text-gray-700 mb-1">
                    Nationality <span className="text-gray-400 font-normal">(for expat filtering)</span>
                  </label>
                  <input
                    id="onb-nationality"
                    name="nationality"
                    type="text"
                    value={form.nationality || ""}
                    onChange={(e) => updateField("nationality", e.target.value)}
                    placeholder="e.g. Indian, Egyptian, British, Emirati"
                    className="w-full px-3 py-2.5 border border-gray-300 bg-white rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                  />
                </div>

                <div>
                  <label htmlFor="onb-visa-status" className="block text-xs font-semibold text-gray-700 mb-1">
                    Current Visa Status
                  </label>
                  <select
                    id="onb-visa-status"
                    name="visa_status"
                    value={form.visa_status || "transferable_residence"}
                    onChange={(e) => updateField("visa_status", e.target.value)}
                    className="w-full px-3 py-2.5 border border-gray-300 bg-white rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                  >
                    {VISA_STATUS_OPTIONS.map((v) => (
                      <option key={v.value} value={v.value}>
                        {v.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <p className="text-[11px] text-blue-800">
                Used to automatically filter restricted Emiratisation / Saudization roles and show realistic visa sponsorship guidance on every vacancy.
              </p>
            </div>

            {/* Target GCC Countries Multi-Select */}
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-2">
                Target GCC Countries (Select all that apply)
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {GCC_COUNTRIES.map((country) => {
                  const isChecked = form.target_countries?.includes(country.id);
                  return (
                    <button
                      key={country.id}
                      type="button"
                      onClick={() => toggleCountry(country.id)}
                      className={`py-2 px-3 rounded-xl border text-xs font-medium transition-all text-left flex items-center justify-between ${
                        isChecked
                          ? "bg-blue-50 border-blue-600 text-blue-700 font-bold"
                          : "bg-white border-gray-200 text-gray-600 hover:border-gray-300"
                      }`}
                    >
                      <span>{country.label}</span>
                      <span>{isChecked ? "✓" : "+"}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Fresh Graduate Toggle */}
            <div className="bg-gray-50 p-4 rounded-2xl border border-gray-200 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-bold text-gray-900 block">I am a fresh graduate</span>
                  <span className="text-[11px] text-gray-500">Enable this if you have under 1 year of formal experience</span>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={Boolean(form.is_fresher)}
                  aria-label="I am a fresh graduate"
                  onClick={() => updateField("is_fresher", !form.is_fresher)}
                  className={`w-12 h-6 flex items-center rounded-full p-1 cursor-pointer transition-colors ${
                    form.is_fresher ? "bg-blue-600 justify-end" : "bg-gray-300 justify-start"
                  }`}
                >
                  <div className="bg-white w-4 h-4 rounded-full shadow-md transform transition-transform" />
                </button>
              </div>

              {/* Slide-down Academic Projects textarea */}
              {form.is_fresher && (
                <div className="pt-2 border-t border-gray-200 animate-in fade-in slide-in-from-top-2 duration-200">
                  <label htmlFor="onb-academic-projects" className="block text-xs font-semibold text-gray-700 mb-1">
                    Academic Projects &amp; Capstone Work
                  </label>
                  <textarea
                    id="onb-academic-projects"
                    name="academic_projects"
                    ref={projRef}
                    rows={3}
                    value={academicProjects}
                    onChange={(e) => {
                      setAcademicProjects(e.target.value);
                      handleTextareaInput(projRef);
                    }}
                    placeholder="Describe university capstone projects, lab simulations, thesis research, or student leadership..."
                    className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none resize-none font-sans"
                  />
                </div>
              )}
            </div>

            {/* Experience, Education, Skills Textareas (Auto-expanding) */}
            <div>
              <label htmlFor="onb-experience" className="block text-xs font-semibold text-gray-700 mb-1">Professional Experience</label>
              <textarea
                id="onb-experience"
                name="experience_raw"
                ref={expRef}
                rows={3}
                value={form.experience_raw}
                onChange={(e) => {
                  updateField("experience_raw", e.target.value);
                  handleTextareaInput(expRef);
                }}
                required={!form.is_fresher}
                placeholder="Paste past job titles, companies, years, and key accomplishments..."
                className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none resize-none font-sans"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="onb-education" className="block text-xs font-semibold text-gray-700 mb-1">Education &amp; Degrees</label>
                <textarea
                  id="onb-education"
                  name="education_raw"
                  ref={eduRef}
                  rows={2}
                  value={form.education_raw}
                  onChange={(e) => {
                    updateField("education_raw", e.target.value);
                    handleTextareaInput(eduRef);
                  }}
                  required
                  placeholder="Degree, Major, Institution, Graduation Year"
                  className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none resize-none font-sans"
                />
              </div>

              <div>
                <label htmlFor="onb-skills" className="block text-xs font-semibold text-gray-700 mb-1">Skills &amp; Core Proficiencies</label>
                <textarea
                  id="onb-skills"
                  name="skills_raw"
                  ref={skillsRef}
                  rows={2}
                  value={form.skills_raw}
                  onChange={(e) => {
                    updateField("skills_raw", e.target.value);
                    handleTextareaInput(skillsRef);
                  }}
                  required
                  placeholder="e.g. Python, SQL, Salesforce, B2B Negotiation, Arabic, English"
                  className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none resize-none font-sans"
                />
              </div>
            </div>

            {/* Navigation & Submit Buttons */}
            <div className="flex items-center justify-between pt-4 border-t border-gray-100">
              <button
                type="button"
                onClick={() => setStep(1)}
                className="px-5 py-2.5 border border-gray-300 text-gray-700 rounded-xl text-xs font-bold hover:bg-gray-50 hover:scale-105 active:scale-95 transition-all"
              >
                ← Back
              </button>

              <button
                type="submit"
                disabled={submitting}
                className="px-6 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-2 cursor-pointer"
              >
                {submitting ? (
                  <>
                    <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>AI is structuring your profile... 🧠</span>
                  </>
                ) : (
                  <span>Complete Profile & Claim Free Credit →</span>
                )}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
