"use client";

import { usePublicLanguage } from "./usePublicLanguage";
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
  const { ar, t } = usePublicLanguage();
  const dialog = React.useRef<HTMLDivElement>(null);
  const [activeTab, setActiveTab] = useState<"cv" | "cover_letter" | "prep">("cv");

  useEffect(() => {
    if (!isOpen) return;
    const previous = document.activeElement;
    dialog.current?.querySelector("button")?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key !== "Tab") return;
      const items = dialog.current?.querySelectorAll<HTMLElement>("button, a[href]");
      if (!items?.length) return;
      const first = items[0], last = items[items.length - 1];
      if (document.activeElement === (e.shiftKey ? first : last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", onKeyDown);
    return () => {
      if (previous instanceof HTMLElement) previous.focus({ preventScroll: true });
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      ref={dialog}
      role="dialog"
      aria-modal="true"
      aria-label="Sample application pack"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div className="bg-white text-gray-900 rounded-3xl border border-gray-200 shadow-2xl max-w-2xl w-full max-h-[calc(100dvh-2rem)] flex flex-col overflow-y-auto animate-in zoom-in-95 duration-200">
        <div className="px-4 py-3 bg-slate-900 text-white flex items-center justify-between gap-3">
          <div>
            <span className="text-xs font-black uppercase tracking-wider text-emerald-400">
              {t("100% Watermark-Free Output Preview", "نموذج بدون علامات مائية")}
            </span>
            <h3 className="text-base font-extrabold">
              {t("Real Sample Pack: Senior Operations Lead (Dubai, UAE)", "نموذج حزمة تقديم لمدير عمليات في دبي")}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("Close sample pack preview", "إغلاق النموذج")}
            className="text-slate-400 hover:text-white text-sm font-bold px-2 py-1 cursor-pointer"
          >
            {t("Close", "إغلاق")}
          </button>
        </div>

        <div role="tablist" aria-label="Sample pack sections" className="px-2 border-b border-gray-200 grid grid-cols-3 shrink-0">
          {[
            { id: "cv" as const, label: t("CV", "السيرة") },
            { id: "cover_letter" as const, label: t("Cover Letter", "خطاب التقديم") },
            { id: "prep" as const, label: t("Interview Prep", "المقابلة") },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-1 py-2 text-sm font-bold border-b-2 cursor-pointer transition-colors ${
                activeTab === tab.id
                  ? "border-blue-600 text-blue-700"
                  : "border-transparent text-gray-500 hover:text-gray-800"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="p-4 min-h-24 overflow-y-auto break-words space-y-4">
          {ar && (
            <article className="space-y-4 text-sm leading-7">
              {activeTab === "cv" && <>
                <h4 className="font-bold">قبل التعديل</h4><p>مسؤول عن العمليات اليومية والتعامل مع الموردين.</p>
                <h4 className="font-bold">بعد التعديل · سيرة نصية بعمود واحد</h4>
                <p>طارق المنصور · دبي، الإمارات</p><p>أدرت عمليات نقل البضائع في ١٤ مركزاً ورفعت نسبة التسليم في الموعد إلى ٩٨٫٤٪. خفّضت تكلفة تنفيذ الطلبات بنسبة ١٤٪.</p>
              </>}
              {activeTab === "cover_letter" && <>
                <h4 className="font-bold">طارق المنصور · الصورة اختيارية في خطاب التقديم فقط</h4>
                <p>السيد مدير التوظيف،</p><p>أتقدم لوظيفة مدير العمليات في دبي بخبرة ست سنوات في سلاسل الإمداد. أعدت تنظيم إجراءات التوزيع وخفّضت مخالفات مستوى الخدمة بنسبة ٣٢٪.</p>
                <p>يمكنني الانضمام بعد فترة إشعار مدتها ٣٠ يومًا. شكرًا لاهتمامكم.</p>
              </>}
              {activeTab === "prep" && <>
                <h4 className="font-bold">كيف حسّنت أداء التوصيل في مواسم الذروة؟</h4><p>اذكر حجم العمل والتحدي والإجراء الذي اتخذته والنتيجة بالأرقام.</p>
                <h4 className="font-bold">ما وضع إقامتك ومتى يمكنك البدء؟</h4><p>وضّح نوع إقامتك ومدة الإشعار وتاريخ بدء العمل بدقة.</p>
              </>}
            </article>
          )}
          {!ar && activeTab === "cv" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="rounded-2xl border border-rose-200 bg-rose-50/60 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-rose-900">Before: Original CV</span>
                  <span className="text-sm font-bold px-2 py-0.5 rounded-full bg-rose-100 text-rose-800">
                    48% Match Score
                  </span>
                </div>
                <p className="text-sm text-rose-900/80 leading-relaxed">
                  Multiple columns can be difficult to parse. Missing UAE logistics terms (SLA Governance, Vendor Onboarding, Last-Mile KPIs).
                </p>
                <div className="bg-white border border-rose-200 rounded-xl p-3 font-mono text-sm text-gray-500 space-y-1">
                  <div>&bull; Responsible for daily operations and staff.</div>
                  <div>&bull; Handled vendors and delivery reports.</div>
                </div>
              </div>

              <div className="rounded-2xl border border-emerald-300 bg-emerald-50/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-emerald-950">After: Tailored ATS CV</span>
                  <span className="text-sm font-bold px-2 py-0.5 rounded-full bg-emerald-600 text-white">
                    94% Match Score
                  </span>
                </div>
                <p className="text-sm text-emerald-900/80 leading-relaxed">
                  Single-column, text-only ATS layout. Uses only details you confirm. Zero platform logos or watermarks.
                </p>
                <div className="bg-white border border-emerald-200 rounded-xl p-3 text-sm text-gray-800 space-y-1.5">
                  <div className="font-bold text-gray-900">TARIQ AL-MANSOOR | Dubai, UAE</div>
                  <div className="text-gray-500">tariq@example.com</div>
                  <div>&bull; Directed 3PL SLA governance and GCC fleet dispatch across 14 hubs, lifting on-time delivery to 98.4%.</div>
                  <div>&bull; Streamlined vendor onboarding and ERP inventory audits, cutting fulfillment cost by 14% YoY.</div>
                </div>
              </div>
            </div>
          )}

          {!ar && activeTab === "cover_letter" && (
            <div className="rounded-2xl border border-gray-200 bg-gray-50 p-5 space-y-3 text-xs text-gray-800">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 pb-3">
                <div className="flex items-center gap-3">
                  <div className="w-11 h-11 rounded-full bg-slate-800 text-white flex items-center justify-center font-black text-sm">
                    TM
                  </div>
                  <div>
                    <div className="font-extrabold text-gray-900 text-sm">Tariq Al-Mansoor</div>
                    <div className="text-sm text-gray-500">
                      {t("Optional photo on cover letter only", "الصورة اختيارية في خطاب التقديم فقط")}
                    </div>
                  </div>
                </div>
                <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                  {t("Example outreach email", "نموذج رسالة تواصل")}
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

          {!ar && activeTab === "prep" && (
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

        <div className="px-4 py-3 bg-gray-50 border-t border-gray-200 flex flex-wrap items-center justify-between gap-3">
          <span className="text-sm text-gray-600 font-medium">
            {t("First full pack free (0 AED).", "أول حزمة مجانية (٠ درهم).")}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 border border-gray-300 text-gray-700 hover:bg-gray-100 rounded-xl text-xs font-semibold cursor-pointer"
            >
              {t("Close", "إغلاق")}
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
