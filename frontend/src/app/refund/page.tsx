import React from "react";
import Link from "next/link";
import Logo from "@/components/Logo";

export const metadata = {
  title: "Refund & Cancellation Policy | FLEXIR.AI",
  description: "7-Day Refund and Cancellation Policy and AED Pricing Tiers for FLEXIR.AI.",
};

export default function RefundPolicyPage() {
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
            <Link href="/privacy" className="text-slate-300 hover:text-white transition-colors">
              Privacy Policy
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
            7-Day Refund &amp; Cancellation Guarantee
          </span>
          <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-white">
            Refund &amp; Cancellation Policy
          </h1>
          <p className="text-xs text-slate-400">
            Effective Date: December 2026 • Governed by UAE Commercial &amp; Digital Consumer Standards
          </p>
        </div>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">1. 7-Day Satisfaction Guarantee</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Every paid purchase on FLEXIR.AI is backed by a clear <strong>7-day refund and cancellation window</strong>. If you experience technical issues, accidental duplicate billing, unconsumed wallet credits, or unverifiable contact unlock data, you may request a full refund within 7 calendar days of the transaction date.
          </p>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">2. Transparent AED Digital Service Pricing</h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-300">
            <li><strong>First Application Pack:</strong> 0 AED (1st tailored CV, STAR Cover Letter, Interview Prep Pack, and Company Brief included free).</li>
            <li><strong>Single Application Unlock:</strong> 10 AED (+ 1.50 AED payment processing fee) with 1 free 30-day revision.</li>
            <li><strong>Application Unlock + UAE Line Manager Add-On Bundle:</strong> 20 AED (+ 1.50 AED fee) or +10 AED standalone manager add-on.</li>
            <li><strong>Wallet Credit Top-Ups:</strong> 25 AED (25 Credits) or 50 AED (55 Bonus Credits) (+ 1.50 AED fee).</li>
            <li><strong>Pro Unlimited Monthly Subscription:</strong> 99 AED / month for unlimited application packs and 20 Line Manager contact unlocks per month.</li>
          </ul>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">3. Subscriptions &amp; Wallet Credits</h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-300">
            <li>Monthly <strong>Pro Unlimited (99 AED/mo)</strong> subscriptions can be cancelled at any time before the next billing cycle with zero cancellation fees, and remain eligible for a full refund within 7 days of initial activation if no bulk export abuse has occurred.</li>
            <li>Unused wallet top-up credits (25 AED / 50 AED) are refundable in full within 7 days of purchase, and bounced Line Manager unlocks are automatically eligible for instant credit restoration via the in-app Support &amp; Dispute Ticket flow.</li>
          </ul>
        </section>

        <section className="space-y-3 bg-slate-900/70 border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold text-white">4. How to Request a Refund</h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Payments processed via <strong>Dodo Payments</strong> (our Merchant of Record), <strong>Stripe</strong>, or <strong>Tap Payments</strong> can be refunded to the original payment method within 3-5 business days. Send your account email and transaction ID to{" "}
            <a href="mailto:chefanshid@gmail.com" className="text-emerald-400 hover:underline">
              chefanshid@gmail.com
            </a>{" "}
            or open a Support Ticket inside your Dashboard.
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
            <Link href="/terms" className="hover:text-slate-300 transition-colors">
              Terms of Service
            </Link>
            <Link href="/privacy" className="hover:text-slate-300 transition-colors">
              Privacy Policy
            </Link>
            <Link href="/refund" className="text-slate-300 font-semibold">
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
