import React from "react";
import Link from "next/link";
import Logo from "@/components/Logo";

interface PublicHeaderProps {
  activePath?: string;
}

const NAV_LINKS = [
  { href: "/ats-check", label: "ATS Check" },
  { href: "/how-it-works", label: "How It Works" },
  { href: "/tools", label: "UAE Tools" },
  { href: "/about", label: "About" },
  { href: "/changelog", label: "Changelog" },
] as const;

export default function PublicHeader({ activePath }: PublicHeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b hairline bg-[var(--surface-base)]/92 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-2.5 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-4">
          <Link href="/match" className="inline-flex shrink-0 items-center">
            <Logo size="md" variant="light" />
          </Link>
          <span className="hidden border-l hairline pl-4 font-mono text-[11px] text-[var(--ink-muted)] md:inline-block">
            UAE · KSA · Qatar
          </span>
        </div>

        <nav
          aria-label="Primary trust navigation"
          className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs font-semibold"
        >
          {NAV_LINKS.map((item) => {
            const active = activePath === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={
                  active
                    ? "text-[var(--accent-brass)]"
                    : "text-[var(--ink-muted)] transition-colors hover:text-[var(--ink-primary)]"
                }
              >
                {item.label}
              </Link>
            );
          })}
          <Link href="/login" className="brass-cta px-3.5 py-2 text-xs shrink-0">
            Sign In
          </Link>
        </nav>
      </div>
    </header>
  );
}
