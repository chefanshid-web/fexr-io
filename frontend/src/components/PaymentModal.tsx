// frontend/src/components/PaymentModal.tsx
"use client";

import React, { useState } from "react";
import { api, PaymentProvider, PlanType } from "@/lib/api";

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

export const PRICING_TIERS_CLIENT: Record<string, PricingTierConfig> = {
  topup_25: {
    id: "topup_25",
    name: "Wallet Top-up (25 Credits)",
    priceAed: 25,
    plan_type: "starter",
    vacancy_credits: 25,
    contact_credits: 0,
    badge: "⚡ Zero Fee",
    description: "25 AED (25 Credits) - Smooth spending with zero micro-swipe fees",
  },
  topup_50: {
    id: "topup_50",
    name: "Power Top-up (55 Credits)",
    priceAed: 50,
    plan_type: "starter",
    vacancy_credits: 55,
    contact_credits: 0,
    badge: "🎁 +5 Bonus Credits",
    highlight: true,
    description: "50 AED for 55 Credits (Save 10% on subsequent applications)",
  },
  tier_single_unlock_10: {
    id: "tier_single_unlock_10",
    name: "Single Job Unlock",
    priceAed: 10,
    plan_type: "starter",
    vacancy_credits: 10,
    contact_credits: 0,
    description: "1 full application bundle (Tailored ATS CV, Cover Letter, Prep Pack & Direct Link)",
  },
  tier_bundle_with_manager_20: {
    id: "tier_bundle_with_manager_20",
    name: "Application + UAE Line Manager",
    priceAed: 20,
    plan_type: "starter",
    vacancy_credits: 10,
    contact_credits: 1,
    badge: "🔥 Most Popular",
    description: "Full application bundle + UAE Department Head LinkedIn & Cold Outreach script",
  },
  tier_vacancy_1: {
    id: "tier_vacancy_1",
    name: "1 Vacancy",
    priceAed: 10,
    plan_type: "starter",
    vacancy_credits: 1,
    contact_credits: 0,
    description: "1 full AI application package (CV, Cover Letter, Prep Pack)",
  },
  tier_vacancy_5: {
    id: "tier_vacancy_5",
    name: "5 Vacancies",
    priceAed: 25,
    plan_type: "starter",
    vacancy_credits: 5,
    contact_credits: 0,
    description: "5 AED / job application. Tailored for active job searches",
  },
  tier_vacancy_10: {
    id: "tier_vacancy_10",
    name: "10 Vacancies + Bonus",
    priceAed: 49,
    plan_type: "starter",
    vacancy_credits: 10,
    contact_credits: 10,
    badge: "🎁 +10 Free Contacts",
    description: "10 Vacancies + 10 Free Line Manager Unlocks (Save 50 AED)",
  },
  tier_unlimited: {
    id: "tier_unlimited",
    name: "Unlimited Monthly",
    priceAed: 99,
    plan_type: "pro_monthly",
    vacancy_credits: 0,
    contact_credits: 20,
    badge: "⚡ Best Value",
    description: "Unlimited job applications + 20 Manager Unlocks every month",
  },
  tier_contact_1: {
    id: "tier_contact_1",
    name: "1 Contact Unlock",
    priceAed: 5,
    plan_type: "starter",
    vacancy_credits: 0,
    contact_credits: 1,
    description: "Instant access to direct manager WhatsApp, Email & LinkedIn",
  },
};

interface PaymentModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultTier?: string;
  title?: string;
  onSuccess?: () => void;
}

export default function PaymentModal({
  isOpen,
  onClose,
  defaultTier = "tier_vacancy_10",
  title = "Top Up Your Career Co-Pilot",
  onSuccess,
}: PaymentModalProps) {
  const [selectedTier, setSelectedTier] = useState<string>(defaultTier);
  const [loadingProvider, setLoadingProvider] = useState<PaymentProvider | null>(null);
  const [error, setError] = useState("");

  if (!isOpen) return null;

  const currentTier = PRICING_TIERS_CLIENT[selectedTier] || PRICING_TIERS_CLIENT.tier_vacancy_10;

  const handleCheckout = async (provider: PaymentProvider) => {
    setError("");
    setLoadingProvider(provider);

    try {
      const payload = {
        plan_type: currentTier.plan_type,
        provider,
        amount: currentTier.priceAed,
        currency: "AED",
        credits: currentTier.vacancy_credits,
        purchase_tier: currentTier.id,
      };

      const res = await api.createCheckout(payload);
      if (res?.checkout_url) {
        window.location.href = res.checkout_url;
      } else {
        if (onSuccess) onSuccess();
        onClose();
      }
    } catch (err) {
      console.error("Checkout session failed:", err);
      setError(err instanceof Error ? err.message : "Payment initialization failed. Please try again.");
    } finally {
      setLoadingProvider(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 animate-in fade-in duration-200">
      <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl border border-gray-100 space-y-5 animate-in slide-in-from-bottom-4 duration-300 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-gray-100 pb-3">
          <div>
            <h3 className="text-base font-bold text-gray-900">{title}</h3>
            <p className="text-xs text-gray-500 mt-0.5">GCC Localized Pricing (AED) · Instant Activation</p>
          </div>
          <button
            onClick={onClose}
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
            {Object.entries(PRICING_TIERS_CLIENT)
              .filter(([id]) => id !== "tier_contact_1")
              .map(([id, tier]) => {
                const isSelected = selectedTier === id;
                return (
                  <div
                    key={id}
                    onClick={() => setSelectedTier(id)}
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

          {/* Quick Contact Unlock Single Option */}
          <div
            onClick={() => setSelectedTier("tier_contact_1")}
            className={`p-3 rounded-xl border-2 cursor-pointer transition-all flex items-center justify-between ${
              selectedTier === "tier_contact_1"
                ? "border-purple-600 bg-purple-50/60 shadow-sm"
                : "border-gray-200 hover:border-gray-300 bg-gray-50/50"
            }`}
          >
            <div>
              <div className="text-xs font-bold text-gray-900 flex items-center gap-1.5">
                <span>📇</span> 1 Line Manager Unlock Only
              </div>
              <p className="text-[10px] text-gray-500 mt-0.5">Single unlock for WhatsApp, Email & LinkedIn</p>
            </div>
            <div className="text-sm font-black text-purple-600">5 AED</div>
          </div>
        </div>

        {/* Selected Tier Summary */}
        <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex items-center justify-between text-xs">
          <div>
            <span className="text-gray-500">Total Due:</span>{" "}
            <span className="font-extrabold text-gray-900 text-sm">{currentTier.priceAed} AED</span>
          </div>
          <div className="text-gray-600 font-medium">
            {currentTier.id === "tier_unlimited" ? (
              <span>Unlimited Vacancies + 20 Contacts/mo</span>
            ) : currentTier.id === "tier_contact_1" ? (
              <span>1 Contact Credit</span>
            ) : (
              <span>
                {currentTier.vacancy_credits} Vacancy Credits
                {currentTier.contact_credits > 0 && ` + ${currentTier.contact_credits} Contacts`}
              </span>
            )}
          </div>
        </div>

        {/* Payment Buttons */}
        <div className="space-y-2.5 pt-1">
          <button
            onClick={() => handleCheckout("stripe")}
            disabled={loadingProvider !== null}
            className="w-full py-3 px-4 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-xl text-xs font-bold shadow-md hover:scale-[1.01] active:scale-[0.99] transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            {loadingProvider === "stripe" ? (
              <>
                <span className="inline-block animate-spin">⏳</span>
                Connecting to Stripe...
              </>
            ) : (
              <>
                <span>💳</span> Pay {currentTier.priceAed} AED with Card (Visa / Mastercard)
              </>
            )}
          </button>

          <button
            onClick={() => handleCheckout("tap")}
            disabled={loadingProvider !== null}
            className="w-full py-3 px-4 bg-emerald-600 hover:bg-emerald-700 disabled:bg-emerald-400 text-white rounded-xl text-xs font-bold shadow-md hover:scale-[1.01] active:scale-[0.99] transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            {loadingProvider === "tap" ? (
              <>
                <span className="inline-block animate-spin">⏳</span>
                Connecting to Tap Payments...
              </>
            ) : (
              <>
                <span>🇸🇦</span> Pay {currentTier.priceAed} AED via Tap (Apple Pay, Mada, KNET)
              </>
            )}
          </button>
        </div>

        <p className="text-[10px] text-center text-gray-400">
          🔒 256-Bit SSL Encrypted GCC Gateway · Cancel or refund within 7 days
        </p>
      </div>
    </div>
  );
}
