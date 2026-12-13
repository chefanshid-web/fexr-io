import type { Config } from "tailwindcss";

/**
 * FLEXIR.AI design tokens.
 *
 * The simulator room ("Signal Room") uses its own ink/accent system while the
 * rest of the product keeps its existing palette. Tokens are additive so pages
 * outside the room are unaffected.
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
        ink: {
          950: "#070B10",
          900: "#0D1319",
          850: "#101820",
          800: "#141D27",
          700: "#1C2632",
        },
        mist: {
          100: "#E8EEF4",
          300: "#B9C5D2",
          500: "#93A1B0",
          600: "#77879A",
        },
        signal: {
          DEFAULT: "#4F8CFF",
          400: "#7AA8FF",
          600: "#2F6FE4",
          700: "#2453BF",
          950: "#152742",
        },
        positive: "#34D399",
        caution: "#FBBF24",
        critical: "#FB7185",
      },
      fontFamily: {
        // The rest of the product keeps the system stack; the room opts into
        // Manrope through `.room-shell` so its typography is scoped.
        sans: [
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        display: ["Newsreader", "Georgia", "Cambria", "serif"],
        // Aurora layer (public match + lifelong career profile). Opt-in via
        // `.aurora-shell`, so no other route inherits it.
        tech: ["Sora", "Manrope", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      borderRadius: {
        control: "0.875rem",
        panel: "1.25rem",
      },
      boxShadow: {
        room: "0 24px 80px -32px rgba(0, 0, 0, 0.9)",
        rail: "0 1px 0 0 rgba(255,255,255,0.06) inset",
        glow: "0 0 0 1px rgba(255,255,255,0.08), 0 0 34px -10px rgba(34,211,238,0.6)",
        "glow-emerald": "0 0 0 1px rgba(255,255,255,0.08), 0 0 34px -10px rgba(52,211,153,0.65)",
        aurora: "0 34px 90px -46px rgba(99,102,241,0.65)",
      },
      transitionTimingFunction: {
        room: "cubic-bezier(0.2, 0.8, 0.2, 1)",
      },
      keyframes: {
        "room-rise": {
          "0%": { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "room-breathe": {
          "0%, 100%": { transform: "scale(0.96)", opacity: "0.55" },
          "50%": { transform: "scale(1.04)", opacity: "0.85" },
        },
        "room-bar": {
          "0%, 100%": { transform: "scaleY(0.35)" },
          "50%": { transform: "scaleY(1)" },
        },
      },
      animation: {
        "room-rise": "room-rise 220ms cubic-bezier(0.2, 0.8, 0.2, 1) both",
        "room-breathe": "room-breathe 2.4s ease-in-out infinite",
        "room-bar": "room-bar 900ms ease-in-out infinite",
        // Aurora layer — keyframes live in globals.css so both the Tailwind
        // utilities and the hand-written CSS effects share one definition.
        "aurora-drift": "aurora-drift 18s ease-in-out infinite",
        "aurora-rise": "aurora-rise 600ms cubic-bezier(0.2, 0.8, 0.2, 1) both",
        "aurora-float": "aurora-float 6.5s ease-in-out infinite",
        "aurora-pulse": "aurora-pulse 3.4s ease-in-out infinite",
        "aurora-shimmer": "aurora-shimmer 7s linear infinite",
        "aurora-marquee": "aurora-marquee 34s linear infinite",
        "aurora-spin": "aurora-spin 16s linear infinite",
      },
    },
  },
  plugins: [],
};

export default config;
