import React from "react";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";

export const metadata = {
  title: "Refund & Cancellation Policy | FLEXIR.AI",
  description: "7-Day Refund and Cancellation Policy and AED Pricing Tiers for FLEXIR.AI.",
};

export default function RefundPolicyPage() {
  return (
    <div className="ledger-shell min-h-screen flex flex-col">
      <PublicHeader activePath="/refund" />

      <main className="flex-1 mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14 space-y-6">
        <div className="space-y-2 border-b hairline pb-6">
          <span className="inline-flex items-center rounded-control border border-[var(--status-verified)]/40 bg-[var(--status-verified)]/10 px-3 py-1 font-mono text-[11px] font-bold text-[var(--status-verified)]">
            7-Day Refund &amp; Cancellation Guarantee
          </span>
          <h1 className="font-display text-4xl text-[var(--ink-primary)] sm:text-5xl">
            Refund &amp; Cancellation Policy
          </h1>
          <p className="font-mono text-xs text-[var(--ink-muted)]">
            Effective Date: December 2026 · Governed by UAE Commercial &amp; Digital Consumer Standards
          </p>
        </div>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            1. 7-Day Satisfaction Guarantee
          </h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            Every paid purchase on FLEXIR.AI is backed by a clear{" "}
            <strong className="text-[var(--ink-primary)]">
              7-day refund and cancellation window
            </strong>
            . If you experience technical issues, accidental duplicate billing, unconsumed wallet
            credits, or unverifiable contact unlock data, you may request a full refund within 7
            calendar days of the transaction date.
          </p>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            2. Transparent AED Digital Service Pricing
          </h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-[var(--ink-muted)]">
            <li>
              <strong className="text-[var(--ink-primary)]">First Application Pack:</strong> 0 AED
              (1st tailored CV, STAR Cover Letter, Interview Prep Pack, and Company Brief included
              free).
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">Single Application Unlock:</strong> 10
              AED (+ 1.50 AED payment processing fee) with 1 free 30-day revision.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">
                Application Unlock + UAE Line Manager Add-On Bundle:
              </strong>{" "}
              20 AED (+ 1.50 AED fee) or +10 AED standalone manager add-on.
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">
                3-Pack Visa Sprint / Wallet Credit Top-Ups:
              </strong>{" "}
              25 AED (30 Visa Sprint credits / 25 Top-up credits) or 50 AED (55 Bonus Credits) (+
              1.50 AED fee).
            </li>
            <li>
              <strong className="text-[var(--ink-primary)]">
                Pro Unlimited Monthly Subscription:
              </strong>{" "}
              99 AED / month for unlimited application packs and 20 Line Manager contact unlocks
              per month.
            </li>
          </ul>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            3. Subscriptions &amp; Wallet Credits
          </h2>
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-[var(--ink-muted)]">
            <li>
              Monthly <strong className="text-[var(--ink-primary)]">Pro Unlimited (99 AED/mo)</strong>{" "}
              subscriptions can be cancelled at any time before the next billing cycle with zero
              cancellation fees, and remain eligible for a full refund within 7 days of initial
              activation if no bulk export abuse has occurred.
            </li>
            <li>
              Unused wallet top-up credits (25 AED / 50 AED) are refundable in full within 7 days
              of purchase, and bounced Line Manager unlocks are automatically eligible for instant
              credit restoration via the in-app Support &amp; Dispute Ticket flow.
            </li>
          </ul>
        </section>

        <section className="ledger-panel rounded-panel p-6 space-y-3">
          <h2 className="text-lg font-bold text-[var(--ink-primary)]">
            4. How to Request a Refund
          </h2>
          <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
            Payments processed via{" "}
            <strong className="text-[var(--ink-primary)]">Dodo Payments</strong> (our Merchant of
            Record), <strong className="text-[var(--ink-primary)]">Paddle</strong>,{" "}
            <strong className="text-[var(--ink-primary)]">Stripe</strong>, or{" "}
            <strong className="text-[var(--ink-primary)]">Tap Payments</strong> can be refunded to
            the original payment method within 3-5 business days. Send your account email and
            transaction ID to{" "}
            <a
              href="mailto:flexirjobsuae@gmail.com"
              className="text-[var(--accent-brass)] hover:underline"
            >
              flexirjobsuae@gmail.com
            </a>{" "}
            or open a Support Ticket inside your Dashboard.
          </p>
        </section>
      </main>

      <PublicFooter activePath="/refund" />
    </div>
  );
}
