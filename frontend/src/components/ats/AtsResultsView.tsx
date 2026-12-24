"use client";

import React, { useState } from "react";
import type { CVSessionResponse } from "@/lib/api";

interface AtsResultsViewProps {
  session: CVSessionResponse;
  regenerating: boolean;
  exporting: "pdf" | "docx" | null;
  onTogglePageMode: (nextMode: "1-page" | "2-page") => Promise<void>;
  onOpenFixModal: (fixActionId?: string | null) => void;
  onExport: (format: "pdf" | "docx") => Promise<void>;
}

export default function AtsResultsView({
  session,
  regenerating,
  exporting,
  onTogglePageMode,
  onOpenFixModal,
  onExport,
}: AtsResultsViewProps) {
  const [showRawText, setShowRawText] = useState(false);

  const score = session.score_breakdown;
  const delta = score.after_total - score.before_total;

  return (
    <div className="space-y-6">
      {/* 1. Genuine Before -> After Score & Highlight Test Badge + Export Controls */}
      <section className="ledger-panel rounded-panel p-5 sm:p-6">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              {session.highlight_test_passed ? (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-600/50 bg-emerald-950/70 px-3 py-1 font-mono text-[11px] font-bold text-emerald-300">
                  ✓ Highlight Test Passed — 100% ATS-Readable
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-600/50 bg-amber-950/70 px-3 py-1 font-mono text-[11px] font-bold text-amber-300">
                  Highlight QA Warnings Detected
                </span>
              )}
              {session.ocr_rescued && (
                <span className="rounded-full border border-sky-600/40 bg-sky-950/60 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-sky-300">
                  Rule 3 OCR Rescued
                </span>
              )}
              <span className="rounded-full border hairline bg-[var(--surface-recessed)] px-2.5 py-0.5 font-mono text-[10px] text-[var(--ink-muted)]">
                Status: {session.status}
              </span>
            </div>

            <div className="flex flex-wrap items-baseline gap-4 pt-1">
              <div>
                <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
                  Before (Raw Upload)
                </div>
                <div className="font-mono text-2xl font-bold tabular-nums text-[var(--ink-muted)]">
                  {score.before_total}%
                </div>
                {score.ats_invisible_initial && (
                  <div className="font-mono text-[10px] text-rose-400">
                    0% Parseable (&quot;ATS Invisible&quot;)
                  </div>
                )}
              </div>

              <span className="font-mono text-xl text-[var(--accent-brass)]">→</span>

              <div>
                <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--status-verified)]">
                  After (Production-Locked)
                </div>
                <div className="font-mono text-4xl font-black tabular-nums text-[var(--status-verified)]">
                  {score.after_total}%
                </div>
              </div>

              {delta > 0 && (
                <span className="rounded-control border border-[var(--status-verified)]/40 bg-[var(--status-verified)]/15 px-2.5 py-1 font-mono text-xs font-bold text-[var(--status-verified)]">
                  +{delta} pts genuine gain
                </span>
              )}
            </div>
          </div>

          {/* 1-Page / 2-Page Toggle + Watermark-Free PDF & DOCX Downloads */}
          <div className="flex flex-col gap-3 sm:items-end">
            <div className="inline-flex items-center gap-1 rounded-control border hairline bg-[var(--surface-recessed)] p-1">
              {(["1-page", "2-page"] as const).map((mode) => {
                const active = session.page_mode === mode;
                return (
                  <button
                    key={mode}
                    type="button"
                    disabled={regenerating}
                    onClick={() => onTogglePageMode(mode)}
                    className={`rounded-control px-3 py-1.5 font-mono text-[11px] font-bold transition-colors ${
                      active
                        ? "bg-[var(--accent-brass)] text-slate-950"
                        : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                    }`}
                  >
                    {mode === "1-page" ? "1-Page Compact" : "2-Page Detailed"}
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={exporting !== null}
                onClick={() => onExport("pdf")}
                className="brass-cta"
              >
                {exporting === "pdf" ? "Rendering PDF..." : "Download PDF (Watermark-Free)"}
              </button>
              <button
                type="button"
                disabled={exporting !== null}
                onClick={() => onExport("docx")}
                className="slate-ghost"
              >
                {exporting === "docx" ? "Rendering DOCX..." : "Download DOCX"}
              </button>
              {session.hitl_questions.length > 0 && (
                <button
                  type="button"
                  onClick={() => onOpenFixModal(null)}
                  className="slate-ghost"
                >
                  Edit HITL Answers
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Locked Facts Integrity Strip */}
        <div className="mt-5 rounded-control border hairline bg-[var(--surface-recessed)] px-4 py-3 text-xs">
          <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--accent-brass)]">
            Rule 7 Immutable Entity Lock (Verified 100% Match)
          </div>
          <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[var(--ink-muted)]">
            <span>
              <strong className="text-[var(--ink-primary)]">Name:</strong>{" "}
              {session.locked_facts.full_name || "—"}
            </span>
            <span>
              <strong className="text-[var(--ink-primary)]">Phone:</strong>{" "}
              {session.locked_facts.phone || "—"}
            </span>
            <span>
              <strong className="text-[var(--ink-primary)]">Email:</strong>{" "}
              {session.locked_facts.email || "—"}
            </span>
            <span>
              <strong className="text-[var(--ink-primary)]">Location:</strong>{" "}
              {session.locked_facts.location || "—"}
            </span>
            {session.locked_facts.relocation_tag && (
              <span className="text-emerald-300 font-semibold">
                {session.locked_facts.relocation_tag}
              </span>
            )}
          </div>
        </div>
      </section>

      {/* 2. 6-Dimension Genuine ATS Score Breakdown + Clickable Fix-to-Boost Deduction Cards */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="ledger-panel rounded-panel p-5 space-y-4">
          <div>
            <h2 className="text-sm font-extrabold text-[var(--ink-primary)]">
              6-Dimension ATS Score Breakdown
            </h2>
            <p className="text-[11px] text-[var(--ink-muted)]">
              Placement-weighted scoring (Headline 3x &gt; Summary 2x &gt; Skills 1.5x &gt; Bullets 1x).
            </p>
          </div>
          <div className="space-y-3">
            {score.dimensions.map((dim) => {
              const pct = dim.max_score > 0 ? Math.round((dim.after_score / dim.max_score) * 100) : 0;
              return (
                <div key={dim.key} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-[var(--ink-primary)]">
                      {dim.label}{" "}
                      <span className="font-mono text-[10px] text-[var(--ink-muted)]">
                        ({dim.weight}%)
                      </span>
                    </span>
                    <span className="font-mono text-xs font-bold tabular-nums text-[var(--ink-primary)]">
                      {dim.before_score} →{" "}
                      <span className="text-[var(--status-verified)]">
                        {dim.after_score} / {dim.max_score}
                      </span>
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-recessed)]">
                    <div
                      className="h-full rounded-full bg-[var(--status-verified)] transition-all duration-300"
                      style={{ width: `${Math.min(100, Math.max(4, pct))}%` }}
                    />
                  </div>
                  {dim.notes && (
                    <p className="text-[11px] text-[var(--ink-muted)]">{dim.notes}</p>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* Fix-to-Boost Deduction Cards */}
        <section className="ledger-panel rounded-panel p-5 space-y-4">
          <div>
            <h2 className="text-sm font-extrabold text-[var(--ink-primary)]">
              Fix-to-Boost Deduction Cards
            </h2>
            <p className="text-[11px] text-[var(--ink-muted)]">
              Click any open deduction to resolve only that rule and regenerate instantly.
            </p>
          </div>
          {score.deductions.length === 0 ? (
            <div className="rounded-control border border-emerald-700/40 bg-emerald-950/30 p-4 text-xs text-emerald-300">
              Zero open deductions — your CV hits full marks across all scored dimensions.
            </div>
          ) : (
            <div className="space-y-2.5">
              {score.deductions.map((ded) => {
                const clickable = Boolean(ded.fix_action_id);
                return (
                  <div
                    key={ded.id}
                    className="flex items-start justify-between gap-3 rounded-control border hairline bg-[var(--surface-recessed)] p-3.5"
                  >
                    <div className="space-y-1 text-xs">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-[var(--ink-primary)]">{ded.dimension}</span>
                        <span className="rounded bg-rose-950 px-1.5 py-0.5 font-mono text-[10px] font-bold text-rose-300">
                          -{ded.points_lost} pts
                        </span>
                      </div>
                      <p className="text-[11px] text-[var(--ink-muted)]">{ded.reason}</p>
                    </div>
                    {clickable && (
                      <button
                        type="button"
                        onClick={() => onOpenFixModal(ded.fix_action_id)}
                        className="brass-cta shrink-0 px-3 py-1.5 text-[11px]"
                      >
                        Fix {ded.boost_preview ? `(${ded.boost_preview})` : ""}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* See What ATS Reads Toggle */}
          <div className="border-t hairline pt-3">
            <button
              type="button"
              onClick={() => setShowRawText((prev) => !prev)}
              className="slate-ghost w-full justify-between"
            >
              <span>See What ATS Reads (pypdf Highlight Layer)</span>
              <span className="font-mono text-[10px]">{showRawText ? "Hide ▲" : "Preview ▼"}</span>
            </button>
            {showRawText && (
              <pre className="mt-3 max-h-72 overflow-y-auto whitespace-pre-wrap rounded-control border hairline bg-[var(--surface-base)] p-3 font-mono text-[11px] leading-relaxed text-[var(--ink-muted)]">
                {session.ats_extracted_text || "No extracted text available yet."}
              </pre>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
