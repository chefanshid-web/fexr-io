import React from "react";
import Link from "next/link";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";

export const metadata = {
  title: "Engineering Changelog | FLEXIR.AI",
  description:
    "Dated engineering releases for FLEXIR.AI, including the 8-Rule ATS CV Engine, Highlight Test, Parse-Verify-Generate SSOT pipeline, and payment security upgrades.",
};

const MILESTONES = [
  {
    date: "2026-12-21",
    tag: "ATS ENGINE + AUDIT",
    title: "8-Rule ATS CV Engine, Automated Highlight Test & Full-Stack Security Hardening",
    items: [
      "Shipped the /ats-check 8-Rule ATS CV Builder with column-aware PDF flattening, Rule 3 OCR rescue for Canva/image PDFs, and Rule 2 allowlist-aware spacing repair.",
      "Added interactive HITL Clarification Modal (radio_track, skill_chips, date_picker, gcc_contact_update, linkedin_3_option, and non-blocking impact metrics).",
      "Implemented Rule 7 Immutable Entity Lock and FINAL_QA pypdf Highlight Test verifying selectable text, single-column order, spacing, seeded spellcheck, and 100% locked-fact fidelity.",
      "Bundled DejaVuSans Unicode fonts for watermark-free 1-Page / 2-Page PDF and native Word-styled DOCX exports with genuine 6-dimension Fix-to-Boost scoring.",
      "Completed Full-App Security Audit: enforced /ats-check session ownership, fixed /auth/logout 500 bug, added atomic free-unlock row locking, streaming upload limits, sliding-window rate limiters, and AI Credibility Trust Layer (/llms.txt, /llms-full.txt, /how-it-works, /changelog).",
    ],
  },
  {
    date: "2026-12-20",
    tag: "SSOT VERIFICATION",
    title: "Parse -> Verify -> Generate SSOT Pipeline & Photo Guardrails",
    items: [
      "Introduced verified CandidateProfile SSOT schema (/api/v1/intake/parse-cv/verified) with Mon YYYY date normalization and split-tenure merging.",
      "Enforced strict photo_mode ('original' | 'uploaded' | 'none') across CV and Cover Letter generators—zero stock or AI fallback photos.",
      "Added automatic CV vs. Cover Letter date conflict reconciliation with structured verification warnings.",
    ],
  },
  {
    date: "2026-12-19",
    tag: "RENDERERS & TRUST",
    title: "Deterministic Single-Column PDF/DOCX Renderers, Admin Monitor & Initial Trust Layer",
    items: [
      "Shipped deterministic single-column ATS PDF/DOCX renderers and 1-page STAR Cover Letters with natural multi-page flow.",
      "Added white-label filename formatting and internal artifact scrubbing across downloads and email bundles.",
      "Launched Admin System Health & Error Monitor (/admin/monitor) plus initial /llms.txt, JSON-LD, and /about transparency page.",
    ],
  },
  {
    date: "2026-12-18",
    tag: "DESIGN & CONVERSION",
    title: "Gulf Architectural Slate & Brushed Brass UI, 3-Tier Eligibility & Visa Sprint",
    items: [
      "Unified the frontend around the 5-token OKLCH Gulf Architectural Slate & Brushed Brass design system.",
      "Added 3-tier expat job eligibility indicators, DNS MX / Gmail handoff labels, and the 25 AED 3-Pack Visa Sprint.",
    ],
  },
  {
    date: "2026-12-14",
    tag: "CAREER VAULT",
    title: "Lifelong Career Profile & Privacy-Bounded Activity Ledger",
    items: [
      "Launched the free-to-view Lifelong Career Vault (/profile), CV merge-on-upload, and 90-day expiring anonymous page telemetry.",
    ],
  },
  {
    date: "2026-12-13",
    tag: "MARKETPLACE",
    title: "Recruiter Portal & Gulf-Board Sourcing",
    items: [
      "Shipped Employer/Recruiter job postings and candidate pipeline (/recruiter) alongside Gulf job-board sourcing and Direct Manager ID email checks.",
    ],
  },
  {
    date: "2026-12-09",
    tag: "PAYMENTS & COMPLIANCE",
    title: "Dodo Payments, Paddle Billing & 7-Day Refund Policy",
    items: [
      "Integrated cryptographically verified webhooks for Dodo Payments (Standard Webhooks), Paddle (HMAC-SHA256), Stripe, and Tap Payments.",
      "Published transparent /refund, /terms, and /privacy compliance pages with mobile viewport hardening.",
    ],
  },
];

export default function ChangelogPage() {
  return (
    <div className="ledger-shell min-h-screen flex flex-col">
      <PublicHeader activePath="/changelog" />

      <main className="flex-1 mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14 space-y-8">
        <div className="space-y-3 border-b hairline pb-6">
          <span className="inline-flex items-center rounded-control border border-[var(--status-verified)]/40 bg-[var(--status-verified)]/10 px-3 py-1 font-mono text-[11px] font-bold text-[var(--status-verified)]">
            Verified Shipping Ledger · chefanshid-web/fexr-io
          </span>
          <h1 className="font-display text-4xl text-[var(--ink-primary)] sm:text-5xl">
            Engineering Changelog
          </h1>
          <p className="text-sm text-[var(--ink-muted)] max-w-2xl">
            A dated record of shipped engineering milestones, security hardening, and ATS engine
            upgrades built into FLEXIR.AI.
          </p>
        </div>

        <div className="space-y-5">
          {MILESTONES.map((entry) => (
            <article
              key={`${entry.date}-${entry.tag}`}
              className="ledger-panel rounded-panel p-6 space-y-3"
            >
              <div className="flex flex-wrap items-center gap-2.5">
                <time className="font-mono text-xs font-bold tabular-nums text-[var(--accent-brass)]">
                  {entry.date}
                </time>
                <span className="rounded-control border hairline bg-[var(--surface-recessed)] px-2 py-0.5 font-mono text-[10px] font-semibold text-[var(--status-verified)]">
                  {entry.tag}
                </span>
              </div>
              <h2 className="text-lg font-bold text-[var(--ink-primary)]">{entry.title}</h2>
              <ul className="list-disc pl-5 space-y-1.5 text-sm text-[var(--ink-muted)]">
                {entry.items.map((item) => (
                  <li key={item} className="leading-relaxed">
                    {item}
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <Link href="/how-it-works" className="slate-ghost">
            Read Pipeline Architecture
          </Link>
          <Link href="/ats-check" className="brass-cta">
            Try 8-Rule ATS Check
          </Link>
        </div>
      </main>

      <PublicFooter activePath="/changelog" />
    </div>
  );
}
