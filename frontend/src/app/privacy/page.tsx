import React from "react";
import Link from "next/link";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";

export const metadata = {
  title: "Privacy Policy | FLEXIR.AI",
  description:
    "UAE PDPL & GCC data protection policy for FLEXIR.AI — zero CV resale, strict data minimization, and instant account deletion.",
};

export default function PrivacyPage() {
  return (
    <div className="ledger-shell min-h-screen flex flex-col">
      <PublicHeader activePath="/privacy" />

      <main className="flex-1 mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14 space-y-6">
        <div className="space-y-2 border-b hairline pb-6">
          <span className="inline-flex items-center rounded-control border border-[var(--status-verified)]/40 bg-[var(--status-verified)]/10 px-3 py-1 font-mono text-[11px] font-bold text-[var(--status-verified)]">
            UAE &amp; GCC Data Protection Compliance
          </span>
          <h1 className="font-display text-4xl text-[var(--ink-primary)] sm:text-5xl">
            Privacy Policy
          </h1>
          <p className="font-mono text-xs text-[var(--ink-muted)]">
            Effective Date: December 2026 · Governed by UAE Federal Decree-Law No. 45 of 2021 (PDPL)
          </p>
        </div>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">1. Data We Collect</h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            FLEXIR.AI collects only the minimum data required to deliver 8-Rule ATS CV checks,
            tailored application packs, interview simulation, and hiring manager intelligence:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-[var(--ink-muted)]">
            <li>
              Account identity (email address via Google OAuth or password login) and notification
              preferences.
            </li>
            <li>
              Candidate career inputs you submit: parsed resume structure, LinkedIn profile URL,
              skills, target role, location, and optional cover-letter headshot (governed by your
              explicit <code className="font-mono">photo_mode</code> setting). Raw uploaded CV
              bytes are released immediately after parsing.
            </li>
            <li>
              <code className="font-mono">/ats-check</code> session state (locked facts, HITL
              answers, score breakdown, and Highlight Test verification) so you can resume and
              export your CV cleanly.
            </li>
            <li>
              Application workflow records, interview simulation transcripts, and support tickets.
            </li>
          </ul>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            2. Zero CV Resale &amp; How Your Data Is Processed
          </h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-[var(--ink-muted)]">
            <li>
              <strong className="text-[var(--ink-primary)]">Strict Zero CV Resale:</strong> We
              never sell, rent, or broker candidate CVs, resumes, phone numbers, or personal
              profiles to third-party recruiters, advertisers, or data brokers.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Watermark-Free Exports:</strong> Your
              tailored CVs and Cover Letters export cleanly without FLEXIR.AI watermarks or hidden
              tracking metadata.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">
                Hiring Manager Discovery &amp; Gmail Handoff:
              </strong>{" "}
              Domain email patterns and DNS MX checks are resolved dynamically. Outreach drafts open
              in your own Gmail compose window so nothing is sent without your explicit approval.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Activity Measurement:</strong>{" "}
              Anonymous page-view records expire after 90 days; account-linked activity is retained
              until you request account deletion. We do not store raw IP addresses or persistent
              anonymous visitor identifiers.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Advertising Measurement:</strong>{" "}
              Reddit Pixel may receive PageVisit and SignUp events to measure ads. These events
              never include your CV, profile fields, or photo.
            </li>
          </ul>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">3. Payments &amp; Security</h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            Paid credit packages and subscriptions are processed by{" "}
            <strong className="text-[var(--ink-primary)]">Dodo Payments</strong> (Merchant of
            Record), <strong className="text-[var(--ink-primary)]">Paddle</strong>,{" "}
            <strong className="text-[var(--ink-primary)]">Stripe</strong>, and{" "}
            <strong className="text-[var(--ink-primary)]">Tap Payments</strong>. FLEXIR.AI never
            stores raw credit or debit card numbers on its servers. All traffic is protected via
            HTTPS/TLS and signed JWT session tokens.
          </p>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            4. Your Rights Under UAE PDPL &amp; Data Deletion
          </h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            You may inspect, edit, or delete your account and linked activity records at any time
            from{" "}
            <Link href="/settings" className="text-[var(--accent-brass)] hover:underline">
              Account Settings
            </Link>{" "}
            or by emailing{" "}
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

      <PublicFooter activePath="/privacy" />
    </div>
  );
}
