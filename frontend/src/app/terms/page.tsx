import React from "react";
import Link from "next/link";
import Logo from "@/components/Logo";

export const metadata = {
  title: "Terms of Service | FLEXIR.AI",
  description: "Terms of Service for FLEXIR.AI UAE & GCC AI Career Co-Pilot.",
};

export default function TermsPage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 selection:bg-emerald-500 selection:text-white flex flex-col">
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-4xl mx-auto px-4 py-3.5 flex items-center justify-between">
          <Link href="/match" className="inline-flex items-center">
            <Logo size="md" variant="light" />
          </Link>
          <div className="flex items-center gap-4 text-xs font-semibold">
            <Link href="/privacy" className="text-slate-300 hover:text-white transition-colors">
              Privacy Policy
            </Link>
            <Link href="/refund" className="text-slate-300 hover:text-white transition-colors">
              Refund Policy
            </Link>
            <Link
              href="/login"
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-white transition-colors"
            >
              Sign In
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-4xl mx-auto w-full px-4 py-10 sm:py-14 space-y-8">
        <div className="space-y-2 border-b border-slate-800 pb-6">
          <span className="inline-flex items-center px-3 py-1 rounded-full bg-blue-950/70 border border-blue-800/80 text-blue-300 text-[11px] font-bold">
            UAE &amp; GCC Platform Terms
          </span>
          <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-white">Terms of Service</h1>
          <p className="text-xs text-slate-400">Effective Date: December 2026 • Governed by the Laws of the United Arab Emirates</p>
        </div>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">1. Service Scope</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            FLEXIR.AI provides AI-assisted resume optimization, white-label PDF/DOCX document generation, interview simulation, and hiring manager intelligence for candidates targeting UAE, GCC, and international opportunities. FLEXIR.AI is a career preparation tool and does not guarantee job placement or interview selection.
          </p>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">2. Candidate Accuracy &amp; Acceptable Use</h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-300">
            <li>You are responsible for reviewing and confirming the factual accuracy of your generated CV, cover letter, and experience claims prior to submitting any job application.</li>
            <li>Outreach drafts prepared by FLEXIR.AI are intended for legitimate, targeted job applications and must not be used for bulk spam or unlawful solicitation.</li>
            <li>You agree not to abuse, reverse-engineer, or bypass platform rate limits, authentication gates, or credit controls.</li>
          </ul>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">3. Credits, Pricing &amp; Refunds</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            New accounts receive 1 complimentary job application unlock (0 AED). Subsequent Single Unlocks (10 AED), Bundle + UAE Line Manager Add-On (20 AED), Wallet Top-Ups (25 AED / 50 AED), and Pro Unlimited Monthly plans (99 AED/mo) are billed via <strong>Dodo Payments</strong> (Merchant of Record), <strong>Stripe</strong>, or <strong>Tap Payments</strong> (+ 1.50 AED gateway fee where applicable). Purchases are protected by our 7-day refund policy; see our{" "}
            <Link href="/refund" className="text-blue-400 hover:underline">
              Refund &amp; Cancellation Policy
            </Link>
            .
          </p>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">4. Intellectual Property &amp; Governing Law</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            You retain full ownership of your personal career history and all white-label CV and Cover Letter files exported from FLEXIR.AI. These Terms are governed by the laws of the United Arab Emirates. Questions may be directed to{" "}
            <a href="mailto:chefanshid@gmail.com" className="text-blue-400 hover:underline">
              chefanshid@gmail.com
            </a>
            .
          </p>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-6 text-center text-xs text-slate-500">
        <div className="max-w-4xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <span>FLEXIR.AI • UAE &amp; GCC AI Career Co-Pilot</span>
          <div className="flex items-center gap-4">
            <Link href="/match" className="hover:text-slate-300 transition-colors">
              Instant Match
            </Link>
            <Link href="/privacy" className="hover:text-slate-300 transition-colors">
              Privacy Policy
            </Link>
            <Link href="/terms" className="text-slate-300 font-semibold">
              Terms of Service
            </Link>
            <Link href="/refund" className="hover:text-slate-300 transition-colors">
              Refund Policy
            </Link>
            <Link href="/about" className="hover:text-slate-300 transition-colors">
              About
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
