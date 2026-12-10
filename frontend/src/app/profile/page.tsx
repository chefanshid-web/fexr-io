// frontend/src/app/profile/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, ProfileResponse, ProfileUpdate, WorkHistoryItem, EducationHistoryItem } from "@/lib/api";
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
  const [showPhotoUploader, setShowPhotoUploader] = useState(false);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);

  const [formData, setFormData] = useState<ProfileUpdate>({
    headline: "",
    current_location: "",
    visa_status: "transferable_residence",
    availability: "immediate",
    linkedin_url: "",
    target_job_title: "",
    skills: [],
    photo_data: undefined,
  });

  const [roleForm, setRoleForm] = useState<WorkHistoryItem>({
    job_title: "",
    company: "",
    city: "",
    start_date: "",
    end_date: "",
    is_current: false,
    highlights: [],
  });

  const [eduForm, setEduForm] = useState<EducationHistoryItem>({
    degree: "",
    institution: "",
    year: "",
    field_of_study: "",
  });

  const [newSkill, setNewSkill] = useState("");

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }
    loadProfile();
  }, [router]);

  const loadProfile = async () => {
    try {
      const data = await api.getProfile();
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load profile");
    } finally {
      setLoading(false);
    }
  };

  const handleSaveProfile = async () => {
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const payload: ProfileUpdate = { ...formData };
      Object.keys(payload).forEach(key => {
        if (payload[key as keyof ProfileUpdate] === undefined) {
          delete payload[key as keyof ProfileUpdate];
        }
      });
      const updated = await api.updateProfile(payload);
      setProfile(updated);
      setFormData({
        headline: updated.headline || "",
        current_location: updated.current_location || "",
        visa_status: updated.visa_status || "transferable_residence",
        availability: updated.availability || "immediate",
        linkedin_url: updated.linkedin_url || "",
        target_job_title: updated.target_job_title || "",
        skills: updated.skills || [],
      });
      setSuccess("Profile saved successfully!");
      setTimeout(() => setSuccess(""), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  const handlePhotoUpload = async (file: File) => {
    setSaving(true);
    setError("");
    try {
      const base64 = await fileToBase64(file);
      setFormData(prev => ({ ...prev, photo_data: base64 }));
      setPhotoPreview(base64);
      setShowPhotoUploader(false);
      await handleSaveProfile();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload photo");
          {activeTab === "experience" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-gray-900">Work Experience Timeline</h3>
                <button
                  onClick={() => { setEditingRoleId(null); setRoleForm({ job_title: "", company: "", city: "", start_date: "", end_date: "", is_current: false, highlights: [] }); setShowAddRoleModal(true); }}
                  className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-2xs transition-all flex items-center gap-1.5"
                >
                  <span>+</span> Add New Role
                </button>
              </div>

              {(!profile?.work_history || profile.work_history.length === 0) ? (
                <div className="bg-white rounded-2xl border border-gray-100 p-12 text-center">
                  <div className="w-16 h-16 mx-auto mb-4 bg-gray-100 rounded-full flex items-center justify-center text-3xl">💼</div>
                  <h4 className="text-lg font-bold text-gray-900 mb-1">No work experience yet</h4>
                  <p className="text-gray-500 text-sm mb-4">Add your first role to start building your lifelong career timeline</p>
                  <button
                    onClick={() => { setEditingRoleId(null); setRoleForm({ job_title: "", company: "", city: "", start_date: "", end_date: "", is_current: false, highlights: [] }); setShowAddRoleModal(true); }}
                    className="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-2xs transition-all"
                  >
                    + Add Your First Role
                  </button>
                </div>
              ) : (
                <div className="space-y-3">
                  {profile?.work_history?.map((role, idx) => (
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
                        <div className="flex items-center gap-1.5 opacity-0 group-hover:opacity-100 transition-opacity">
                          <button
                            onClick={() => handleEditRole(role)}
                            className="px-3 py-1.5 bg-gray-50 hover:bg-blue-50 text-blue-600 hover:text-blue-700 border border-gray-200 rounded-lg text-[11px] font-medium transition-colors"
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => handleDeleteRole(role.id || String(idx))}
                            className="px-3 py-1.5 bg-gray-50 hover:bg-red-50 text-gray-600 hover:text-red-600 border border-gray-200 rounded-lg text-[11px] font-medium transition-colors"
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
    } finally {
      setSaving(false);
    }
  };

  const fileToBase64 = (file: File): Promise<string> => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as string);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  };