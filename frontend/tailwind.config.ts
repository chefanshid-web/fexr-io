import type { Config } from "tailwindcss";

/**
 * FLEXIR.AI design system tokens.
 * Grounded in a 5-token OKLCH palette (Gulf Architectural Slate & Brushed Brass)
 * with Instrument Serif (display), Plus Jakarta Sans (body), and JetBrains Mono (data).
 */
const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        surface: {
          base: "var(--surface-base)",
          elevated: "var(--surface-elevated)",
          recessed: "var(--surface-recessed)",
        },
        ink: {
          primary: "var(--ink-primary)",
          muted: "var(--ink-muted)",
          950: "#0b1017",
          900: "#111720",
          850: "#151c26",
          800: "#1a222d",
          700: "#242e3c",
        },
        mist: {
          100: "#ece9e1",
          200: "#d6d3cb",
          300: "#b8bec8",
          400: "#9aa2af",
          500: "#7e8796",
          600: "#636c7b",
        },
        brass: {
          DEFAULT: "var(--accent-brass)",
          soft: "oklch(0.785 0.125 78 / 0.14)",
          border: "oklch(0.785 0.125 78 / 0.34)",
        },
        oasis: {
          DEFAULT: "var(--status-verified)",
          soft: "oklch(0.735 0.125 168 / 0.14)",
          border: "oklch(0.735 0.125 168 / 0.32)",
        },
        signal: {
          DEFAULT: "#d4a853",
          400: "#e2be73",
          600: "#b88c38",
          700: "#946f29",
          950: "#261d0e",
        },
        positive: "var(--status-verified)",
        caution: "var(--accent-brass)",
        critical: "var(--status-critical)",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "Georgia", "Cambria", "serif"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "monospace"],
        tech: ["var(--font-sans)", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      borderRadius: {
        control: "0.625rem",
        panel: "0.875rem",
      },
      boxShadow: {
        room: "0 24px 72px -32px oklch(0.06 0.01 245 / 0.85)",
        rail: "0 1px 0 0 oklch(0.945 0.011 85 / 0.06) inset",
        ledger: "0 18px 48px -32px oklch(0.05 0.01 245 / 0.8)",
      },
      transitionTimingFunction: {
        editorial: "cubic-bezier(0.22, 1, 0.36, 1)",
        room: "cubic-bezier(0.22, 1, 0.36, 1)",
      },
    },
  },
  plugins: [],
};

export default config;
