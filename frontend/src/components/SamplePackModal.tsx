"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";

interface SamplePackModalProps {
  isOpen: boolean;
  onClose: () => void;
  ctaHref?: string;
  ctaLabel?: string;
}

export default function SamplePackModal({
  isOpen,
  onClose,
  ctaHref = "/match",
  ctaLabel = "Check My CV Free",
}: SamplePackModalProps) {
  const [activeTab, setActiveTab] = useState<"cv" | "cover_letter" | "prep">("cv");

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Sample White-Label Application Pack"
      className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div className="bg-white text-gray-900 rounded-3xl border border-gray-200 shadow-2xl max-w-2xl w-full overflow-hidden animate-in zoom-in-95 duration-200">
        <div className="px-6 py-4 bg-slate-900 text-white flex items-center justify-between gap-3">
          <div>
            <span className="text-[10px] font-black uppercase tracking-wider text-emerald-400">
              100% Watermark-Free Output Preview
            </span>
            <h3 className="text-base font-extrabold">
              Real Sample Pack: Senior Operations Lead (Dubai, UAE)
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close sample pack preview"
            className="text-slate-400 hover:text-white text-sm font-bold px-2 py-1 cursor-pointer"
          >
            Close
          </button>
        </div>

        <div role="tablist" aria-label="Sample pack sections" className="px-6 pt-4 border-b border-gray-200 flex gap-2 overflow-x-auto">
          {[
            { id: "cv" as const, label: "Before vs. After CV (PDF & DOCX)" },
            { id: "cover_letter" as const, label: "Photo-Header Cover Letter" },
            { id: "prep" as const, label: "UAE Interview Prep Sheet" },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-3.5 py-2 text-xs font-bold border-b-2 whitespace-nowrap cursor-pointer transition-colors ${
                activeTab === tab.id
                  ? "border-blue-600 text-blue-700"
                  : "border-transparent text-gray-500 hover:text-gray-800"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="p-6 max-h-[65vh] overflow-y-auto space-y-4">
          {activeTab === "cv" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="rounded-2xl border border-rose-200 bg-rose-50/60 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-rose-900">Before: Original CV</span>
                  <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-rose-100 text-rose-800">
                    48% Match Score
                  </span>
                </div>
                <p className="text-[11px] text-rose-900/80 leading-relaxed">
                  Multi-column PDF table breaks ATS scanners. Missing UAE logistics terms (SLA Governance, Vendor Onboarding, Last-Mile KPIs).
                </p>
                <div className="bg-white border border-rose-200 rounded-xl p-3 font-mono text-[11px] text-gray-500 space-y-1">
                  <div>&bull; Responsible for daily operations and staff.</div>
                  <div>&bull; Handled vendors and delivery reports.</div>
                </div>
              </div>

              <div className="rounded-2xl border border-emerald-300 bg-emerald-50/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-emerald-950">After: Tailored ATS CV</span>
                  <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-emerald-600 text-white">
                    94% Match Score
                  </span>
                </div>
                <p className="text-[11px] text-emerald-900/80 leading-relaxed">
                  Single-column, text-only ATS layout. Strictly fact-locked to your real history. Zero platform logos or watermarks.
                </p>
                <div className="bg-white border border-emerald-200 rounded-xl p-3 text-[11px] text-gray-800 space-y-1.5">
                  <div className="font-bold text-gray-900">TARIQ AL-MANSOOR | Dubai, UAE</div>
                  <div className="text-gray-500">tariq.mansoor@gmail.com | +971 50 482 1190</div>
                  <div>&bull; Directed 3PL SLA governance and GCC fleet dispatch across 14 hubs, lifting on-time delivery to 98.4%.</div>
                  <div>&bull; Streamlined vendor onboarding and ERP inventory audits, cutting fulfillment cost by 14% YoY.</div>
                </div>
              </div>
            </div>
          )}

          {activeTab === "cover_letter" && (
            <div className="rounded-2xl border border-gray-200 bg-gray-50 p-5 space-y-3 text-xs text-gray-800">
              <div className="flex items-center justify-between gap-3 border-b border-gray-200 pb-3">
                <div className="flex items-center gap-3">
                  <div className="w-11 h-11 rounded-full bg-slate-800 text-white flex items-center justify-center font-black text-sm">
                    TM
                  </div>
                  <div>
                    <div className="font-extrabold text-gray-900 text-sm">Tariq Al-Mansoor</div>
                    <div className="text-[11px] text-gray-500">
                      Dubai, UAE &bull; Optional photo appears on Cover Letter header only
                    </div>
                  </div>
                </div>
                <span className="text-[10px] font-bold px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                  Verified HR Email Ready
                </span>
              </div>
              <p className="leading-relaxed">Dear Hiring Manager,</p>
              <p className="leading-relaxed">
                With 6 years leading UAE supply chain operations and vendor governance, I am excited to apply for the Senior Operations Lead opening in Dubai. Most recently, I redesigned multi-hub dispatch SOPs that reduced SLA breaches by 32% while maintaining full MOHRE workforce compliance.
              </p>
              <p className="leading-relaxed">
                I hold a transferable UAE residence visa and can transition smoothly within a 30-day notice window. Thank you for considering my application.
              </p>
            </div>
          )}

          {activeTab === "prep" && (
            <div className="space-y-3 text-xs">
              <div className="rounded-2xl border border-blue-200 bg-blue-50/70 p-4 space-y-1.5">
                <div className="font-extrabold text-blue-950">Q1: How have you improved last-mile SLA performance under GCC peak volumes?</div>
                <p className="text-gray-700 leading-relaxed">
                  <strong>Recommended Structure:</strong> Lead with baseline hub volume, name the bottleneck you fixed, and quantify SLA gain and cost impact in under 60 seconds.
                </p>
              </div>
              <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 space-y-1.5">
                <div className="font-extrabold text-emerald-950">Q2: What is your current UAE visa status and earliest joining date?</div>
                <p className="text-gray-700 leading-relaxed">
                  <strong>UAE Recruiter Script:</strong> State transferable residence or visit visa conversion readiness clearly, confirm notice flexibility, and keep the answer under 2 sentences.
                </p>
              </div>
            </div>
          )}
        </div>

        <div className="px-6 py-4 bg-gray-50 border-t border-gray-200 flex flex-wrap items-center justify-between gap-3">
          <span className="text-[11px] text-gray-600 font-medium">
            Your first tailored white-label pack is free (0 AED).
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 border border-gray-300 text-gray-700 hover:bg-gray-100 rounded-xl text-xs font-semibold cursor-pointer"
            >
              Close
            </button>
            <Link
              href={ctaHref}
              onClick={onClose}
              className="px-5 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-xs"
            >
              {ctaLabel}
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
