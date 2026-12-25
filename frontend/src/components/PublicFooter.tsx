"use client";
import { usePublicLanguage } from "./usePublicLanguage";
import React from "react";
import Link from "next/link";

interface PublicFooterProps {
  activePath?: string;
}

const FOOTER_LINKS = [
  { ar: "مطابقة السيرة", href: "/match", label: "60s Match" },
  { ar: "فحص السيرة", href: "/ats-check", label: "ATS Check" },
  { ar: "كيف يعمل", href: "/how-it-works", label: "How It Works" },
  { ar: "أدوات الإمارات", href: "/tools", label: "UAE Tools" },
  { ar: "عن المنصة", href: "/about", label: "About" },
  { ar: "التحديثات", href: "/changelog", label: "Changelog" },
  { ar: "الخصوصية", href: "/privacy", label: "Privacy" },
  { ar: "الشروط", href: "/terms", label: "Terms" },
  { ar: "الاسترداد", href: "/refund", label: "Refund Policy" },
] as const;

export default function PublicFooter({ activePath }: PublicFooterProps) {
  const { t } = usePublicLanguage();
  return (
    <footer className="public-footer mt-16 border-t hairline bg-[var(--surface-base)]/90 py-8 text-xs text-[var(--ink-muted)]">
      <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 sm:px-6">
        <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
          <div className="space-y-1">
            <div className="font-mono text-sm font-semibold text-[var(--ink-primary)]">
              FLEXIR.AI · {t("Gulf job applications", "طلبات التوظيف في الخليج")}
            </div>
            <div className="text-sm text-[var(--ink-muted)]">
              {t("We never sell your CV. Support", "لا نبيع سيرتك الذاتية. الدعم")}{" "}
              <a
                href="mailto:flexirjobsuae@gmail.com"
                className="text-[var(--accent-brass)] hover:underline"
              >
                flexirjobsuae@gmail.com
              </a>
            </div>
          </div>

          <nav
            aria-label="Footer navigation"
            className="flex flex-wrap items-center gap-x-4 gap-y-2"
          >
            {FOOTER_LINKS.map((link) => {
              const isActive = activePath === link.href;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  className={
                    isActive
                      ? "font-semibold text-[var(--accent-brass)]"
                      : "transition-colors hover:text-[var(--ink-primary)]"
                  }
                >
                  {t(link.label, link.ar)}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t hairline pt-4 font-mono text-xs text-[var(--ink-muted)]">
          <span>Governed by UAE PDPL (Federal Decree-Law No. 45 of 2021)</span>
          <div className="flex items-center gap-3">
            <a href="/llms.txt" className="hover:text-[var(--ink-primary)]">
              llms.txt
            </a>
            <span>·</span>
            <a href="/llms-full.txt" className="hover:text-[var(--ink-primary)]">
              llms-full.txt
            </a>
            <span>·</span>
            <a href="/sitemap.xml" className="hover:text-[var(--ink-primary)]">
              sitemap.xml
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
