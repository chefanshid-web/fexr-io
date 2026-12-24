import React from "react";
import Link from "next/link";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";

export const metadata = {
  title: "About FLEXIR.AI — Founder Story, Trust Guarantees & Transparent AED Pricing",
  description:
    "Built independently in the UAE/GCC to give talented job seekers a fair shot past broken ATS queues—featuring the 8-Rule ATS Engine, Zero CV Resale, and watermark-free exports.",
};

const ABOUT_FAQ_JSONLD = {
  "@context": "https://schema.org",
  "@type": "FAQPage",
  mainEntity: [
    {
      "@type": "Question",
      name: "Why is FLEXIR.AI hosted on flexir-ai.pages.dev?",
      acceptedAnswer: {
        "@type": "Answer",
        text: "FLEXIR.AI is an independent, bootstrapped solo-founder startup built in the UAE. Hosting on Cloudflare Pages (flexir-ai.pages.dev), Render, and Neon PostgreSQL keeps infrastructure fast, reliable, and lean so engineering effort goes into the 8-Rule ATS Engine and generous free-tier access rather than VC overhead.",
      },
    },
    {
      "@type": "Question",
      name: "What is free versus paid on FLEXIR.AI?",
      acceptedAnswer: {
        "@type": "Answer",
        text: "Free forever: the 8-Rule ATS Check (/ats-check) with HITL clarification, pypdf Highlight Test, and watermark-free PDF/DOCX exports, 60-second job matching (/match), UAE Gratuity & Salary tools (/tools), Lifelong Career Profile viewing, and your 1st full job application pack (0 AED). Paid upgrades start at 10 AED for single application unlocks or lifetime profile CV exports, 20 AED with UAE Line Manager ID, 25 AED for the 3-Pack Visa Sprint, and 99 AED/month for Pro Unlimited.",
      },
    },
    {
      "@type": "Question",
      name: "How do I delete my data or contact the founder?",
      acceptedAnswer: {
        "@type": "Answer",
        text: "You can permanently deactivate your account and delete linked activity records anytime in Account Settings (/settings) or by emailing flexirjobsuae@gmail.com.",
      },
    },
  ],
};

export default function AboutPage() {
  return (
    <div className="ledger-shell min-h-screen flex flex-col">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(ABOUT_FAQ_JSONLD) }}
      />
      <PublicHeader activePath="/about" />

      <main className="flex-1 mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14 space-y-8">
        <div className="space-y-3 border-b hairline pb-7">
          <span className="inline-flex items-center rounded-control border border-[var(--status-verified)]/35 bg-[var(--status-verified)]/10 px-3 py-1 font-mono text-[11px] font-bold text-[var(--status-verified)]">
            Independent UAE / GCC Startup · Bootstrapped &amp; Product-First
          </span>
          <h1 className="font-display text-4xl leading-tight text-[var(--ink-primary)] sm:text-5xl">
            Built in the UAE to give talented candidates{" "}
            <span className="italic text-[var(--accent-brass)]">a fair shot past broken ATS queues.</span>
          </h1>
          <p className="max-w-2xl text-sm sm:text-base leading-relaxed text-[var(--ink-muted)]">
            FLEXIR.AI is an independent, bootstrapped solo-founder product engineered in the UAE.
            Intentionally lean—zero venture-capital bloat, zero manipulative subscriptions, and
            zero paywalled watermarks on your exported CVs.
          </p>
        </div>

        <section className="ledger-panel rounded-panel p-6 sm:p-7 space-y-3">
          <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-brass)]">
            01 / The Founder Story
          </p>
          <h2 className="text-xl font-bold text-[var(--ink-primary)]">
            Why FLEXIR.AI Exists
          </h2>
          <p className="text-sm leading-relaxed text-[var(--ink-muted)]">
            Across Dubai, Abu Dhabi, Riyadh, and Doha, capable professionals without insider
            referrals routinely hit a wall: a single GCC vacancy draws over 1,000 automated portal
            submissions, multi-column CVs scramble inside legacy ATS parsers, and many advertised
            openings exist strictly for compliance rather than active hiring.
          </p>
          <p className="text-sm leading-relaxed text-[var(--ink-muted)]">
            FLEXIR.AI was built from the ground up to fix both halves of that bottleneck. First, an
            engineered <strong className="text-[var(--ink-primary)]">8-Rule ATS CV Engine</strong>{" "}
            that repairs parseability without ever hallucinating or mutating your identity. Second,{" "}
            <strong className="text-[var(--ink-primary)]">Direct Manager ID</strong> and
            human-approved Gmail outreach so strong candidates reach decision-makers directly instead
            of disappearing into portal black holes.
          </p>
        </section>

        <section className="ledger-panel rounded-panel p-6 sm:p-7 space-y-3">
          <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-brass)]">
            02 / Infrastructure Transparency
          </p>
          <h2 className="text-xl font-bold text-[var(--ink-primary)]">
            Why We Currently Run on <code className="font-mono text-[var(--status-verified)]">flexir-ai.pages.dev</code>
          </h2>
          <p className="text-sm leading-relaxed text-[var(--ink-muted)]">
            As an intentionally lean, bootstrapped solo-founder startup, we deploy our edge
            frontend on <strong className="text-[var(--ink-primary)]">Cloudflare Pages</strong>{" "}
            (<code className="font-mono text-[var(--ink-primary)]">flexir-ai.pages.dev</code>), our
            FastAPI engine on <strong className="text-[var(--ink-primary)]">Render</strong>, and our
            database on <strong className="text-[var(--ink-primary)]">Neon PostgreSQL</strong>.
            Prioritizing engineering reliability, deterministic QA verification, and generous
            free-tier access comes first—every dirham goes into product quality rather than vanity
            overhead.
          </p>
        </section>

        <section className="ledger-panel rounded-panel p-6 sm:p-7 space-y-4">
          <div className="space-y-1">
            <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-brass)]">
              03 / Verifiable Trust Commitments
            </p>
            <h2 className="text-xl font-bold text-[var(--ink-primary)]">
              Zero CV Resale &amp; Candidate Ownership
            </h2>
          </div>
          <ul className="space-y-2.5 text-sm text-[var(--ink-muted)] list-disc pl-5">
            <li>
              <strong className="text-[var(--ink-primary)]">Watermark-Free Exports:</strong> Every
              PDF and DOCX exported from FLEXIR.AI is 100% white-label—zero FLEXIR.AI logos,
              headers, or watermarks.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Rule 7 Immutable Entity Lock:</strong>{" "}
              Your name, phone number, email, employers, and universities are locked verbatim in
              Python and verified by an automated <code className="font-mono">pypdf</code> Highlight
              Test before export.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Zero CV Resale:</strong> We never sell,
              rent, or broker candidate resumes, personal data, or phone numbers to third-party
              recruiters or data brokers. Governed by UAE PDPL (Federal Decree-Law No. 45 of 2021).
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Human-Approved Outreach:</strong> Direct
              Manager outreach drafts open inside your own Gmail compose window—never automated bulk
              spam.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Instant Data Deletion:</strong>{" "}
              Deactivate your account and purge linked activity records anytime in{" "}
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
            </li>
          </ul>
        </section>

        <section className="ledger-panel rounded-panel p-6 sm:p-7 space-y-4">
          <div className="space-y-1">
            <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-brass)]">
              04 / Clear Free vs. Paid Boundaries
            </p>
            <h2 className="text-xl font-bold text-[var(--ink-primary)]">
              Transparent AED Pricing
            </h2>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-sm">
            <div className="ledger-recessed rounded-panel p-4 space-y-1.5">
              <div className="font-mono text-xs font-bold text-[var(--status-verified)]">
                0 AED · FREE FOREVER
              </div>
              <div className="font-bold text-[var(--ink-primary)]">
                ATS Check + 1st Full Application Pack
              </div>
              <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                Full 8-Rule ATS Audit, HITL verification, Highlight Test, watermark-free{" "}
                <code className="font-mono">/ats-check</code> PDF/DOCX exports, 60s Match preview,
                UAE Gratuity tools, Lifelong Profile viewing, plus your 1st full job pack free.
              </p>
            </div>

            <div className="ledger-recessed rounded-panel p-4 space-y-1.5">
              <div className="font-mono text-xs font-bold text-[var(--accent-brass)]">
                10 AED · PAY-AS-YOU-GO
              </div>
              <div className="font-bold text-[var(--ink-primary)]">
                Single Application Unlock or CV Export
              </div>
              <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                1 tailored job pack (CV, STAR Cover Letter, Prep Pack, Direct Apply Link + 1 free
                30-day revision) or lifetime default profile CV PDF download (+1.50 AED fee).
              </p>
            </div>

            <div className="ledger-recessed rounded-panel p-4 space-y-1.5">
              <div className="font-mono text-xs font-bold text-[var(--accent-brass)]">
                20 – 25 AED · SPRINT BUNDLES
              </div>
              <div className="font-bold text-[var(--ink-primary)]">
                Manager Add-On Bundle / 3-Pack Visa Sprint
              </div>
              <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                20 AED pairs a job pack with Direct Manager ID &amp; email verification. 25 AED
                grants 30 non-expiring credits (3 full packs) with zero stranded balance.
              </p>
            </div>

            <div className="ledger-recessed rounded-panel p-4 space-y-1.5">
              <div className="font-mono text-xs font-bold text-[var(--accent-brass)]">
                99 AED / MO · PRO UNLIMITED
              </div>
              <div className="font-bold text-[var(--ink-primary)]">
                Active Job-Seeker Monthly Plan
              </div>
              <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                Unlimited tailored application packs + 20 Line Manager contact unlocks per month,
                cancel anytime, backed by our{" "}
                <Link href="/refund" className="text-[var(--accent-brass)] hover:underline">
                  7-Day Refund Policy
                </Link>
                .
              </p>
            </div>
          </div>
        </section>

        <section className="ledger-panel rounded-panel p-6 sm:p-7 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <h2 className="text-lg font-bold text-[var(--ink-primary)]">
              Direct Founder Contact
            </h2>
            <p className="text-xs text-[var(--ink-muted)]">
              Questions, partnership inquiries, or data requests:{" "}
              <a
                href="mailto:flexirjobsuae@gmail.com"
                className="font-semibold text-[var(--accent-brass)] hover:underline"
              >
                flexirjobsuae@gmail.com
              </a>
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <Link href="/how-it-works" className="slate-ghost">
              Inspect Architecture
            </Link>
            <Link href="/ats-check" className="brass-cta">
              Run Free ATS Check
            </Link>
          </div>
        </section>
      </main>

      <PublicFooter activePath="/about" />
    </div>
  );
}
