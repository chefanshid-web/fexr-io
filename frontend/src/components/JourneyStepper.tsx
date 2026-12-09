"use client";

import React from "react";

interface JourneyStepperProps {
  currentStep: 1 | 2 | 3;
  variant?: "light" | "dark";
}

const STEPS = [
  { id: 1 as const, label: "1. Drop Your CV" },
  { id: 2 as const, label: "2. Pick a Verified Job" },
  { id: 3 as const, label: "3. Send White-Label Pack" },
];

export default function JourneyStepper({
  currentStep,
  variant = "light",
}: JourneyStepperProps) {
  const isDark = variant === "dark";

  return (
    <nav
      aria-label="Application Journey Progress"
      className={`w-full rounded-2xl border px-3 py-2.5 sm:px-5 sm:py-3 ${
        isDark
          ? "bg-slate-900/80 border-slate-800 text-slate-200"
          : "bg-white border-gray-200 text-gray-800 shadow-2xs"
      }`}
    >
      <ol className="flex flex-wrap items-center justify-between gap-2 sm:grid sm:grid-cols-3 sm:gap-4">
        {STEPS.map((step) => {
          const isCompleted = step.id < currentStep;
          const isActive = step.id === currentStep;

          return (
            <li
              key={step.id}
              className="flex items-center justify-start gap-1.5 sm:gap-2 min-w-0"
            >
              <span
                className={`w-5 h-5 sm:w-6 sm:h-6 shrink-0 rounded-full flex items-center justify-center text-[11px] font-black transition-colors ${
                  isCompleted
                    ? "bg-emerald-600 text-white"
                    : isActive
                    ? isDark
                      ? "bg-blue-600 text-white ring-2 ring-blue-400/40"
                      : "bg-blue-600 text-white ring-2 ring-blue-200"
                    : isDark
                    ? "bg-slate-800 text-slate-500 border border-slate-700"
                    : "bg-gray-100 text-gray-400 border border-gray-200"
                }`}
              >
                {isCompleted ? (
                  <svg
                    className="w-3 h-3"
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
                  step.id
                )}
              </span>
              <span
                className={`text-[11px] sm:text-xs sm:truncate ${
                  isActive
                    ? isDark
                      ? "font-extrabold text-white"
                      : "font-extrabold text-gray-900"
                    : isCompleted
                    ? isDark
                      ? "font-semibold text-emerald-400"
                      : "font-semibold text-emerald-700"
                    : isDark
                    ? "font-medium text-slate-500"
                    : "font-medium text-gray-400"
                }`}
              >
                {step.label}
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
