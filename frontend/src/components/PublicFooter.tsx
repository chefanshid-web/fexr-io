import React from "react";
import Link from "next/link";

interface PublicFooterProps {
  activePath?: string;
}

const FOOTER_LINKS = [
  { href: "/match", label: "60s Match" },
  { href: "/ats-check", label: "ATS Check" },
  { href: "/how-it-works", label: "How It Works" },
  { href: "/tools", label: "UAE Tools" },
  { href: "/about", label: "About" },
  { href: "/changelog", label: "Changelog" },
  { href: "/privacy", label: "Privacy" },
  { href: "/terms", label: "Terms" },
  { href: "/refund", label: "Refund Policy" },
] as const;

export default function PublicFooter({ activePath }: PublicFooterProps) {
  return (
    <footer className="mt-16 border-t hairline bg-[var(--surface-base)]/90 py-8 text-xs text-[var(--ink-muted)]">
      <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 sm:px-6">
        <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
          <div className="space-y-1">
            <div className="font-mono text-[11px] font-semibold text-[var(--ink-primary)]">
              FLEXIR.AI · UAE &amp; GCC Career Workbench
            </div>
            <div className="text-[11px] text-[var(--ink-muted)]">
              Independent UAE/GCC startup · Zero CV resale · Support:{" "}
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
                  {link.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t hairline pt-4 font-mono text-[10px] text-[var(--ink-muted)]">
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
