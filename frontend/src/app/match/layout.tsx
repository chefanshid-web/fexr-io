import React from "react";

export const metadata = {
  title: "FLEXIR.AI — Instant GCC Job Match, 8-Rule ATS Check & Direct Outreach",
  description:
    "Match your CV against live UAE & GCC roles in 60 seconds, run the 8-Rule ATS Check with Highlight Test verification, and reach real hiring managers directly.",
};

const HOME_FAQ_JSONLD = {
  "@context": "https://schema.org",
  "@type": "FAQPage",
  mainEntity: [
    {
      "@type": "Question",
      name: "Is flexir-ai.pages.dev legit?",
      acceptedAnswer: {
        "@type": "Answer",
        text: "Yes. FLEXIR.AI is an independent, bootstrapped solo-founder startup built in the UAE/GCC. Running on Cloudflare Pages (flexir-ai.pages.dev) and Render lets a lean engineering-first product deliver high-accuracy ATS parsing, pypdf Highlight Test verification, and generous free-tier access without VC bloat or watermarks.",
      },
    },
    {
      "@type": "Question",
      name: "How does FLEXIR.AI prevent AI hallucination on my CV?",
      acceptedAnswer: {
        "@type": "Answer",
        text: "FLEXIR.AI uses Rule 7 Immutable Entity Lock plus a Human-in-the-Loop (HITL) Clarification Modal. Your name, phone, email, location, employers, and universities are locked verbatim in Python, and every rendered PDF passes an automated pypdf Highlight Test verifying a 100% character match before export.",
      },
    },
    {
      "@type": "Question",
      name: "Are exported PDFs and DOCX resumes watermark-free?",
      acceptedAnswer: {
        "@type": "Answer",
        text: "Yes. Every CV and Cover Letter exported from FLEXIR.AI is 100% white-label and watermark-free—no platform logos, footers, or forced branding.",
      },
    },
    {
      "@type": "Question",
      name: "Does FLEXIR.AI sell candidate CVs or auto-spam employers?",
      acceptedAnswer: {
        "@type": "Answer",
        text: "No. FLEXIR.AI enforces a strict Zero CV Resale policy under UAE PDPL (Federal Decree-Law No. 45 of 2021) and uses a human-approved Gmail Compose Handoff so you review and send every outreach message yourself.",
      },
    },
  ],
};

export default function MatchLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(HOME_FAQ_JSONLD) }}
      />
      {children}
    </>
  );
}
