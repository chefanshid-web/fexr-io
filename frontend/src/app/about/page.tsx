import React from "react";
import Link from "next/link";
import Logo from "@/components/Logo";

export const metadata = {
  title: "About | FLEXIR.AI",
  description:
    "About FLEXIR.AI, a UAE-built candidate-controlled career workbench with transparent AED pricing, white-label ATS exports, and zero CV resale.",
};

export default function AboutPage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 selection:bg-emerald-500 selection:text-white flex flex-col overflow-x-hidden">
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-4xl mx-auto px-4 py-3.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-2.5">
          <Link href="/match" className="inline-flex items-center shrink-0">
            <Logo size="md" variant="light" />
          </Link>
          <nav
            aria-label="Primary navigation"
            className="flex flex-wrap items-center gap-x-3 gap-y-2 sm:gap-4 text-xs font-semibold"
          >
            <Link href="/privacy" className="text-slate-300 hover:text-white transition-colors">
              Privacy Policy
            </Link>
            <Link href="/terms" className="text-slate-300 hover:text-white transition-colors">
              Terms of Service
            </Link>
            <Link href="/refund" className="text-slate-300 hover:text-white transition-colors">
              Refund Policy
            </Link>
            <Link
              href="/login"
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-white transition-colors shrink-0"
            >
              Sign In
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-4xl mx-auto w-full px-4 py-10 sm:py-14 space-y-8">
        <div className="space-y-3 border-b border-slate-800 pb-6">
          <span className="inline-flex items-center px-3 py-1 rounded-full bg-emerald-950/70 border border-emerald-800/80 text-emerald-300 text-[11px] font-bold">
            Built in the UAE • Candidate-Controlled
          </span>
          <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-white">
            About FLEXIR.AI
          </h1>
          <p className="text-sm sm:text-base text-slate-300 leading-relaxed max-w-2xl">
            FLEXIR.AI is built by a UAE-based solo builder as a transparent, candidate-controlled
            career workbench—created to replace opaque GCC job portals and generic AI-slop resumes
            with clean, grounded application materials you actually own.
          </p>
        </div>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">1. Our Mission</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Applying for roles across Dubai, Abu Dhabi, Riyadh, and the wider GCC often means
            submitting into silent portals, fighting aggressive ATS filters, or paying for bloated
            subscriptions that rewrite your career into generic filler. FLEXIR.AI gives candidates
            direct control: you bring your real experience, review every tailored document before it
            goes out, and decide when and how to reach hiring teams.
          </p>
          <p className="text-sm text-slate-300 leading-relaxed">
            Every workflow is designed for clarity and accountability—no inflated placement
            promises, no hidden recurring traps, and no black-box automation acting behind your
            back.
          </p>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">2. How It Works &amp; Trust Guarantees</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            The platform is structured around strict privacy and document-quality defaults so your
            applications stay credible and under your control:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-300">
            <li>
              <strong>100% White-Label Exports:</strong> Tailored documents export cleanly without
              FLEXIR.AI watermarks or platform branding. CVs use a text-only single-column layout
              for reliable ATS parsing, while an optional headshot is placed on the Cover Letter
              only.
            </li>
            <li>
              <strong>No CV Resale:</strong> We never sell, rent, or broker candidate resumes,
              contact details, or personal profiles to third-party advertisers or data brokers.
            </li>
            <li>
              <strong>Uploaded Resume File Not Retained:</strong> Your resume content is parsed into
              your editable profile so you can tailor applications; the original uploaded resume
              file itself is not retained.
            </li>
            <li>
              <strong>Human-Approved Gmail Compose Handoff:</strong> Outreach drafts open inside
              your own Gmail compose window for review and manual sending. No automated bulk spam is
              ever sent on your behalf.
            </li>
          </ul>
        </section>

        <section className="space-y-4 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <div className="space-y-2">
            <h2 className="text-lg font-bold text-white">3. Transparent Pricing &amp; Security</h2>
            <p className="text-sm text-slate-300 leading-relaxed">
              Start free and pay only for the exact application packs you need, with upfront AED
              pricing and no lock-in:
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-1">
              <div className="text-emerald-300 font-bold">0 AED</div>
              <div className="text-white font-semibold">First Application Pack Free</div>
              <p className="text-xs text-slate-400">
                1st tailored CV, Cover Letter, and interview preparation pack included at no cost.
              </p>
            </div>
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-1">
              <div className="text-emerald-300 font-bold">10 AED</div>
              <div className="text-white font-semibold">Pay-As-You-Go Single Unlock</div>
              <p className="text-xs text-slate-400">
                Single application unlock (+1.50 AED payment processing fee where applicable).
              </p>
            </div>
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-1">
              <div className="text-emerald-300 font-bold">20 AED</div>
              <div className="text-white font-semibold">Bundle + Line Manager Add-On</div>
              <p className="text-xs text-slate-400">
                Application unlock paired with Line Manager contact intelligence (+1.50 AED fee
                where applicable).
              </p>
            </div>
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-1">
              <div className="text-emerald-300 font-bold">99 AED / mo</div>
              <div className="text-white font-semibold">Pro Unlimited</div>
              <p className="text-xs text-slate-400">
                Unlimited application packs with cancel-anytime flexibility.
              </p>
            </div>
          </div>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-300 pt-1">
            <li>
              <strong>7-Day Refund Guarantee:</strong> Every paid purchase is backed by a 7-day
              refund and cancellation window.
            </li>
            <li>
              <strong>Authentication &amp; Transport Security:</strong> Protected with Google OAuth,
              HTTPS/TLS encryption in transit, and signed JWT session tokens.
            </li>
            <li>
              <strong>Secure Payment Processing:</strong> Payments are processed by{" "}
              <strong>Dodo Payments</strong> (Merchant of Record), <strong>Paddle</strong>,{" "}
              <strong>Stripe</strong>, and <strong>Tap Payments</strong>. FLEXIR.AI never stores raw
              credit or debit card numbers on its servers.
            </li>
          </ul>
        </section>

        <section className="space-y-4 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">4. Contact &amp; Support</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Questions, feedback, data requests, or refund inquiries go directly to the builder at{" "}
            <a
              href="mailto:chefanshid@gmail.com"
              className="text-emerald-400 hover:underline break-all"
            >
              chefanshid@gmail.com
            </a>
            .
          </p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-semibold">
            <Link href="/privacy" className="text-slate-300 hover:text-white transition-colors">
              Privacy Policy
            </Link>
            <Link href="/terms" className="text-slate-300 hover:text-white transition-colors">
              Terms of Service
            </Link>
            <Link href="/refund" className="text-slate-300 hover:text-white transition-colors">
              Refund Policy
            </Link>
          </div>
          <div className="pt-2">
            <Link
              href="/match"
              className="inline-flex items-center justify-center px-5 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-sm font-bold transition-colors"
            >
              Open Instant Match
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-6 text-center text-xs text-slate-500">
        <div className="max-w-4xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>FLEXIR.AI • UAE &amp; GCC AI Career Co-Pilot</span>
          <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2">
            <Link href="/about" className="text-slate-300 font-semibold">
              About
            </Link>
            <Link href="/match" className="hover:text-slate-300 transition-colors">
              Instant Match
            </Link>
            <Link href="/privacy" className="hover:text-slate-300 transition-colors">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-slate-300 transition-colors">
              Terms of Service
            </Link>
            <Link href="/refund" className="hover:text-slate-300 transition-colors">
              Refund Policy
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
