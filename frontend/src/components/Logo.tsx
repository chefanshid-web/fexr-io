import React from "react";

export interface LogoProps {
  /** Size preset or pixel number for the logo mark (default: "md") */
  size?: "sm" | "md" | "lg" | "xl" | number;
  /** Whether to show the text label "Fexr.io" (default: true) */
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
 * Pure SVG mark for Fexr.io:
 * A geometric, forward-tilted checkmark that subtly forms the letter "F"
 * with a high-tech gradient from Blue (#2563eb) to Emerald Green (#10b981).
 */
export function LogoIcon({
  size = 30,
  className = "",
}: {
  size?: number | string;
  className?: string;
}) {
  const uniqueId = React.useId ? React.useId().replace(/:/g, "") : "main";
  const gradId = `fexr-grad-${uniqueId}`;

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
          <stop offset="0%" stopColor="#2563eb" />
          <stop offset="100%" stopColor="#10b981" />
        </linearGradient>
      </defs>

      {/* Forward-tilted checkmark hook, spine, and top arm forming the letter "F" */}
      <path
        d="M8.5 22L14.5 30L24.5 8H33.5"
        stroke={`url(#${gradId})`}
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Middle arm forming the crossbar of "F" */}
      <path
        d="M19.5 19H28.5"
        stroke={`url(#${gradId})`}
        strokeWidth="4.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

/**
 * Full Fexr.io Logo component with icon and styled wordmark.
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
          className={`font-black tracking-tight leading-none ${textColor} ${config.text} ${textClassName}`}
        >
          Fexr
          <span className="text-transparent bg-clip-text bg-gradient-to-r from-blue-600 to-emerald-500">
            .io
          </span>
        </span>
      )}
    </div>
  );
}
