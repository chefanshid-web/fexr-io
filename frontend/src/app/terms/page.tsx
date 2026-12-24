import React from "react";
import Link from "next/link";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";

export const metadata = {
  title: "Terms of Service | FLEXIR.AI",
  description: "Terms of Service for FLEXIR.AI UAE & GCC AI Career Co-Pilot.",
};

export default function TermsPage() {
  return (
    <div className="ledger-shell min-h-screen flex flex-col">
      <PublicHeader activePath="/terms" />

      <main className="flex-1 mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14 space-y-6">
        <div className="space-y-2 border-b hairline pb-6">
          <span className="inline-flex items-center rounded-control border border-[var(--accent-brass)]/40 bg-[var(--accent-brass)]/10 px-3 py-1 font-mono text-[11px] font-bold text-[var(--accent-brass)]">
            UAE &amp; GCC Platform Terms
          </span>
          <h1 className="font-display text-4xl text-[var(--ink-primary)] sm:text-5xl">
            Terms of Service
          </h1>
          <p className="font-mono text-xs text-[var(--ink-muted)]">
            Effective Date: December 2026 · Governed by the Laws of the United Arab Emirates
          </p>
        </div>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">1. Service Scope</h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            FLEXIR.AI provides AI-assisted 8-Rule ATS CV optimization, Highlight Test QA,
            watermark-free PDF/DOCX document generation, interview simulation, and hiring manager
            intelligence for candidates targeting UAE, GCC, and international opportunities.
            FLEXIR.AI is a career preparation workbench and does not guarantee job placement or
            interview selection.
          </p>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            2. Candidate Accuracy &amp; Acceptable Use
          </h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-[var(--ink-muted)]">
            <li>
              You are responsible for reviewing and confirming the factual accuracy of your
              generated CV, cover letter, and experience claims prior to submitting any job
              application.
            </li>
            <li>
              Outreach drafts prepared by FLEXIR.AI are intended for legitimate, targeted job
              applications and must not be used for bulk spam or unlawful solicitation.
            </li>
            <li>
              You agree not to abuse, reverse-engineer, or bypass platform rate limits,
              authentication gates, or credit controls.
            </li>
          </ul>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            3. Credits, Pricing &amp; Refunds
          </h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            New accounts receive 1 complimentary job application unlock (0 AED), and the{" "}
            <code className="font-mono">/ats-check</code> engine is free to use. Subsequent Single
            Unlocks (10 AED), Bundle + UAE Line Manager Add-On (20 AED), 3-Pack Visa Sprint /
            Wallet Top-Ups (25 AED / 50 AED), and Pro Unlimited Monthly plans (99 AED/mo) are
            billed via <strong className="text-[var(--ink-primary)]">Dodo Payments</strong>{" "}
            (Merchant of Record), <strong className="text-[var(--ink-primary)]">Paddle</strong>,{" "}
            <strong className="text-[var(--ink-primary)]">Stripe</strong>, or{" "}
            <strong className="text-[var(--ink-primary)]">Tap Payments</strong> (+ 1.50 AED gateway
            fee where applicable). Purchases are protected by our 7-day refund policy; see our{" "}
            <Link href="/refund" className="text-[var(--accent-brass)] hover:underline">
              Refund &amp; Cancellation Policy
            </Link>
            .
          </p>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            4. Intellectual Property &amp; Governing Law
          </h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            You retain full ownership of your personal career history and all watermark-free CV and
            Cover Letter files exported from FLEXIR.AI. These Terms are governed by the laws of the
            United Arab Emirates. Questions may be directed to{" "}
            <a
              href="mailto:flexirjobsuae@gmail.com"
              className="text-[var(--accent-brass)] hover:underline"
            >
              flexirjobsuae@gmail.com
            </a>
            .
          </p>
        </section>
      </main>

      <PublicFooter activePath="/terms" />
    </div>
  );
}
