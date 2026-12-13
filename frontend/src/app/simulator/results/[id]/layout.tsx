import type { Metadata } from "next";
import type { ReactNode } from "react";

export const runtime = "edge";

export const metadata: Metadata = {
  title: "Interview scorecard · FLEXIR.AI",
  description:
    "A question-by-question interview report with evidence quotes, one fix per answer, and a printable readiness score.",
  robots: { index: false, follow: false },
};

export default function SimulatorResultsLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
