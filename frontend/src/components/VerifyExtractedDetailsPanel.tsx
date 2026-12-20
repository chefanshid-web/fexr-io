"use client";

import React, { useRef, useState } from "react";
import type { CandidateProfile, ExperienceItem, PhotoMode } from "@/lib/api";

interface VerifyExtractedDetailsPanelProps {
  profile: CandidateProfile;
  warnings?: string[];
  originalPhotoUrl?: string | null;
  allowOriginalPhoto?: boolean;
  title?: string;
  subtitle?: string;
  onChange: (nextProfile: CandidateProfile) => void;
}

export default function VerifyExtractedDetailsPanel({
  profile,
  warnings = [],
  originalPhotoUrl = null,
  allowOriginalPhoto = true,
  title = "Verify Extracted Details",
  subtitle = "Confirm roles, normalized dates, and your Cover Letter photo preference before generating documents.",
  onChange,
}: VerifyExtractedDetailsPanelProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [photoError, setPhotoError] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const reviewCount = profile.experience.filter((item) => item.needs_review).length;

  const updateExperienceItem = (
    id: string,
    patch: Partial<ExperienceItem>,
    clearReviewFlag: boolean = false
  ) => {
    const nextExp = profile.experience.map((item) => {
      if (item.id !== id) return item;
      const merged = { ...item, ...patch };
      if (clearReviewFlag && merged.job_title.trim() && merged.employer.trim() && merged.start_date.trim() && merged.end_date.trim()) {
        merged.needs_review = false;
        merged.review_note = null;
      }
      return merged;
    });
    onChange({ ...profile, experience: nextExp });
  };

  const handlePhotoModeChange = (mode: PhotoMode) => {
    setPhotoError("");
    if (mode === "none") {
      onChange({ ...profile, photo_mode: "none", photo_url: null });
      return;
    }
    if (mode === "original") {
      if (!allowOriginalPhoto || !originalPhotoUrl) {
        setPhotoError("No candidate profile photo is available for this session.");
        return;
      }
      onChange({ ...profile, photo_mode: "original", photo_url: originalPhotoUrl });
      return;
    }
    if (mode === "uploaded") {
      if (profile.photo_mode === "uploaded" && profile.photo_url) {
        return;
      }
      fileInputRef.current?.click();
    }
  };

  const handleUploadPhoto = (file?: File) => {
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > 2 * 1024 * 1024) {
      setPhotoError("Choose a JPG, PNG, or WebP image under 2 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setPhotoError("");
        onChange({ ...profile, photo_mode: "uploaded", photo_url: reader.result });
      }
    };
    reader.onerror = () => setPhotoError("Could not read selected image.");
    reader.readAsDataURL(file);
  };

  const activePhotoPreview =
    profile.photo_mode === "none" ? null : profile.photo_url || null;

  return (
    <section
      aria-label="Verify Extracted Details"
      className="rounded-2xl border border-blue-200 bg-blue-50/40 p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-extrabold text-gray-900">{title}</h3>
            {reviewCount > 0 ? (
              <span className="inline-flex items-center rounded-full bg-amber-100 border border-amber-300 px-2.5 py-0.5 text-[11px] font-bold text-amber-800">
                {reviewCount} {reviewCount === 1 ? "role needs review" : "roles need review"}
              </span>
            ) : (
              <span className="inline-flex items-center rounded-full bg-emerald-100 border border-emerald-300 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
                Verified
              </span>
            )}
          </div>
          <p className="text-[11px] text-gray-600 mt-0.5">{subtitle}</p>
        </div>
      </div>

      {warnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/80 px-3 py-2 space-y-1">
          {warnings.slice(0, 4).map((w, idx) => (
            <p key={idx} className="text-[11px] text-amber-900 font-medium">
              • {w}
            </p>
          ))}
        </div>
      )}

      {/* Parsed Roles */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-gray-800">
            Extracted Work History ({profile.experience.length})
          </span>
          <span className="text-[11px] text-gray-500">
            Used identically by CV &amp; Cover Letter generators
          </span>
        </div>

        {profile.experience.length === 0 ? (
          <div className="rounded-xl border border-dashed border-gray-300 bg-white p-3 text-xs text-gray-500">
            No structured roles detected. Fill or edit your experience below before saving.
          </div>
        ) : (
          <div className="space-y-2">
            {profile.experience.map((item) => {
              const isEditing = editingId === item.id || item.needs_review;
              return (
                <div
                  key={item.id}
                  className={`rounded-xl border bg-white p-3 transition-colors ${
                    item.needs_review
                      ? "border-amber-300 ring-1 ring-amber-200"
                      : "border-gray-200"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-bold text-gray-900">
                          {item.job_title || "Untitled Role"}
                        </span>
                        <span className="text-xs text-gray-400">at</span>
                        <span className="text-xs font-semibold text-gray-700">
                          {item.employer || "Employer"}
                        </span>
                        {item.outlet_or_department && (
                          <span className="text-[11px] text-gray-500">
                            ({item.outlet_or_department})
                          </span>
                        )}
                        {item.needs_review && (
                          <span className="inline-flex items-center rounded-full bg-amber-100 border border-amber-300 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                            Needs Review
                          </span>
                        )}
                      </div>

                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-gray-600">
                        <span className="font-mono bg-gray-100 px-1.5 py-0.5 rounded">
                          {item.start_date || "?"} – {item.end_date || "?"}
                        </span>
                        {item.additional_date_ranges.map((extra, rIdx) => (
                          <span
                            key={rIdx}
                            className="font-mono bg-blue-50 text-blue-800 border border-blue-200 px-1.5 py-0.5 rounded"
                          >
                            + {extra}
                          </span>
                        ))}
                        {item.location && (
                          <span className="text-gray-400">• {item.location}</span>
                        )}
                      </div>

                      {item.needs_review && item.review_note && (
                        <p className="mt-1 text-[11px] text-amber-800 font-medium">
                          ⚠ {item.review_note}
                        </p>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() =>
                        setEditingId(editingId === item.id ? null : item.id)
                      }
                      className="text-[11px] font-semibold text-blue-700 hover:underline shrink-0"
                    >
                      {editingId === item.id ? "Done" : "Edit"}
                    </button>
                  </div>

                  {isEditing && (
                    <div className="mt-3 pt-3 border-t border-gray-100 grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                      <div>
                        <label className="block text-[11px] font-semibold text-gray-600 mb-0.5">
                          Job Title
                        </label>
                        <input
                          type="text"
                          value={item.job_title}
                          onChange={(e) =>
                            updateExperienceItem(item.id, { job_title: e.target.value })
                          }
                          className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-gray-600 mb-0.5">
                          Company / Employer
                        </label>
                        <input
                          type="text"
                          value={item.employer}
                          onChange={(e) =>
                            updateExperienceItem(item.id, { employer: e.target.value })
                          }
                          className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-gray-600 mb-0.5">
                          Start Date (Mon YYYY)
                        </label>
                        <input
                          type="text"
                          value={item.start_date}
                          placeholder="e.g. Sep 2025"
                          onChange={(e) =>
                            updateExperienceItem(item.id, { start_date: e.target.value })
                          }
                          className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-gray-600 mb-0.5">
                          End Date (Mon YYYY or Present)
                        </label>
                        <div className="flex gap-1.5">
                          <input
                            type="text"
                            value={item.end_date}
                            placeholder="e.g. Present"
                            onChange={(e) =>
                              updateExperienceItem(item.id, { end_date: e.target.value })
                            }
                            className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                          />
                          {item.needs_review && (
                            <button
                              type="button"
                              onClick={() => {
                                updateExperienceItem(item.id, {}, true);
                                setEditingId(null);
                              }}
                              className="shrink-0 rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-2.5 py-1.5 text-[11px] font-bold"
                            >
                              Confirm
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Cover Letter Photo Control */}
      <div className="rounded-xl border border-gray-200 bg-white p-3 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-11 w-11 rounded-full border border-gray-200 bg-gray-50 overflow-hidden flex items-center justify-center text-xs font-bold text-gray-400 shrink-0">
              {activePhotoPreview ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={activePhotoPreview}
                  alt="Cover letter headshot"
                  className="h-full w-full object-cover"
                />
              ) : (
                "No Photo"
              )}
            </div>
            <div>
              <p className="text-xs font-bold text-gray-900">Cover Letter Photo</p>
              <p className="text-[11px] text-gray-500">
                Strict session binding — never added to ATS CVs, never auto-filled from stock or Admin photos.
              </p>
            </div>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              handleUploadPhoto(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </div>

        <div className="flex flex-wrap gap-2 text-xs">
          {allowOriginalPhoto && originalPhotoUrl && (
            <button
              type="button"
              onClick={() => handlePhotoModeChange("original")}
              className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
                profile.photo_mode === "original"
                  ? "border-blue-600 bg-blue-50 text-blue-800"
                  : "border-gray-200 bg-white text-gray-700 hover:bg-gray-50"
              }`}
            >
              Original Profile Photo
            </button>
          )}
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              profile.photo_mode === "uploaded"
                ? "border-blue-600 bg-blue-50 text-blue-800"
                : "border-gray-200 bg-white text-gray-700 hover:bg-gray-50"
            }`}
          >
            {profile.photo_mode === "uploaded" && profile.photo_url
              ? "Uploaded Photo (Replace)"
              : "Upload Photo"}
          </button>
          <button
            type="button"
            onClick={() => handlePhotoModeChange("none")}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              profile.photo_mode === "none"
                ? "border-gray-900 bg-gray-900 text-white"
                : "border-gray-200 bg-white text-gray-700 hover:bg-gray-50"
            }`}
          >
            None (No Photo)
          </button>
        </div>

        {photoError && <p className="text-[11px] text-red-600 font-medium">{photoError}</p>}
      </div>
    </section>
  );
}
