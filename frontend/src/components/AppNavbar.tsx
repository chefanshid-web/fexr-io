"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { api, UserResponse } from "@/lib/api";
import Logo from "@/components/Logo";
import { TACTILE_SPRING } from "@/components/motion/MotionSystem";

const NAV_ITEMS = [
  { href: "/profile", label: "My Profile" },
  { href: "/dashboard", label: "Find Jobs" },
  { href: "/dashboard?tab=packs", label: "My Packs", match: "/dashboard" },
  { href: "/simulator", label: "Mock Interview" },
] as const;

function isActivePath(pathname: string, item: (typeof NAV_ITEMS)[number]): boolean {
  const match = "match" in item ? item.match : item.href;
  if (match === "/dashboard") {
    return pathname === "/dashboard" || pathname.startsWith("/dashboard");
  }
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}

export default function AppNavbar() {
  const pathname = usePathname();
  const [user, setUser] = useState<UserResponse | null>(null);

  useEffect(() => {
    if (!api.isAuthenticated()) return;
    let active = true;
    api
      .getMe()
      .then((me) => {
        if (active) setUser(me);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, [pathname]);

  const isAdmin = Boolean(user?.is_admin || user?.is_super_admin || user?.role === "admin");
  const isSubscribed = user?.subscription_tier === "pro_monthly";
  const credits = user?.vacancy_credits ?? user?.credits ?? 0;
  const creditsLabel = isSubscribed
    ? "Unlimited"
    : credits > 0
      ? `${credits} Credit${credits === 1 ? "" : "s"}`
      : "1 Free";

  return (
    <header className="sticky top-0 z-30 border-b hairline bg-[var(--surface-base)]/92 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-3 py-2.5 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <Link href="/profile" className="shrink-0" aria-label="FLEXIR.AI home">
            <Logo size="sm" variant="light" />
          </Link>
        </div>

        <nav
          aria-label="Primary"
          className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto sm:justify-center"
        >
          {NAV_ITEMS.map((item) => {
            const active = isActivePath(pathname, item) && item.label !== "My Packs";
            return (
              <Link
                key={item.label}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`relative whitespace-nowrap rounded-control px-3 py-1.5 text-xs font-semibold transition-colors duration-150 ${
                  active
                    ? "text-[var(--ink-primary)]"
                    : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="appnav-active-pill"
                    transition={TACTILE_SPRING}
                    className="absolute inset-0 -z-10 rounded-control border hairline bg-[var(--surface-elevated)]"
                  />
                )}
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <span
            title="Vacancy credits for job application packs"
            className="whitespace-nowrap rounded-control border border-[var(--status-verified)]/30 bg-[var(--status-verified)]/10 px-2.5 py-1 font-mono text-[11px] font-semibold tabular-nums text-[var(--status-verified)]"
          >
            {creditsLabel}
          </span>
          {isAdmin && (
            <Link
              href="/admin"
              className="whitespace-nowrap rounded-control border border-[var(--status-critical)]/35 bg-[var(--status-critical)]/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-[var(--status-critical)] transition-colors duration-150 hover:bg-[var(--status-critical)]/20"
            >
              Admin
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
