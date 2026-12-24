import React from "react";
import Link from "next/link";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";

export const metadata = {
  title: "How FLEXIR.AI Works — 8-Rule ATS Engine, Highlight Test & Direct Manager ID",
  description:
    "Technical walkthrough of FLEXIR.AI's 8-Rule ATS CV Engine, HITL Clarification Loop, Immutable Entity Lock, Highlight Test, Direct Manager ID, and Lifelong Career Profile.",
};

const PIPELINE_STEPS = [
  {
    code: "01 / UPLOAD & GUARDRAILS",
    title: "Column-Aware Parsing + Rule 3 OCR Rescue",
    detail:
      "Every uploaded PDF or DOCX (up to 10 MB, 10 pages) is streamed safely and flattened into single-column reading order via bounding-box column detection. Image-only or Canva PDFs (< 50 extractable words/page) automatically trigger Rule 3 OCR rescue and begin at 0% Parseable ('ATS Invisible') so your Before -> After gain is 100% genuine.",
  },
  {
    code: "02 / RULE 2 + RULE 1 + CHRONOLOGY",
    title: "Allowlist Spacing Repair & Career-Track Alignment",
    detail:
      "Missing spaces around '&', '(', ')', and '/' are repaired deterministically while protecting URLs, dates, and industry allowlist tokens (P&L, R&D, UI/UX, CI/CD, B2B/B2C, 24/7, UAE/GCC). Overlapping 'Present' roles, summary-vs-timeline gaps, off-track links (like GitHub on non-tech CVs), and non-GCC contact headers are flagged cleanly without silent deletions.",
  },
  {
    code: "03 / HITL LOOP",
    title: "Human-in-the-Loop (HITL) Clarification Modal",
    detail:
      "Ambiguities are never guessed. You confirm your target career track, end dates for overlapping roles, optional skill chips (unapproved suggestions are never injected), GCC phone/location or 'Open to Immediate Relocation to UAE / GCC' tag, LinkedIn Keep/Update/Hide choice, and optional verified impact numbers (or skip safely with truthful operational scope phrasing).",
  },
  {
    code: "04 / RULE 7 ENTITY LOCK",
    title: "Immutable Entity Lock",
    detail:
      "Your verified full name, phone number, email, location, company names, and university names are stored in a server-locked facts object and re-injected in Python after every transformation. No AI rewrite can alter your contact details or invent employers.",
  },
  {
    code: "05 / FINAL_QA",
    title: "Automated pypdf Highlight Test & Watermark-Free Exports",
    detail:
      "Before any CV reaches READY state, FLEXIR.AI parses the rendered PDF bytes back through pypdf to prove: (1) >95% selectable text layer with zero embedded images, (2) canonical single-column section order, (3) zero spacing violations, (4) zero spellcheck errors against a domain-seeded dictionary, and (5) 100% character match against locked facts. Export clean single-column PDF (DejaVuSans Unicode) or native Word-styled DOCX with zero watermarks.",
  },
  {
    code: "06 / SCORE & FIX-TO-BOOST",
    title: "Genuine 6-Dimension Before -> After Score",
    detail:
      "Scored transparently across Hard Skill/Keyword Match (35%, placement-weighted 3x Headline / 2x Summary / 1.5x Skills / 1x Bullets with stuffing cap), Parseability (20%), Job Title Alignment (15%), Chronology (10%), Quantified Impact (10%), and Completeness (10%). Open deductions render as clickable Fix-to-Boost cards.",
  },
  {
    code: "07 / FULL APPLICATION WORKBENCH",
    title: "Match, Direct Manager ID, STAR Cover Letter & Career Vault",
    detail:
      "Beyond /ats-check, FLEXIR.AI matches live GCC vacancies (/match & /dashboard), identifies direct hiring managers with DNS MX and email verification + Gmail compose handoff, generates 1-page STAR Cover Letters with strict photo_mode enforcement, runs Voice Mock Interviews (/simulator), and stores everything in your private Lifelong Career Profile (/profile).",
  },
];

export default function HowItWorksPage() {
  return (
    <div className="ledger-shell min-h-screen flex flex-col">
      <PublicHeader activePath="/how-it-works" />

      <main className="flex-1 mx-auto w-full max-w-5xl px-4 py-10 sm:px-6 sm:py-14 space-y-10">
        <div className="space-y-3 border-b hairline pb-7">
          <span className="inline-flex items-center rounded-control border border-[var(--accent-brass)]/40 bg-[var(--accent-brass)]/10 px-3 py-1 font-mono text-[11px] font-bold text-[var(--accent-brass)]">
            Deterministic Verification + Human Control
          </span>
          <h1 className="font-display text-4xl leading-tight text-[var(--ink-primary)] sm:text-5xl">
            How FLEXIR.AI Turns Raw CVs Into{" "}
            <span className="italic text-[var(--accent-brass)]">Highlight-Tested Applications</span>
          </h1>
          <p className="max-w-3xl text-sm sm:text-base leading-relaxed text-[var(--ink-muted)]">
            Every step of the FLEXIR.AI pipeline is inspectable: deterministic Python guardrails
            protect your factual identity while giving you full editorial control before anything
            reaches a recruiter or hiring manager.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4">
          {PIPELINE_STEPS.map((step) => (
            <section
              key={step.code}
              className="ledger-panel rounded-panel p-5 sm:p-6 space-y-2"
            >
              <div className="font-mono text-[11px] font-bold text-[var(--accent-brass)]">
                {step.code}
              </div>
              <h2 className="text-lg font-bold text-[var(--ink-primary)]">{step.title}</h2>
              <p className="text-sm leading-relaxed text-[var(--ink-muted)]">{step.detail}</p>
            </section>
          ))}
        </div>

        <section className="ledger-panel rounded-panel p-6 sm:p-7 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <h2 className="text-lg font-bold text-[var(--ink-primary)]">
              Test the 8-Rule ATS Engine on your own CV
            </h2>
            <p className="text-xs text-[var(--ink-muted)]">
              Free audit, interactive HITL clarification, and watermark-free PDF/DOCX downloads.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <Link href="/match" className="slate-ghost">
              Try 60s Job Match
            </Link>
            <Link href="/ats-check" className="brass-cta">
              Open /ats-check
            </Link>
          </div>
        </section>
      </main>

      <PublicFooter activePath="/how-it-works" />
    </div>
  );
}
