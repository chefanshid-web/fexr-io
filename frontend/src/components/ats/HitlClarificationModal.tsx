"use client";

import React, { useEffect, useMemo, useState } from "react";
import type { HITLQuestion } from "@/lib/api";

interface HitlClarificationModalProps {
  open: boolean;
  questions: HITLQuestion[];
  initialAnswers: Record<string, unknown>;
  focusQuestionId?: string | null;
  submitting: boolean;
  baseScore: number;
  onClose: () => void;
  onSubmit: (answers: Record<string, unknown>, focusActionId?: string | null) => Promise<void>;
}

interface PresentRoleMeta {
  index: number;
  job_title: string;
  company: string;
  start_date: string;
  duration: string;
}

export default function HitlClarificationModal({
  open,
  questions,
  initialAnswers,
  focusQuestionId = null,
  submitting,
  baseScore,
  onClose,
  onSubmit,
}: HitlClarificationModalProps) {
  const [answers, setAnswers] = useState<Record<string, unknown>>({});

  const visibleQuestions = useMemo(() => {
    if (!focusQuestionId) return questions;
    const matched = questions.filter((q) => q.id === focusQuestionId);
    return matched.length > 0 ? matched : questions;
  }, [questions, focusQuestionId]);

  useEffect(() => {
    if (!open) return;
    const seeded: Record<string, unknown> = { ...initialAnswers };
    for (const q of visibleQuestions) {
      if (seeded[q.id] === undefined && q.current_value !== undefined) {
        seeded[q.id] = q.current_value;
      }
    }
    setAnswers(seeded);
  }, [open, visibleQuestions, initialAnswers]);

  const liveScorePreview = useMemo(() => {
    let delta = 0;
    for (const q of visibleQuestions) {
      const val = answers[q.id];
      if (q.control_type === "number_input") {
        const obj = (val || {}) as Record<string, unknown>;
        const hasNum = Boolean(obj.daily_customers || obj.accuracy_pct || obj.skus_managed);
        if (hasNum && !obj.skipped) delta += q.score_preview_delta;
      } else if (q.control_type === "skill_chips") {
        if (Array.isArray(val) && val.length > 0) delta += Math.min(q.score_preview_delta, val.length * 2);
      } else if (val !== undefined && val !== null) {
        delta += q.score_preview_delta;
      }
    }
    return Math.min(100, baseScore + delta);
  }, [answers, baseScore, visibleQuestions]);

  if (!open || visibleQuestions.length === 0) return null;

  const setQuestionValue = (qid: string, value: unknown) => {
    setAnswers((prev) => ({ ...prev, [qid]: value }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onSubmit(answers, focusQuestionId);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Clarify CV Details"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
    >
      <div className="ledger-panel relative flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-panel shadow-2xl">
        <div className="flex items-start justify-between gap-4 border-b hairline bg-[var(--surface-recessed)] px-5 py-4">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--accent-brass)]">
              Human-in-the-Loop Verification
            </p>
            <h2 className="mt-0.5 text-base font-extrabold text-[var(--ink-primary)]">
              {focusQuestionId ? "Fix Deduction & Regenerate" : "Confirm Facts Before Generation"}
            </h2>
            <p className="mt-1 text-xs text-[var(--ink-muted)]">
              Live estimated ATS score preview:{" "}
              <span className="font-mono font-bold text-[var(--status-verified)]">
                {liveScorePreview}%
              </span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="slate-ghost px-2.5 py-1 text-xs"
            aria-label="Close clarification modal"
          >
            Close
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 space-y-5 overflow-y-auto p-5">
          {visibleQuestions.map((q) => {
            const val = answers[q.id];

            return (
              <div
                key={q.id}
                className="rounded-panel border hairline bg-[var(--surface-recessed)] p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--accent-brass)]">
                      {q.rule}
                    </span>
                    <h3 className="text-sm font-bold text-[var(--ink-primary)]">{q.title}</h3>
                  </div>
                  {q.score_preview_delta > 0 && (
                    <span className="rounded-control border border-[var(--status-verified)]/35 bg-[var(--status-verified)]/10 px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--status-verified)]">
                      Up to +{q.score_preview_delta} pts
                    </span>
                  )}
                </div>

                <p className="text-xs leading-relaxed text-[var(--ink-muted)]">{q.prompt}</p>

                {/* 1. radio_track */}
                {q.control_type === "radio_track" && (
                  <div className="space-y-2">
                    {q.options.map((opt) => {
                      const selected = val === opt.value;
                      return (
                        <label
                          key={opt.value}
                          className={`flex cursor-pointer items-start gap-3 rounded-control border p-3 text-xs transition-colors ${
                            selected
                              ? "border-[var(--accent-brass)] bg-[var(--accent-brass)]/10"
                              : "hairline bg-[var(--surface-base)] hover:border-[var(--border-hairline-strong)]"
                          }`}
                        >
                          <input
                            type="radio"
                            name={q.id}
                            value={opt.value}
                            checked={selected}
                            onChange={() => setQuestionValue(q.id, opt.value)}
                            className="mt-0.5 accent-amber-500"
                          />
                          <div className="space-y-0.5">
                            <div className="font-bold text-[var(--ink-primary)]">
                              {opt.label}
                              {opt.recommended && (
                                <span className="ml-2 rounded bg-emerald-950 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">
                                  Recommended
                                </span>
                              )}
                            </div>
                            {opt.description && (
                              <p className="text-[11px] text-[var(--ink-muted)]">{opt.description}</p>
                            )}
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}

                {/* 2. skill_chips */}
                {q.control_type === "skill_chips" && (
                  <div className="flex flex-wrap gap-2">
                    {q.suggestions.map((chip) => {
                      const selectedList = Array.isArray(val) ? (val as string[]) : [];
                      const isSelected = selectedList.includes(chip);
                      return (
                        <button
                          key={chip}
                          type="button"
                          onClick={() => {
                            const next = isSelected
                              ? selectedList.filter((s) => s !== chip)
                              : [...selectedList, chip];
                            setQuestionValue(q.id, next);
                          }}
                          className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors ${
                            isSelected
                              ? "border-[var(--status-verified)] bg-[var(--status-verified)]/20 text-[var(--status-verified)]"
                              : "hairline bg-[var(--surface-base)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                          }`}
                        >
                          {isSelected ? "✓ " : "+ "}
                          {chip}
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* 3. date_picker (Overlapping Present roles) */}
                {q.control_type === "date_picker" && (
                  <div className="space-y-2.5">
                    {(((q.metadata?.present_roles as PresentRoleMeta[]) || [])).map((role) => {
                      const currentObj = (val || {}) as { end_dates?: Record<string, string> };
                      const endDates = currentObj.end_dates || {};
                      const currentEnd = endDates[String(role.index)] || "";
                      return (
                        <div
                          key={role.index}
                          className="flex flex-col gap-2 rounded-control border hairline bg-[var(--surface-base)] p-3 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <div className="text-xs">
                            <div className="font-bold text-[var(--ink-primary)]">
                              {role.job_title} {role.company ? `— ${role.company}` : ""}
                            </div>
                            <div className="font-mono text-[11px] text-[var(--ink-muted)]">
                              Current duration: {role.duration || "Present"}
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <input
                              type="text"
                              placeholder="End date (e.g. Jan 2025)"
                              value={currentEnd}
                              onChange={(e) =>
                                setQuestionValue(q.id, {
                                  ...currentObj,
                                  end_dates: {
                                    ...endDates,
                                    [String(role.index)]: e.target.value,
                                  },
                                })
                              }
                              className="ledger-input w-48"
                            />
                            <button
                              type="button"
                              onClick={() =>
                                setQuestionValue(q.id, {
                                  ...currentObj,
                                  end_dates: {
                                    ...endDates,
                                    [String(role.index)]: "Present",
                                  },
                                })
                              }
                              className="slate-ghost px-2.5 py-1.5 text-[11px]"
                            >
                              Keep Present
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* 4. number_input (Rule 5 Non-Blocking Metrics) */}
                {q.control_type === "number_input" && (
                  <div className="space-y-3">
                    {(() => {
                      const obj = (val || {}) as Record<string, unknown>;
                      const fields =
                        ((q.metadata?.fields as Array<{
                          key: string;
                          label: string;
                          placeholder: string;
                        }>) || []);
                      const isSkipped = Boolean(obj.skipped);
                      return (
                        <>
                          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                            {fields.map((f) => (
                              <div key={f.key}>
                                <label className="mb-1 block text-[11px] font-semibold text-[var(--ink-muted)]">
                                  {f.label}
                                </label>
                                <input
                                  type="number"
                                  min={0}
                                  disabled={isSkipped}
                                  placeholder={f.placeholder}
                                  value={String(obj[f.key] ?? "")}
                                  onChange={(e) =>
                                    setQuestionValue(q.id, {
                                      ...obj,
                                      skipped: false,
                                      [f.key]: e.target.value,
                                    })
                                  }
                                  className="ledger-input disabled:opacity-50"
                                />
                              </div>
                            ))}
                          </div>
                          <div className="flex items-center justify-between gap-2 pt-1">
                            <span className="text-[11px] text-[var(--ink-muted)]">
                              {isSkipped
                                ? "Skipped — truthful operational scope fallback will be used (0 fabricated metrics)."
                                : "Providing numbers boosts Quantified Impact up to +6 pts."}
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                setQuestionValue(q.id, {
                                  ...obj,
                                  skipped: !isSkipped,
                                })
                              }
                              className={`slate-ghost px-3 py-1.5 text-[11px] ${
                                isSkipped ? "border-[var(--accent-brass)] text-[var(--accent-brass)]" : ""
                              }`}
                            >
                              {isSkipped ? "Skipped (Undo)" : "Skip Metrics"}
                            </button>
                          </div>
                        </>
                      );
                    })()}
                  </div>
                )}

                {/* 5. gcc_contact_update (Rule 6) */}
                {q.control_type === "gcc_contact_update" && (
                  <div className="space-y-2.5">
                    {(() => {
                      const obj = (val || { mode: "relocation_tag" }) as Record<string, string>;
                      const mode = obj.mode || "relocation_tag";
                      return (
                        <>
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                            {q.options.map((opt) => (
                              <label
                                key={opt.value}
                                className={`flex cursor-pointer items-start gap-2.5 rounded-control border p-3 text-xs ${
                                  mode === opt.value
                                    ? "border-[var(--accent-brass)] bg-[var(--accent-brass)]/10"
                                    : "hairline bg-[var(--surface-base)]"
                                }`}
                              >
                                <input
                                  type="radio"
                                  name={`${q.id}_mode`}
                                  checked={mode === opt.value}
                                  onChange={() =>
                                    setQuestionValue(q.id, { ...obj, mode: opt.value })
                                  }
                                  className="mt-0.5 accent-amber-500"
                                />
                                <span className="font-semibold text-[var(--ink-primary)]">
                                  {opt.label}
                                </span>
                              </label>
                            ))}
                          </div>
                          {mode === "update_gcc" && (
                            <div className="grid grid-cols-1 gap-2.5 pt-1 sm:grid-cols-3">
                              <input
                                type="text"
                                placeholder="+971 50 123 4567"
                                value={obj.phone || ""}
                                onChange={(e) =>
                                  setQuestionValue(q.id, { ...obj, phone: e.target.value })
                                }
                                className="ledger-input"
                              />
                              <input
                                type="text"
                                placeholder="Dubai, UAE"
                                value={obj.location || ""}
                                onChange={(e) =>
                                  setQuestionValue(q.id, { ...obj, location: e.target.value })
                                }
                                className="ledger-input"
                              />
                              <input
                                type="text"
                                placeholder="Visit Visa / Residence"
                                value={obj.visa_status || ""}
                                onChange={(e) =>
                                  setQuestionValue(q.id, { ...obj, visa_status: e.target.value })
                                }
                                className="ledger-input"
                              />
                            </div>
                          )}
                        </>
                      );
                    })()}
                  </div>
                )}

                {/* 6. linkedin_3_option (Rule 1) */}
                {q.control_type === "linkedin_3_option" && (
                  <div className="space-y-2">
                    {(() => {
                      const obj = (val || { choice: "keep", updated_url: "" }) as {
                        choice?: string;
                        updated_url?: string;
                      };
                      const choice = obj.choice || "keep";
                      return q.options.map((opt) => (
                        <div
                          key={opt.value}
                          className={`rounded-control border p-3 text-xs ${
                            choice === opt.value
                              ? "border-[var(--accent-brass)] bg-[var(--accent-brass)]/10"
                              : "hairline bg-[var(--surface-base)]"
                          }`}
                        >
                          <label className="flex cursor-pointer items-center gap-2.5">
                            <input
                              type="radio"
                              name={`${q.id}_choice`}
                              checked={choice === opt.value}
                              onChange={() =>
                                setQuestionValue(q.id, { ...obj, choice: opt.value })
                              }
                              className="accent-amber-500"
                            />
                            <span className="font-semibold text-[var(--ink-primary)]">
                              {opt.label}
                            </span>
                          </label>
                          {opt.value === "update" && choice === "update" && (
                            <input
                              type="text"
                              placeholder="https://linkedin.com/in/your-updated-slug"
                              value={obj.updated_url || ""}
                              onChange={(e) =>
                                setQuestionValue(q.id, {
                                  ...obj,
                                  choice: "update",
                                  updated_url: e.target.value,
                                })
                              }
                              className="ledger-input mt-2"
                            />
                          )}
                        </div>
                      ));
                    })()}
                  </div>
                )}
              </div>
            );
          })}

          <div className="flex flex-wrap items-center justify-end gap-3 border-t hairline pt-4">
            <button type="button" onClick={onClose} className="slate-ghost">
              Cancel
            </button>
            <button type="submit" disabled={submitting} className="brass-cta">
              {submitting ? "Re-evaluating & Running FINAL_QA..." : "Apply & Generate ATS CV"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
