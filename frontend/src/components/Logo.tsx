import React from "react";

export interface LogoProps {
  /** Size preset or pixel number for the logo mark (default: "md") */
  size?: "sm" | "md" | "lg" | "xl" | number;
  /** Whether to show the text label "FLEXIR.AI" (default: true) */
  showText?: boolean;
  /** Layout direction: "horizontal" (default) or "vertical" */
  layout?: "horizontal" | "vertical";
  /** Color variant for text: "dark" (for light backgrounds) or "light" (for dark backgrounds) */
  variant?: "dark" | "light";
  /** Optional custom class for the root wrapper */
  className?: string;
  /** Optional custom class for the text */
  textClassName?: string;
}

const SIZE_MAP = {
  sm: { icon: 24, text: "text-lg", gap: "gap-2" },
  md: { icon: 30, text: "text-xl", gap: "gap-2.5" },
  lg: { icon: 38, text: "text-2xl", gap: "gap-3" },
  xl: { icon: 48, text: "text-3xl", gap: "gap-3.5" },
};

/**
 * Pure SVG mark for FLEXIR.AI:
 * A sleek geometric square-root (√) emblem rendered with an emerald (#10b981)
 * to blue (#2563eb) gradient.
 */
export function LogoIcon({
  size = 30,
  className = "",
}: {
  size?: number | string;
  className?: string;
}) {
  const uniqueId = React.useId ? React.useId().replace(/:/g, "") : "main";
  const gradId = `flexir-grad-${uniqueId}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`shrink-0 transition-transform duration-200 select-none ${className}`}
      aria-hidden="true"
    >
      <defs>
        <linearGradient
          id={gradId}
          x1="0%"
          y1="100%"
          x2="100%"
          y2="0%"
        >
          <stop offset="0%" stopColor="#10b981" />
          <stop offset="100%" stopColor="#2563eb" />
        </linearGradient>
      </defs>

      {/* Square-root (√) emblem path */}
      <path
        d="M7.5 23L13.5 31L22.5 9H34"
        stroke={`url(#${gradId})`}
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/**
 * Full FLEXIR.AI Logo component with square-root (√) emblem and styled wordmark.
 */
export default function Logo({
  size = "md",
  showText = true,
  layout = "horizontal",
  variant = "dark",
  className = "",
  textClassName = "",
}: LogoProps) {
  const config =
    typeof size === "string"
      ? SIZE_MAP[size] || SIZE_MAP.md
      : { icon: size, text: "text-xl", gap: "gap-2.5" };

  const isVertical = layout === "vertical";
  const textColor = variant === "light" ? "text-white" : "text-gray-900";

  return (
    <div
      className={`inline-flex items-center ${
        isVertical ? "flex-col justify-center" : "flex-row"
      } ${config.gap} ${className}`}
    >
      <LogoIcon size={config.icon} />

      {showText && (
        <span
          className={`font-black tracking-tight leading-none whitespace-nowrap ${textColor} ${config.text} ${textClassName}`}
        >
          FLEXIR
          <span className="text-transparent bg-clip-text bg-gradient-to-r from-emerald-500 to-blue-600">
            .AI
          </span>
        </span>
      )}
    </div>
  );
}
