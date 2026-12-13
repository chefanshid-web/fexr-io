import type { Metadata } from "next";
import type { ReactNode } from "react";

export const runtime = "edge";

export const metadata: Metadata = {
  title: "Interview room · FLEXIR.AI",
  description:
    "Practice a five-question GCC interview with live coaching, evidence-based scoring, and a model STAR answer after every response.",
  robots: { index: false, follow: false },
};

export default function SimulatorChatLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
