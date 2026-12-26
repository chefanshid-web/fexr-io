// frontend/src/app/profile/edit/page.tsx
"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, PhotoMode, ProfileResponse, ProfileUpdate, WorkHistoryItem, EducationHistoryItem } from "@/lib/api";
import Logo from "@/components/Logo";

const VISA_STATUS_OPTIONS = [
  { value: "transferable_residence", label: "Transferable UAE/GCC Residence Visa" },
  { value: "inside_uae_visit", label: "Inside UAE - Visit Visa (Immediate Joiner)" },
  { value: "outside_gcc_needs_sponsorship", label: "Outside GCC - Needs Visa Sponsorship" },
  { value: "golden_visa", label: "UAE Golden Visa" },
  { value: "freelance_visa", label: "Freelance Visa / Self-Sponsored" },
];

const AVAILABILITY_OPTIONS = [
  { value: "immediate", label: "Immediate Joiner" },
  { value: "15_days", label: "15 Days Notice" },
  { value: "30_days", label: "30 Days Notice" },
  { value: "60_days", label: "60+ Days Notice" },
  { value: "negotiable", label: "Negotiable" },
];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const formatDate = (value?: string | null): string => {
  if (!value) return "";
  const match = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(value);
  if (!match) return value;
  const monthIdx = parseInt(match[2], 10) - 1;
  const monthLabel = MONTHS[monthIdx] ?? match[2];
  return `${monthLabel} ${match[1]}`;
};

const fileToBase64 = (file: File): Promise<string> =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });

const emptyRole = (): WorkHistoryItem => ({
  job_title: "",
  company: "",
  city: "",
  start_date: "",
  end_date: "",
  is_current: false,
  highlights: [],
});

const emptyEducation = (): EducationHistoryItem => ({
  degree: "",
  institution: "",
  year: "",
  field_of_study: "",
});

/** Drop undefined/null keys so PATCH only touches fields the user edited. */
const cleanPayload = (input: ProfileUpdate): ProfileUpdate => {
  const out: Record<string, unknown> = {};
  Object.entries(input).forEach(([key, value]) => {
    if (value !== undefined && value !== null) out[key] = value;
  });
  return out as ProfileUpdate;
};

const toWorkItem = (raw: Record<string, unknown>): WorkHistoryItem => ({
  id: raw.id ? String(raw.id) : undefined,
  job_title: String(raw.job_title ?? raw.title ?? ""),
  company: String(raw.company ?? ""),
  city: raw.city ? String(raw.city) : "",
  start_date: String(raw.start_date ?? raw.duration ?? ""),
  end_date: raw.end_date ? String(raw.end_date) : "",
  is_current: Boolean(raw.is_current),
  highlights: Array.isArray(raw.highlights) ? raw.highlights.map(String) : [],
});

const toEducationItem = (raw: Record<string, unknown>): EducationHistoryItem => ({
  id: raw.id ? String(raw.id) : undefined,
  degree: String(raw.degree ?? ""),
  institution: String(raw.institution ?? ""),
  year: raw.year ? String(raw.year) : "",
  field_of_study: raw.field_of_study ? String(raw.field_of_study) : "",
});

export default function ProfilePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [activeTab, setActiveTab] = useState<"overview" | "experience" | "education" | "skills">("overview");
  const [showAddRoleModal, setShowAddRoleModal] = useState(false);
  const [editingRoleId, setEditingRoleId] = useState<string | null>(null);
  const [showAddEducationModal, setShowAddEducationModal] = useState(false);
  const [editingEduId, setEditingEduId] = useState<string | null>(null);
  const [editingEduIdx, setEditingEduIdx] = useState<number | null>(null);
  const [modalError, setModalError] = useState("");
  const [showPhotoUploader, setShowPhotoUploader] = useState(false);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [photoMode, setPhotoMode] = useState<PhotoMode>("none");

  const [formData, setFormData] = useState<ProfileUpdate>({
    headline: "",
    current_location: "",
    visa_status: "transferable_residence",
    availability: "immediate",
    linkedin_url: "",
    target_job_title: "",
    skills: [],
    photo_mode: undefined,
    photo_data: undefined,
  });

  const [roleForm, setRoleForm] = useState<WorkHistoryItem>(emptyRole());
  const [eduForm, setEduForm] = useState<EducationHistoryItem>(emptyEducation());
  const [newSkill, setNewSkill] = useState("");

  const workHistory = useMemo<WorkHistoryItem[]>(
    () => (profile?.work_history ?? []).map((raw) => toWorkItem(raw)),
    [profile]
  );
  const educationHistory = useMemo<EducationHistoryItem[]>(
    () => (profile?.education_history ?? []).map((raw) => toEducationItem(raw)),
    [profile]
  );

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }
    loadProfile();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  const applyProfile = (data: ProfileResponse) => {
    setProfile(data);
    setFormData({
      headline: data.headline || "",
      current_location: data.current_location || "",
      visa_status: data.visa_status || "transferable_residence",
      availability: data.availability || "immediate",
      linkedin_url: data.linkedin_url || "",
      target_job_title: data.target_job_title || "",
      skills: data.skills || [],
    });
    const resolvedMode: PhotoMode =
      data.photo_mode || (data.photo_data ? "original" : "none");
    setPhotoMode(resolvedMode);
    setPhotoPreview(resolvedMode === "none" ? null : data.photo_data || null);
  };

  const loadProfile = async () => {
    try {
      const data = await api.getCareerProfile();
      applyProfile(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load profile");
    } finally {
      setLoading(false);
    }
  };

  const flashSuccess = (message: string) => {
    setSuccess(message);
    setTimeout(() => setSuccess(""), 3000);
  };

  const handleSaveProfile = async () => {
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const updated = await api.updateProfile(cleanPayload(formData));
      applyProfile(updated);
      flashSuccess("Profile saved successfully!");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  const handlePhotoUpload = async (file: File) => {
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("Please choose a JPG, PNG, or WebP photo.");
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setError("Profile photo must be under 2 MB.");
      return;
    }
    setSaving(true);
    setError("");
    const prevPreview = photoPreview;
    try {
      const base64 = await fileToBase64(file);
      const updated = await api.updateProfile({ photo_mode: "uploaded", photo_data: base64 });
      setPhotoMode("uploaded");
      setPhotoPreview(base64);
      setShowPhotoUploader(false);
      applyProfile(updated);
      flashSuccess("Photo updated!");
    } catch (err) {
      setPhotoPreview(prevPreview);
      setError(err instanceof Error ? err.message : "Failed to upload photo");
    } finally {
      setSaving(false);
    }
  };

  const handleClearPhoto = async () => {
    setSaving(true);
    setError("");
    try {
      const updated = await api.updateProfile({ photo_mode: "none", photo_data: "" });
      setPhotoMode("none");
      setPhotoPreview(null);
      setShowPhotoUploader(false);
      applyProfile(updated);
      flashSuccess("Cover Letter photo disabled (mode: none).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update photo mode");
    } finally {
      setSaving(false);
    }
  };

  // ----------------------------- Work history -----------------------------

  const openAddRole = () => {
    setEditingRoleId(null);
    setModalError("");
    setRoleForm(emptyRole());
    setShowAddRoleModal(true);
  };

  const handleEditRole = (role: WorkHistoryItem) => {
    setEditingRoleId(role.id ?? null);
    setModalError("");
    setRoleForm({ ...role, highlights: [...(role.highlights ?? [])] });
    setShowAddRoleModal(true);
  };

  const handleDeleteRole = async (id: string, fallbackIdx?: number) => {
    if (!profile) return;
    setSaving(true);
    setError("");
    try {
      const next = workHistory.filter((role, idx) =>
        role.id ? role.id !== id : idx !== fallbackIdx
      );
      const updated = await api.updateProfile({ work_history: next });
      setProfile(updated);
      flashSuccess("Role removed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove role");
    } finally {
      setSaving(false);
    }
  };

  const saveRole = async () => {
    if (!roleForm.job_title.trim() || !roleForm.company.trim() || !roleForm.start_date) {
      setModalError("Job title, company and start date are required.");
      return;
    }
    setModalError("");
    setSaving(true);
    setError("");
    try {
      const next: WorkHistoryItem[] = [...workHistory];
      const payload: WorkHistoryItem = {
        ...roleForm,
        job_title: roleForm.job_title.trim(),
        company: roleForm.company.trim(),
        city: roleForm.city?.trim() || "",
        end_date: roleForm.is_current ? "" : roleForm.end_date || "",
        highlights: (roleForm.highlights ?? []).map((h) => h.trim()).filter(Boolean),
      };
      if (editingRoleId) {
        const idx = next.findIndex((role) => role.id === editingRoleId);
        if (idx >= 0) next[idx] = { ...payload, id: editingRoleId };
        else next.push({ ...payload, id: editingRoleId });
      } else {
        next.push({ ...payload, id: undefined });
      }
      const updated = await api.updateProfile({ work_history: next });
      setProfile(updated);
      setShowAddRoleModal(false);
      setEditingRoleId(null);
      setRoleForm(emptyRole());
      flashSuccess("Work history saved!");
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Failed to save work history");
    } finally {
      setSaving(false);
    }
  };

  // ------------------------------ Education -------------------------------

  const openAddEducation = () => {
    setEditingEduId(null);
    setEditingEduIdx(null);
    setModalError("");
    setEduForm(emptyEducation());
    setShowAddEducationModal(true);
  };

  const handleEditEducation = (item: EducationHistoryItem, idx?: number) => {
    setEditingEduId(item.id ?? null);
    setEditingEduIdx(typeof idx === "number" ? idx : null);
    setModalError("");
    setEduForm({ ...item });
    setShowAddEducationModal(true);
  };

  const handleDeleteEducation = async (id: string, fallbackIdx?: number) => {
    if (!profile) return;
    setSaving(true);
    setError("");
    try {
      const next = educationHistory.filter((item, idx) =>
        item.id ? item.id !== id : idx !== fallbackIdx
      );
      const updated = await api.updateProfile({ education_history: next });
      setProfile(updated);
      flashSuccess("Education entry removed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove education entry");
    } finally {
      setSaving(false);
    }
  };

  const saveEducation = async () => {
    if (!eduForm.degree.trim() || !eduForm.institution.trim()) {
      setModalError("Degree and institution are required.");
      return;
    }
    setModalError("");
    setSaving(true);
    setError("");
    try {
      const next: EducationHistoryItem[] = [...educationHistory];
      const payload: EducationHistoryItem = {
        ...eduForm,
        degree: eduForm.degree.trim(),
        institution: eduForm.institution.trim(),
      };
      if (editingEduId) {
        const idx = next.findIndex((item) => item.id === editingEduId);
        if (idx >= 0) next[idx] = { ...payload, id: editingEduId };
        else next.push({ ...payload, id: editingEduId });
      } else if (editingEduIdx !== null && editingEduIdx >= 0 && editingEduIdx < next.length) {
        next[editingEduIdx] = { ...payload, id: next[editingEduIdx].id };
      } else {
        next.push({ ...payload, id: undefined });
      }
      const updated = await api.updateProfile({ education_history: next });
      setProfile(updated);
      setShowAddEducationModal(false);
      setEditingEduId(null);
      setEditingEduIdx(null);
      setEduForm(emptyEducation());
      flashSuccess("Education saved!");
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Failed to save education");
    } finally {
      setSaving(false);
    }
  };

  // --------------------------------- Skills --------------------------------

  const saveSkills = async (skills: string[]) => {
    setSaving(true);
    setError("");
    try {
      const updated = await api.updateProfile({ skills });
      setProfile(updated);
      setFormData((prev) => ({ ...prev, skills }));
      flashSuccess("Skills updated!");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update skills");
    } finally {
      setSaving(false);
    }
  };

  const addSkill = async () => {
    const skill = newSkill.trim();
    if (!skill) return;
    const current = profile?.skills ?? [];
    if (current.some((s) => s.toLowerCase() === skill.toLowerCase())) {
      setNewSkill("");
      return;
    }
    setNewSkill("");
    await saveSkills([...current, skill]);
  };

  const removeSkill = async (skill: string) => {
    const current = profile?.skills ?? [];
    await saveSkills(current.filter((s) => s !== skill));
  };

  // ------------------------------ Public card ------------------------------

  const togglePublicCard = async () => {
    setSaving(true);
    setError("");
    try {
      const updated = await api.togglePublicProfile();
      setProfile(updated);
      flashSuccess(updated.is_public_card ? "Public card enabled." : "Public card disabled.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update public card");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="w-10 h-10 border-4 border-emerald-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-sm text-gray-500">Loading your career vault...</p>
        </div>
      </div>
    );
  }

  const completion = Math.min(100, Math.max(0, profile?.completion_percentage ?? 0));
  const tabItems: Array<{ key: typeof activeTab; label: string; icon: string }> = [
    { key: "overview", label: "Overview", icon: "👤" },
    { key: "experience", label: "Experience", icon: "💼" },
    { key: "education", label: "Education", icon: "🎓" },
    { key: "skills", label: "Skills", icon: "⚡" },
  ];

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b border-gray-100">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between">
          <Link href="/dashboard" className="flex items-center">
            <Logo size="md" />
          </Link>
          <Link
            href="/profile"
            className="text-xs font-bold text-gray-600 hover:text-emerald-600 transition-colors"
          >
            ← Back to my profile
          </Link>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black text-gray-900">Lifelong Career Profile</h1>
            <p className="text-sm text-gray-500 mt-1">
              Your permanent career vault — reused across every application, tailored per role.
            </p>
          </div>
          <div className="w-full sm:w-56">
            <div className="flex items-center justify-between text-[11px] font-bold text-gray-500 mb-1">
              <span>Profile completion</span>
              <span className="text-emerald-600">{completion}%</span>
            </div>
            <div className="h-2 w-full bg-gray-200 rounded-full overflow-hidden">
              <div
                className="h-full bg-emerald-500 rounded-full transition-all"
                style={{ width: `${completion}%` }}
              />
            </div>
          </div>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-xl px-4 py-3">
            {error}
          </div>
        )}
        {success && (
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 text-sm rounded-xl px-4 py-3">
            {success}
          </div>
        )}

        <div className="bg-white rounded-2xl border border-gray-100 p-1.5 flex gap-1 overflow-x-auto">
          {tabItems.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`flex-1 min-w-[110px] px-4 py-2.5 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
                activeTab === tab.key
                  ? "bg-emerald-600 text-white shadow-sm"
                  : "text-gray-600 hover:bg-gray-50"
              }`}
            >
              <span className="mr-1.5">{tab.icon}</span>
              {tab.label}
            </button>
          ))}
        </div>

        <div className="bg-white rounded-2xl border border-gray-100 p-5 sm:p-6">
          {activeTab === "overview" && (
            <div className="space-y-5">
              <div className="flex items-center gap-4">
                <div className="relative">
                  {photoPreview ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={photoPreview}
                      alt="Profile photo"
                      className="w-20 h-20 rounded-full object-cover border-2 border-emerald-100"
                    />
                  ) : (
                    <div className="w-20 h-20 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center text-2xl font-black">
                      {(profile?.first_name?.[0] || "F").toUpperCase()}
                    </div>
                  )}
                  <button
                    onClick={() => setShowPhotoUploader((v) => !v)}
                    className="absolute -bottom-1 -right-1 w-7 h-7 rounded-full bg-emerald-600 text-white text-xs flex items-center justify-center shadow"
                    aria-label="Change photo"
                  >
                    ✎
                  </button>
                </div>
                <div>
                  <p className="font-bold text-gray-900">
                    {[profile?.first_name, profile?.last_name].filter(Boolean).join(" ") || "Your name"}
                  </p>
                  <p className="text-xs text-gray-500">{formData.headline || "Add a headline to stand out"}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px]">
                    <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-0.5 font-semibold text-gray-700">
                      Cover Letter Photo: {photoMode}
                    </span>
                    {photoMode !== "none" && (
                      <button
                        type="button"
                        onClick={handleClearPhoto}
                        disabled={saving}
                        className="text-red-600 hover:underline font-semibold disabled:opacity-50"
                      >
                        Set to None (No Photo)
                      </button>
                    )}
                  </div>
                </div>
              </div>

              {showPhotoUploader && (
                <div className="border border-dashed border-gray-300 rounded-xl p-4 text-center">
                  <input
                    type="file"
                    accept="image/*"
                    className="text-xs"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) handlePhotoUpload(file);
                    }}
                  />
                  <p className="text-[11px] text-gray-400 mt-1">JPG or PNG, square crop recommended.</p>
                </div>
              )}

              <div className="grid sm:grid-cols-2 gap-4">
                <div className="sm:col-span-2">
                  <label className="text-xs font-bold text-gray-700">Headline</label>
                  <input
                    value={formData.headline ?? ""}
                    onChange={(e) => setFormData((prev) => ({ ...prev, headline: e.target.value }))}
                    placeholder="e.g. Senior Finance Manager | FP&A, IFRS, Power BI"
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-gray-700">Current location</label>
                  <input
                    value={formData.current_location ?? ""}
                    onChange={(e) => setFormData((prev) => ({ ...prev, current_location: e.target.value }))}
                    placeholder="Dubai, UAE"
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-gray-700">Target job title</label>
                  <input
                    value={formData.target_job_title ?? ""}
                    onChange={(e) => setFormData((prev) => ({ ...prev, target_job_title: e.target.value }))}
                    placeholder="Finance Manager"
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-gray-700">Visa status</label>
                  <select
                    value={formData.visa_status ?? "transferable_residence"}
                    onChange={(e) => setFormData((prev) => ({ ...prev, visa_status: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  >
                    {VISA_STATUS_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-xs font-bold text-gray-700">Availability</label>
                  <select
                    value={formData.availability ?? "immediate"}
                    onChange={(e) => setFormData((prev) => ({ ...prev, availability: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  >
                    {AVAILABILITY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="text-xs font-bold text-gray-700">LinkedIn URL</label>
                  <input
                    value={formData.linkedin_url ?? ""}
                    onChange={(e) => setFormData((prev) => ({ ...prev, linkedin_url: e.target.value }))}
                    placeholder="linkedin.com/in/your-profile"
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-2 border-t border-gray-100">
                <div className="text-xs text-gray-500">
                  Public candidate card:{" "}
                  <span className={profile?.is_public_card ? "text-emerald-600 font-bold" : "font-bold"}>
                    {profile?.is_public_card ? "Enabled" : "Disabled"}
                  </span>
                  {profile?.is_public_card && profile?.public_slug && (
                    <span className="ml-2 font-mono text-[11px] text-gray-400">{profile.public_slug}</span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={togglePublicCard}
                    disabled={saving}
                    className="px-4 py-2 rounded-xl border border-gray-200 text-xs font-bold text-gray-700 hover:bg-gray-50 disabled:opacity-50"
                  >
                    {profile?.is_public_card ? "Disable public card" : "Enable public card"}
                  </button>
                  <button
                    onClick={handleSaveProfile}
                    disabled={saving}
                    className="px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm disabled:opacity-50"
                  >
                    {saving ? "Saving..." : "Save changes"}
                  </button>
                </div>
              </div>
            </div>
          )}

          {activeTab === "experience" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-gray-900">Work Experience Timeline</h3>
                <button
                  onClick={openAddRole}
                  className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-2xs transition-all flex items-center gap-1.5"
                >
                  <span>+</span> Add New Role
                </button>
              </div>

              {workHistory.length === 0 ? (
                <div className="bg-white rounded-2xl border border-gray-100 p-12 text-center">
                  <div className="w-16 h-16 mx-auto mb-4 bg-gray-100 rounded-full flex items-center justify-center text-3xl">💼</div>
                  <h4 className="text-lg font-bold text-gray-900 mb-1">No work experience yet</h4>
                  <p className="text-gray-500 text-sm mb-4">Add your first role to start building your lifelong career timeline</p>
                  <button
                    onClick={openAddRole}
                    className="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-2xs transition-all"
                  >
                    + Add Your First Role
                  </button>
                </div>
              ) : (
                <div className="space-y-3">
                  {workHistory.map((role, idx) => (
                    <div key={role.id || idx} className="bg-white rounded-2xl border border-gray-100 p-5 shadow-sm relative group">
                      <div className="flex flex-col sm:flex-row sm:items-start gap-4">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-start gap-2">
                            <div className={`w-2.5 h-2.5 rounded-full mt-1.5 flex-shrink-0 ${role.is_current ? "bg-emerald-500" : "bg-gray-300"}`} />
                            <div>
                              <h4 className="font-bold text-gray-900 text-sm">{role.job_title}</h4>
                              <p className="text-xs text-gray-500">{role.company}</p>
                            </div>
                          </div>
                          {role.city && <p className="text-xs text-gray-400 mt-1 flex items-center gap-1">📍 {role.city}</p>}
                          <div className="flex items-center gap-2 mt-1 text-[11px] text-gray-500">
                            <span>{role.start_date ? formatDate(role.start_date) : "Date?"}</span>
                            <span>–</span>
                            <span>{role.is_current ? "Present" : (role.end_date ? formatDate(role.end_date) : "Date?")}</span>
                            {role.is_current && (
                              <span className="px-2 py-0.5 bg-emerald-50 text-emerald-700 rounded-full text-[10px] font-bold">Currently Working Here</span>
                            )}
                          </div>
                          {role.highlights && role.highlights.length > 0 && (
                            <ul className="mt-3 space-y-1">
                              {role.highlights.slice(0, 3).map((h, hi) => (
                                <li key={hi} className="text-xs text-gray-600 flex items-start gap-1.5 pl-1">
                                  <span className="text-emerald-500 mt-0.5">•</span>
                                  <span>{h}</span>
                                </li>
                              ))}
                              {role.highlights.length > 3 && (
                                <li className="text-xs text-gray-400 pl-4">+ {role.highlights.length - 3} more highlights</li>
                              )}
                            </ul>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5 sm:opacity-0 sm:group-hover:opacity-100 sm:focus-within:opacity-100 transition-opacity">
                          <button
                            type="button"
                            onClick={() => handleEditRole(role)}
                            className="px-3 py-1.5 bg-gray-50 hover:bg-blue-50 text-blue-600 hover:text-blue-700 border border-gray-200 rounded-lg text-[11px] font-medium transition-colors"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            disabled={saving}
                            onClick={() => handleDeleteRole(role.id || String(idx), idx)}
                            className="px-3 py-1.5 bg-gray-50 hover:bg-red-50 text-gray-600 hover:text-red-600 border border-gray-200 rounded-lg text-[11px] font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            Delete
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "education" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-gray-900">Education & Certifications</h3>
                <button
                  onClick={openAddEducation}
                  className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-2xs transition-all"
                >
                  + Add Education
                </button>
              </div>

              {educationHistory.length === 0 ? (
                <div className="bg-white rounded-2xl border border-gray-100 p-12 text-center">
                  <div className="w-16 h-16 mx-auto mb-4 bg-gray-100 rounded-full flex items-center justify-center text-3xl">🎓</div>
                  <h4 className="text-lg font-bold text-gray-900 mb-1">No education added yet</h4>
                  <p className="text-gray-500 text-sm mb-4">Degrees and certifications help recruiters verify your background</p>
                  <button
                    onClick={openAddEducation}
                    className="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-2xs transition-all"
                  >
                    + Add Your First Entry
                  </button>
                </div>
              ) : (
                <div className="space-y-3">
                  {educationHistory.map((item, idx) => (
                    <div key={item.id || idx} className="bg-white rounded-2xl border border-gray-100 p-5 shadow-sm group">
                      <div className="flex flex-col sm:flex-row sm:items-start gap-4">
                        <div className="flex-1 min-w-0">
                          <h4 className="font-bold text-gray-900 text-sm">{item.degree}</h4>
                          <p className="text-xs text-gray-500">{item.institution}</p>
                          <p className="text-[11px] text-gray-400 mt-1">
                            {[item.field_of_study, item.year].filter(Boolean).join(" · ")}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5 sm:opacity-0 sm:group-hover:opacity-100 sm:focus-within:opacity-100 transition-opacity">
                          <button
                            type="button"
                            onClick={() => handleEditEducation(item, idx)}
                            className="px-3 py-1.5 bg-gray-50 hover:bg-blue-50 text-blue-600 hover:text-blue-700 border border-gray-200 rounded-lg text-[11px] font-medium transition-colors"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            disabled={saving}
                            onClick={() => handleDeleteEducation(item.id || String(idx), idx)}
                            className="px-3 py-1.5 bg-gray-50 hover:bg-red-50 text-gray-600 hover:text-red-600 border border-gray-200 rounded-lg text-[11px] font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            Delete
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "skills" && (
            <div className="space-y-4">
              <h3 className="text-sm font-bold text-gray-900">Skills</h3>
              <p className="text-xs text-gray-500">
                Add the skills you want surfaced in CVs, cover letters and ATS matching.
              </p>
              <div className="flex flex-wrap gap-2">
                {(profile?.skills ?? []).length === 0 ? (
                  <p className="text-xs text-gray-400">No skills yet — add your first one below.</p>
                ) : (
                  (profile?.skills ?? []).map((skill) => (
                    <span
                      key={skill}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 text-emerald-700 rounded-full text-xs font-medium"
                    >
                      {skill}
                      <button
                        onClick={() => removeSkill(skill)}
                        className="text-emerald-500 hover:text-emerald-800"
                        aria-label={`Remove ${skill}`}
                      >
                        ×
                      </button>
                    </span>
                  ))
                )}
              </div>
              <div className="flex gap-2 max-w-md">
                <input
                  value={newSkill}
                  onChange={(e) => setNewSkill(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addSkill();
                    }
                  }}
                  placeholder="e.g. Financial Modelling"
                  className="flex-1 rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
                <button
                  onClick={addSkill}
                  disabled={saving || !newSkill.trim()}
                  className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold disabled:opacity-50"
                >
                  Add
                </button>
              </div>
            </div>
          )}
        </div>
      </main>

      {showAddRoleModal && (
        <div role="dialog" aria-modal="true" aria-label={editingRoleId ? "Edit role" : "Add work experience"} className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-gray-900">
                {editingRoleId ? "Edit role" : "Add work experience"}
              </h3>
              <button type="button" aria-label="Close role dialog" onClick={() => setShowAddRoleModal(false)} className="text-gray-400 hover:text-gray-700">✕</button>
            </div>
            {modalError && (
              <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {modalError}
              </div>
            )}

            <div className="grid sm:grid-cols-2 gap-3">
              <div className="sm:col-span-2">
                <label className="text-xs font-bold text-gray-700">Job title *</label>
                <input
                  value={roleForm.job_title}
                  onChange={(e) => setRoleForm((prev) => ({ ...prev, job_title: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="text-xs font-bold text-gray-700">Company *</label>
                <input
                  value={roleForm.company}
                  onChange={(e) => setRoleForm((prev) => ({ ...prev, company: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-gray-700">City</label>
                <input
                  value={roleForm.city ?? ""}
                  onChange={(e) => setRoleForm((prev) => ({ ...prev, city: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-gray-700">Start date *</label>
                <input
                  type="month"
                  value={roleForm.start_date}
                  onChange={(e) => setRoleForm((prev) => ({ ...prev, start_date: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-gray-700">End date</label>
                <input
                  type="month"
                  value={roleForm.end_date ?? ""}
                  disabled={roleForm.is_current}
                  onChange={(e) => setRoleForm((prev) => ({ ...prev, end_date: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm disabled:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <label className="flex items-center gap-2 text-xs font-medium text-gray-700 sm:mt-6">
                <input
                  type="checkbox"
                  checked={Boolean(roleForm.is_current)}
                  onChange={(e) => setRoleForm((prev) => ({ ...prev, is_current: e.target.checked }))}
                  className="rounded border-gray-300 text-emerald-600"
                />
                Currently working here
              </label>
            </div>

            <div>
              <label className="text-xs font-bold text-gray-700">Highlights (one per line)</label>
              <textarea
                rows={4}
                value={(roleForm.highlights ?? []).join("\n")}
                onChange={(e) =>
                  setRoleForm((prev) => ({
                    ...prev,
                    highlights: e.target.value.split("\n"),
                  }))
                }
                placeholder={"Led FP&A transformation across 3 markets\nReduced reporting cycle by 40%"}
                className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button
                onClick={() => setShowAddRoleModal(false)}
                className="px-4 py-2 rounded-xl border border-gray-200 text-xs font-bold text-gray-700 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={saveRole}
                disabled={saving}
                className="px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save role"}
              </button>
            </div>
          </div>
        </div>
      )}

      {showAddEducationModal && (
        <div role="dialog" aria-modal="true" aria-label={editingEduId || editingEduIdx !== null ? "Edit education" : "Add education"} className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl w-full max-w-md max-h-[90vh] overflow-y-auto p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-gray-900">
                {editingEduId || editingEduIdx !== null ? "Edit education" : "Add education"}
              </h3>
              <button type="button" aria-label="Close education dialog" onClick={() => setShowAddEducationModal(false)} className="text-gray-400 hover:text-gray-700">✕</button>
            </div>
            {modalError && (
              <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {modalError}
              </div>
            )}

            <div className="space-y-3">
              <div>
                <label className="text-xs font-bold text-gray-700">Degree / Certification *</label>
                <input
                  value={eduForm.degree}
                  onChange={(e) => setEduForm((prev) => ({ ...prev, degree: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-gray-700">Institution *</label>
                <input
                  value={eduForm.institution}
                  onChange={(e) => setEduForm((prev) => ({ ...prev, institution: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-bold text-gray-700">Field of study</label>
                  <input
                    value={eduForm.field_of_study ?? ""}
                    onChange={(e) => setEduForm((prev) => ({ ...prev, field_of_study: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-gray-700">Year</label>
                  <input
                    value={eduForm.year ?? ""}
                    onChange={(e) => setEduForm((prev) => ({ ...prev, year: e.target.value }))}
                    placeholder="2019"
                    className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button
                onClick={() => setShowAddEducationModal(false)}
                className="px-4 py-2 rounded-xl border border-gray-200 text-xs font-bold text-gray-700 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={saveEducation}
                disabled={saving}
                className="px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
