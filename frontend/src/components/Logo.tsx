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
  sm: { icon: 22, text: "text-base", gap: "gap-2" },
  md: { icon: 28, text: "text-lg", gap: "gap-2.5" },
  lg: { icon: 36, text: "text-2xl", gap: "gap-3" },
  xl: { icon: 44, text: "text-3xl", gap: "gap-3.5" },
};

/**
 * Geometric square-root (√) emblem for FLEXIR.AI rendered in
 * oasis-teal to brushed-brass tones (no purple-to-blue gradients).
 */
export function LogoIcon({
  size = 28,
  className = "",
}: {
  size?: number | string;
  className?: string;
}) {
  const uniqueId = React.useId().replace(/:/g, "");
  const gradId = `flexir-mark-${uniqueId}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`shrink-0 transition-transform duration-150 select-none ${className}`}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="0%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#4db894" />
          <stop offset="100%" stopColor="#d4a853" />
        </linearGradient>
      </defs>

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
 * Full FLEXIR.AI wordmark with geometric √ emblem.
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
      : { icon: size, text: "text-lg", gap: "gap-2.5" };

  const isVertical = layout === "vertical";
  const textColor = variant === "light" ? "text-[var(--ink-primary)]" : "text-slate-900";

  return (
    <div
      className={`inline-flex items-center ${
        isVertical ? "flex-col justify-center" : "flex-row"
      } ${config.gap} ${className}`}
    >
      <LogoIcon size={config.icon} />

      {showText && (
        <span
          className={`font-sans font-extrabold tracking-tight leading-none whitespace-nowrap ${textColor} ${config.text} ${textClassName}`}
        >
          FLEXIR
          <span className="font-mono text-[var(--accent-brass)]">.AI</span>
        </span>
      )}
    </div>
  );
}
