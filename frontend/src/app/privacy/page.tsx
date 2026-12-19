import React from "react";
import Link from "next/link";
import Logo from "@/components/Logo";

export const metadata = {
  title: "Privacy Policy | FLEXIR.AI",
  description: "UAE PDPL & GCC data protection and privacy policy for FLEXIR.AI.",
};

export default function PrivacyPage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 selection:bg-emerald-500 selection:text-white flex flex-col">
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-4xl mx-auto px-4 py-3.5 flex items-center justify-between">
          <Link href="/match" className="inline-flex items-center">
            <Logo size="md" variant="light" />
          </Link>
          <div className="flex items-center gap-4 text-xs font-semibold">
            <Link href="/terms" className="text-slate-300 hover:text-white transition-colors">
              Terms of Service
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
          <span className="inline-flex items-center px-3 py-1 rounded-full bg-emerald-950/70 border border-emerald-800/80 text-emerald-300 text-[11px] font-bold">
            UAE &amp; GCC Data Protection Compliance
          </span>
          <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-white">Privacy Policy</h1>
          <p className="text-xs text-slate-400">Effective Date: December 2026 • Governed by UAE Federal Decree-Law No. 45 of 2021 (PDPL)</p>
        </div>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">1. Data We Collect</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            FLEXIR.AI collects only the information needed to deliver ATS CV tailoring, interview simulation, and hiring manager intelligence:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-300">
            <li>Account identity (Gmail address for OTP or Google OAuth sign-in) and notification preferences.</li>
            <li>Candidate career data you voluntarily submit: resume content parsed into your profile, LinkedIn profile URLs, skills, target role, location, and optional profile photo. The uploaded resume file itself is not retained.</li>
            <li>Application workflow records, interview simulation transcripts, and support dispute tickets.</li>
            <li>Signup, sign-in, and page-visit events used for account operations and product measurement.</li>
          </ul>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">2. How Your Data Is Processed</h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-300">
            <li>
              <strong>White-Label Document Generation:</strong> Your CVs and Cover Letters are tailored for your applications and exported cleanly without FLEXIR.AI watermarks or platform metadata.
            </li>
            <li>
              <strong>Hiring Manager Discovery &amp; Gmail Handoff:</strong> Domain email patterns and DNS MX checks are resolved dynamically. Cold outreach drafts open in your own Gmail compose window so nothing is sent without your explicit approval.
            </li>
            <li>
              <strong>No Data Selling:</strong> We never sell or rent candidate resumes, contact details, or personal profiles to third-party advertisers or data brokers.
            </li>
            <li>
              <strong>Activity Measurement:</strong> We record successful signup/sign-in events and page paths. Anonymous page-view records expire after 90 days; account-linked activity is retained until you request account deletion. We do not store raw IP addresses or persistent anonymous visitor identifiers. Location is recorded only when available from a trusted coarse-location source; otherwise it is shown as unknown.
            </li>
            <li>
              <strong>Advertising Measurement:</strong> Reddit Pixel may receive PageVisit, SignUp, and Lead events to measure Reddit Ads. These events do not include your resume, profile fields, or photo.
            </li>
            <li>
              <strong>Administrator Access:</strong> Authorized administrators may view candidate profiles and generated application documents for support and platform operations. Access is read-only, does not impersonate the candidate, and each profile view is recorded in the activity ledger.
            </li>
          </ul>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">3. Payments &amp; Security</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Paid credit packages and subscriptions are processed by <strong>Dodo Payments</strong> (Merchant of Record), <strong>Stripe</strong>, and <strong>Tap Payments</strong> (GCC Mada, KNET, Benefit, Apple Pay, Google Pay, and cards). FLEXIR.AI never stores raw credit or debit card numbers on its servers. All traffic is protected via HTTPS/TLS and signed JWT session tokens.
          </p>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">4. Your Rights Under UAE PDPL &amp; GCC Standards</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            You may access or update your profile, and request account deactivation and deletion of linked activity records at any time. To request data export or deletion, use the{" "}
            <Link href="/settings" className="text-emerald-400 hover:underline">
              Account Settings
            </Link>{" "}
            page or contact{" "}
            <a href="mailto:chefanshid@gmail.com" className="text-emerald-400 hover:underline">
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
            <Link href="/privacy" className="text-slate-300 font-semibold">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-slate-300 transition-colors">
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
