// frontend/src/components/PaymentModal.tsx
"use client";

import React, { useEffect, useState } from "react";
import { api, PaymentProvider, PlanType } from "@/lib/api";
import { LogoIcon } from "@/components/Logo";

export interface PricingTierConfig {
  id: string;
  name: string;
  priceAed: number;
  plan_type: PlanType;
  vacancy_credits: number;
  contact_credits: number;
  badge?: string;
  highlight?: boolean;
  description: string;
}

export const GATEWAY_FEE_AED = 1.5;

export const PRICING_TIERS_CLIENT: Record<string, PricingTierConfig> = {
  tier_cv_download_10: {
    id: "tier_cv_download_10",
    name: "CV Download Unlock",
    priceAed: 10,
    plan_type: "starter",
    vacancy_credits: 0,
    contact_credits: 0,
    badge: "One-time",
    description:
      "Export your FLEXIR CV as PDF. Viewing stays free — this unlocks unlimited downloads.",
  },
  tier_single_unlock_10: {
    id: "tier_single_unlock_10",
    name: "Single Job Unlock",
    priceAed: 10,
    plan_type: "starter",
    vacancy_credits: 10,
    contact_credits: 0,
    description: "1 full application bundle (Tailored ATS CV, Cover Letter, Prep Pack & Direct Apply Link)",
  },
  tier_bundle_with_manager_20: {
    id: "tier_bundle_with_manager_20",
    name: "Job Unlock + UAE Line Manager Add-On",
    priceAed: 20,
    plan_type: "starter",
    vacancy_credits: 10,
    contact_credits: 1,
    badge: "Best Value Bundle",
    highlight: true,
    description: "10 AED Job Unlock + 10 AED UAE Department Head LinkedIn, Email & Outreach Script",
  },
  tier_visa_sprint_3_25: {
    id: "tier_visa_sprint_3_25",
    name: "3 Application Packs (Visa Sprint)",
    priceAed: 25,
    plan_type: "starter",
    vacancy_credits: 30,
    contact_credits: 0,
    badge: "Best Value · 3 Packs",
    highlight: true,
    description:
      "3 full application packs (30 non-expiring credits) matched to the 25 AED top-up — zero stranded balance.",
  },
  topup_25: {
    id: "topup_25",
    name: "Wallet Top-up (25 Credits)",
    priceAed: 25,
    plan_type: "starter",
    vacancy_credits: 25,
    contact_credits: 0,
    badge: "Save Processing Fees",
    description: "25 AED (25 Credits) - Pay gateway fee once and unlock jobs smoothly",
  },
  topup_50: {
    id: "topup_50",
    name: "Power Top-up (55 Credits)",
    priceAed: 50,
    plan_type: "starter",
    vacancy_credits: 55,
    contact_credits: 0,
    badge: "+5 Bonus Credits",
    description: "50 AED for 55 Credits (Save 10% across subsequent applications)",
  },
  tier_unlimited: {
    id: "tier_unlimited",
    name: "Unlimited Monthly",
    priceAed: 99,
    plan_type: "pro_monthly",
    vacancy_credits: 0,
    contact_credits: 20,
    badge: "Pro Unlimited",
    description: "Unlimited job applications + 20 Line Manager Unlocks every month",
  },
  tier_contact_1: {
    id: "tier_contact_1",
    name: "UAE Line Manager Add-On",
    priceAed: 10,
    plan_type: "starter",
    vacancy_credits: 0,
    contact_credits: 1,
    description: "Direct access to UAE Hiring Manager LinkedIn, Work Email & Outreach Script",
  },
};

interface PaymentModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultTier?: string;
  title?: string;
  applicationId?: string | null;
  addManager?: boolean;
  returnPath?: string | null;
  /** Restrict the visible plans, e.g. ["tier_cv_download_10"] for a CV-only purchase. */
  allowedTiers?: string[] | null;
  /** Fired before the provider redirect so callers can persist pending intent. */
  onPaymentStart?: () => void;
  onSuccess?: () => void;
}

export default function PaymentModal({
  isOpen,
  onClose,
  defaultTier = "tier_single_unlock_10",
  title = "Unlock Application or Add Wallet Credits",
  applicationId = null,
  addManager = false,
  returnPath = null,
  allowedTiers = null,
  onPaymentStart,
  onSuccess,
}: PaymentModalProps) {
  const [selectedTier, setSelectedTier] = useState<string>(defaultTier);
  const [loadingProvider, setLoadingProvider] = useState<PaymentProvider | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (isOpen && defaultTier && PRICING_TIERS_CLIENT[defaultTier]) {
      setSelectedTier(defaultTier);
    }
  }, [isOpen, defaultTier]);

  // Close on ESC + lock background scroll while open (never mid-checkout).
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && loadingProvider === null) {
        onClose();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen, loadingProvider, onClose]);

  if (!isOpen) return null;

  const currentTier = PRICING_TIERS_CLIENT[selectedTier] || PRICING_TIERS_CLIENT.tier_single_unlock_10;
  const totalWithFee = (currentTier.priceAed + GATEWAY_FEE_AED).toFixed(2);
  const restrictToAllowed = Boolean(allowedTiers && allowedTiers.length > 0);
  const visibleTiers = (restrictToAllowed ? allowedTiers! : Object.keys(PRICING_TIERS_CLIENT))
    .filter((id) =>
      restrictToAllowed
        ? true
        : id !== "tier_contact_1" && id !== "tier_cv_download_10" && id !== "topup_25"
    )
    .filter((id) => Boolean(PRICING_TIERS_CLIENT[id]));

  const deliverablesForTier = (() => {
    if (currentTier.id === "tier_cv_download_10") {
      return [
        "Lifetime PDF downloads of your master FLEXIR CV",
        "Text-pure 1-column ATS layout with zero graphic clutter",
      ];
    }
    if (currentTier.id === "tier_contact_1") {
      return [
        "1 UAE Hiring Lead lookup (LinkedIn query + domain MX check)",
        "Humanized intro email + Day-3 follow-up with Review & Send in Gmail",
      ];
    }
    if (currentTier.id === "tier_visa_sprint_3_25") {
      return [
        "3 non-expiring Application Packs (10 credits per pack, zero leftover balance)",
        "Tailored 1-col ATS CV + Photo STAR Cover Letter (PDF & DOCX) + Interview Prep",
        "Company portal apply URL + optional 1-free 30-day revision per pack",
      ];
    }
    return [
      "Tailored 1-column text-pure ATS CV + Photo STAR Cover Letter (PDF & DOCX)",
      "Interview prep Q&A + direct company portal apply link",
      currentTier.contact_credits > 0
        ? `Includes ${currentTier.contact_credits} Line Manager outreach unlock(s)`
        : "Credits never expire",
    ];
  })();

  const handleCheckout = async (provider: PaymentProvider) => {
    setError("");
    setLoadingProvider(provider);

    try {
      if (onPaymentStart) onPaymentStart();
      const payload = {
        plan_type: currentTier.plan_type,
        provider,
        amount: currentTier.priceAed,
        currency: "AED",
        credits: currentTier.vacancy_credits,
        purchase_tier: currentTier.id,
        application_id: applicationId || null,
        add_manager: Boolean(
          addManager ||
            currentTier.id === "tier_bundle_with_manager_20" ||
            currentTier.id === "tier_contact_1"
        ),
        return_path: returnPath || null,
      };

      const res = await api.createCheckout(payload);
      if (res?.checkout_url) {
        window.location.href = res.checkout_url;
      } else {
        setError(
          "Payment link could not be generated. Please try again, or contact support if this persists."
        );
      }
    } catch (err) {
      console.error("Checkout session failed:", err);
      setError(err instanceof Error ? err.message : "Payment initialization failed. Please try again.");
    } finally {
      setLoadingProvider(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--surface-base)]/80 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="ledger-panel rounded-panel max-w-lg w-full p-6 shadow-2xl border hairline space-y-5 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between border-b hairline pb-3">
          <div className="flex items-center gap-2.5">
            <LogoIcon size={24} />
            <div>
              <h3 className="text-base font-bold text-[var(--ink-primary)]">{title}</h3>
              <p className="font-mono text-[11px] text-[var(--ink-muted)] mt-0.5">
                FLEXIR.AI · GCC Pricing (AED) · Non-Expiring Credits
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close payment dialog"
            autoFocus
            className="text-[var(--ink-muted)] hover:text-[var(--ink-primary)] font-bold p-1 transition-colors cursor-pointer"
          >
            ✕
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="border border-[var(--status-critical)]/45 bg-[var(--status-critical)]/10 text-[var(--ink-primary)] text-xs p-3 rounded-control flex items-center justify-between"
          >
            <span>{error}</span>
            <button type="button" onClick={() => setError("")} className="font-bold ml-2 text-[var(--status-critical)]">
              ✕
            </button>
          </div>
        )}

        {/* Tiers List */}
        <div className="space-y-2.5">
          <label className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            Select Your Plan or Sprint Pack
          </label>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {visibleTiers
              .map((id) => [id, PRICING_TIERS_CLIENT[id]] as const)
              .map(([id, tier]) => {
                const isSelected = selectedTier === id;
                return (
                  <div
                    key={id}
                    role="button"
                    tabIndex={0}
                    aria-pressed={isSelected}
                    onClick={() => setSelectedTier(id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setSelectedTier(id);
                      }
                    }}
                    className={`relative p-3.5 rounded-panel border cursor-pointer transition-all ${
                      isSelected
                        ? "border-[var(--accent-brass)] bg-[var(--accent-brass)]/10"
                        : "hairline bg-[var(--surface-recessed)] hover:border-[var(--ink-muted)]/40"
                    }`}
                  >
                    {tier.badge && (
                      <span className="absolute -top-2 right-2 bg-[var(--accent-brass)] text-[var(--surface-base)] font-mono text-[9px] font-bold px-2 py-0.5 rounded-control">
                        {tier.badge}
                      </span>
                    )}
                    <div className="flex items-baseline justify-between gap-2">
                      <div className="text-xs font-bold text-[var(--ink-primary)]">{tier.name}</div>
                      <div className="font-mono text-sm font-bold text-[var(--accent-brass)] tabular-nums shrink-0">
                        {tier.priceAed} AED
                      </div>
                    </div>
                    <p className="text-[11px] text-[var(--ink-muted)] mt-1 leading-snug">{tier.description}</p>
                  </div>
                );
              })}
          </div>

          {/* Quick Line Manager Add-On Option */}
          {!restrictToAllowed && (
            <div
              role="button"
              tabIndex={0}
              aria-pressed={selectedTier === "tier_contact_1"}
              onClick={() => setSelectedTier("tier_contact_1")}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setSelectedTier("tier_contact_1");
                }
              }}
              className={`p-3 rounded-panel border cursor-pointer transition-all flex items-center justify-between gap-3 ${
                selectedTier === "tier_contact_1"
                  ? "border-[var(--accent-brass)] bg-[var(--accent-brass)]/10"
                  : "hairline bg-[var(--surface-recessed)] hover:border-[var(--ink-muted)]/40"
              }`}
            >
              <div>
                <div className="text-xs font-bold text-[var(--ink-primary)]">
                  UAE Line Manager Add-On Only
                </div>
                <p className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                  Direct unlock for Department Head LinkedIn, Domain Email &amp; Outreach Script
                </p>
              </div>
              <div className="font-mono text-sm font-bold text-[var(--accent-brass)] tabular-nums shrink-0">
                +10 AED
              </div>
            </div>
          )}
        </div>

        {/* Included Deliverables Before Checkout */}
        <div className="ledger-recessed rounded-control border hairline p-3 space-y-1.5">
          <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--status-verified)]">
            Included Before Checkout
          </div>
          <ul className="space-y-1 text-[11px] text-[var(--ink-muted)]">
            {deliverablesForTier.map((item) => (
              <li key={item} className="flex items-start gap-2">
                <span className="text-[var(--status-verified)] font-bold">✓</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        {/* Selected Tier Summary with 1.50 AED Gateway Fee */}
        <div className="ledger-recessed border hairline rounded-control p-3 space-y-1.5 text-xs">
          <div className="flex items-center justify-between text-[var(--ink-muted)]">
            <span>Selected Package ({currentTier.name}):</span>
            <span className="font-mono font-bold text-[var(--ink-primary)] tabular-nums">
              {currentTier.priceAed.toFixed(2)} AED
            </span>
          </div>
          <div className="flex items-center justify-between text-[var(--ink-muted)] text-[11px]">
            <span>Payment Processing Fee:</span>
            <span className="font-mono font-semibold tabular-nums">+{GATEWAY_FEE_AED.toFixed(2)} AED</span>
          </div>
          <div className="border-t hairline pt-1.5 flex items-center justify-between gap-2">
            <div>
              <span className="text-[var(--ink-muted)] font-bold">Total Due:</span>{" "}
              <span className="font-mono font-extrabold text-[var(--ink-primary)] text-sm tabular-nums">
                {totalWithFee} AED
              </span>
            </div>
            <div className="font-mono text-[var(--status-verified)] font-medium text-[11px] tabular-nums">
              {currentTier.id === "tier_unlimited" ? (
                <span>Unlimited Packs + 20 Contacts/mo</span>
              ) : currentTier.id === "tier_cv_download_10" ? (
                <span>One-time CV export · unlimited PDF downloads</span>
              ) : currentTier.id === "tier_contact_1" ? (
                <span>1 Contact Credit</span>
              ) : currentTier.id === "tier_visa_sprint_3_25" ? (
                <span>30 Credits = 3 Full Packs</span>
              ) : (
                <span>
                  {currentTier.vacancy_credits} Credits
                  {currentTier.contact_credits > 0 && ` + ${currentTier.contact_credits} Line Manager`}
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Payment Buttons */}
        <div className="space-y-2 pt-1">
          <button
            type="button"
            onClick={() => handleCheckout("dodo")}
            disabled={loadingProvider !== null}
            className="brass-cta w-full justify-center py-3 text-xs"
          >
            {loadingProvider === "dodo" ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
                <span>Connecting to Dodo Payments...</span>
              </>
            ) : (
              <span>Pay {totalWithFee} AED with Card / Apple Pay / Google Pay (Dodo)</span>
            )}
          </button>

          <button
            type="button"
            onClick={() => handleCheckout("stripe")}
            disabled={loadingProvider !== null}
            className="slate-ghost w-full justify-center py-2.5 text-xs"
          >
            {loadingProvider === "stripe" ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
                <span>Connecting to Stripe...</span>
              </>
            ) : (
              <span>Pay {totalWithFee} AED with Card / Apple Pay (Stripe)</span>
            )}
          </button>

          <button
            type="button"
            onClick={() => handleCheckout("tap")}
            disabled={loadingProvider !== null}
            className="slate-ghost w-full justify-center py-2.5 text-xs"
          >
            {loadingProvider === "tap" ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
                <span>Connecting to Tap Payments...</span>
              </>
            ) : (
              <span>Pay {totalWithFee} AED with GCC Card / Mada / KNET (Tap)</span>
            )}
          </button>
        </div>

        <p className="font-mono text-[10px] text-center text-[var(--ink-muted)]">
          256-Bit SSL Encrypted GCC Gateway · Non-expiring credits · 7-day refund policy
        </p>
      </div>
    </div>
  );
}
