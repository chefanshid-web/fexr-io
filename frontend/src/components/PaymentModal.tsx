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
    .filter((id) => (restrictToAllowed ? true : id !== "tier_contact_1" && id !== "tier_cv_download_10"))
    .filter((id) => Boolean(PRICING_TIERS_CLIENT[id]));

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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 animate-in fade-in duration-200" role="dialog" aria-modal="true" aria-label={title}>
      <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl border border-gray-100 space-y-5 animate-in slide-in-from-bottom-4 duration-300 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-gray-100 pb-3">
          <div className="flex items-center gap-2.5">
            <LogoIcon size={24} />
            <div>
              <h3 className="text-base font-bold text-gray-900">{title}</h3>
              <p className="text-xs text-gray-500 mt-0.5">FLEXIR.AI · GCC Localized Pricing (AED) · Instant Activation</p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close payment dialog"
            autoFocus
            className="text-gray-400 hover:text-gray-700 font-bold p-1 hover:scale-105 active:scale-95 transition-transform"
          >
            ✕
          </button>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-xs p-3 rounded-lg flex items-center justify-between">
            <span>{error}</span>
            <button onClick={() => setError("")} className="font-bold ml-2">✕</button>
          </div>
        )}

        {/* Tiers List */}
        <div className="space-y-2.5">
          <label className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
            Select Your Plan or Credit Tier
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
                    className={`relative p-3.5 rounded-xl border-2 cursor-pointer transition-all ${
                      isSelected
                        ? "border-blue-600 bg-blue-50/60 shadow-sm"
                        : "border-gray-200 hover:border-gray-300 bg-white"
                    }`}
                  >
                    {tier.badge && (
                      <span className="absolute -top-2 right-2 bg-gradient-to-r from-amber-500 to-orange-500 text-white text-[9px] font-black px-2 py-0.5 rounded-full shadow-sm">
                        {tier.badge}
                      </span>
                    )}
                    <div className="flex items-baseline justify-between">
                      <div className="text-xs font-bold text-gray-900">{tier.name}</div>
                      <div className="text-sm font-black text-blue-600">{tier.priceAed} AED</div>
                    </div>
                    <p className="text-[10px] text-gray-500 mt-1 leading-snug">{tier.description}</p>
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
            className={`p-3 rounded-xl border-2 cursor-pointer transition-all flex items-center justify-between ${
              selectedTier === "tier_contact_1"
                ? "border-purple-600 bg-purple-50/60 shadow-sm"
                : "border-gray-200 hover:border-gray-300 bg-gray-50/50"
            }`}
          >
            <div>
              <div className="text-xs font-bold text-gray-900 flex items-center gap-1.5">
                <span>UAE Line Manager Add-On Only</span>
              </div>
              <p className="text-[10px] text-gray-500 mt-0.5">Direct unlock for Department Head LinkedIn, Email &amp; Outreach Script</p>
            </div>
            <div className="text-sm font-black text-purple-600">+10 AED</div>
          </div>
          )}
        </div>

        {/* Selected Tier Summary with 1.50 AED Gateway Fee */}
        <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-1.5 text-xs">
          <div className="flex items-center justify-between text-gray-600">
            <span>Selected Package ({currentTier.name}):</span>
            <span className="font-bold text-gray-900">{currentTier.priceAed.toFixed(2)} AED</span>
          </div>
          <div className="flex items-center justify-between text-gray-500 text-[11px]">
            <span>Payment Processing Fee:</span>
            <span className="font-semibold">+{GATEWAY_FEE_AED.toFixed(2)} AED</span>
          </div>
          <div className="border-t border-slate-200 pt-1.5 flex items-center justify-between">
            <div>
              <span className="text-gray-700 font-bold">Total Due:</span>{" "}
              <span className="font-extrabold text-gray-900 text-sm">{totalWithFee} AED</span>
            </div>
            <div className="text-gray-600 font-medium text-[11px]">
              {currentTier.id === "tier_unlimited" ? (
                <span>Unlimited Vacancies + 20 Contacts/mo</span>
              ) : currentTier.id === "tier_cv_download_10" ? (
                <span>One-time CV export · unlimited PDF downloads</span>
              ) : currentTier.id === "tier_contact_1" ? (
                <span>1 Contact Credit</span>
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
        <div className="space-y-2.5 pt-1">
          <button
            onClick={() => handleCheckout("dodo")}
            disabled={loadingProvider !== null}
            className="w-full py-3 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-400 text-white rounded-xl text-xs font-bold shadow-md hover:scale-[1.01] active:scale-[0.99] transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            {loadingProvider === "dodo" ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                <span>Connecting to Dodo Payments...</span>
              </>
            ) : (
              <span>Pay {totalWithFee} AED with Card / Apple Pay / Google Pay (Dodo Payments)</span>
            )}
          </button>

          <button
            onClick={() => handleCheckout("stripe")}
            disabled={loadingProvider !== null}
            className="w-full py-3 px-4 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-xl text-xs font-bold shadow-md hover:scale-[1.01] active:scale-[0.99] transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            {loadingProvider === "stripe" ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                <span>Connecting to Stripe...</span>
              </>
            ) : (
              <span>Pay {totalWithFee} AED with Card / Apple Pay (Stripe)</span>
            )}
          </button>

          <button
            onClick={() => handleCheckout("tap")}
            disabled={loadingProvider !== null}
            className="w-full py-3 px-4 bg-emerald-600 hover:bg-emerald-700 disabled:bg-emerald-400 text-white rounded-xl text-xs font-bold shadow-md hover:scale-[1.01] active:scale-[0.99] transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            {loadingProvider === "tap" ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                <span>Connecting to Tap Payments...</span>
              </>
            ) : (
              <span>Pay {totalWithFee} AED with GCC Card / Mada / KNET (Tap)</span>
            )}
          </button>
        </div>

        <p className="text-[10px] text-center text-gray-400">
          256-Bit SSL Encrypted GCC Gateway · Cancel or refund within 7 days
        </p>
      </div>
    </div>
  );
}
