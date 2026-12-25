"use client";

import { usePublicLanguage } from "./usePublicLanguage";
import React from "react";

interface JourneyStepperProps {
  currentStep: 1 | 2 | 3;
  variant?: "light" | "dark";
}

const STEPS = [
  { id: 1 as const, code: "01", label: "Add your CV" },
  { id: 2 as const, code: "02", label: "Choose a matching job" },
  { id: 3 as const, code: "03", label: "Send your application" },
];

export default function JourneyStepper({
  currentStep,
  variant = "dark",
}: JourneyStepperProps) {
  const { ar } = usePublicLanguage();
  const isLight = variant === "light";

  return (
    <nav
      aria-label="Application Journey Progress"
      className={`w-full rounded-panel border px-3.5 py-2.5 sm:px-5 ${
        isLight
          ? "bg-white border-slate-200 text-slate-800"
          : "ledger-panel text-[var(--ink-primary)]"
      }`}
    >
      <ol className="grid grid-cols-1 gap-2 sm:grid-cols-3 sm:gap-4">
        {STEPS.map((step) => {
          const isCompleted = step.id < currentStep;
          const isActive = step.id === currentStep;

          return (
            <li
              key={step.id}
              aria-current={isActive ? "step" : undefined}
              className="flex items-center gap-2.5 min-w-0"
            >
              <span
                className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md font-mono text-xs font-semibold tabular-nums transition-colors duration-150 ${
                  isCompleted
                    ? "bg-[var(--status-verified)] text-ink-950"
                    : isActive
                      ? "bg-[var(--accent-brass)] text-ink-950"
                      : isLight
                        ? "border border-slate-200 bg-slate-100 text-slate-500"
                        : "border hairline bg-[var(--surface-recessed)] text-[var(--ink-muted)]"
                }`}
              >
                {isCompleted ? (
                  <svg
                    className="h-3.5 w-3.5"
                    viewBox="0 0 20 20"
                    fill="currentColor"
                    aria-hidden="true"
                  >
                    <path
                      fillRule="evenodd"
                      d="M16.704 5.29a1 1 0 010 1.42l-7.25 7.25a1 1 0 01-1.414 0l-3.25-3.25a1 1 0 111.414-1.42l2.543 2.544 6.543-6.544a1 1 0 011.414 0z"
                      clipRule="evenodd"
                    />
                  </svg>
                ) : (
                  step.code
                )}
              </span>
              <span
                className={`truncate text-xs ${
                  isActive
                    ? isLight
                      ? "font-bold text-slate-900"
                      : "font-bold text-[var(--ink-primary)]"
                    : isCompleted
                      ? isLight
                        ? "font-semibold text-emerald-700"
                        : "font-semibold text-[var(--status-verified)]"
                      : isLight
                        ? "font-medium text-slate-500"
                        : "font-medium text-[var(--ink-muted)]"
                }`}
              >
                {ar ? ["أضف سيرتك", "اختر وظيفة مناسبة", "أرسل طلبك"][step.id - 1] : step.label}
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
