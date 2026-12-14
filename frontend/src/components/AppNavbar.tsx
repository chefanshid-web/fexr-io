"use client";

// components/AppNavbar.tsx
// Persistent, calm top navigation shared by authenticated pages.
// Max 4 primary destinations + credits pill + admin pill (admin only).
// Mobile-safe at 375px: horizontally scrollable, zero page overflow.

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, UserResponse } from "@/lib/api";
import Logo from "@/components/Logo";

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
    <header className="sticky top-0 z-30 border-b hairline bg-[#05070d]/85 backdrop-blur-xl">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-3 py-2.5 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <Link href="/profile" className="shrink-0" aria-label="FLEXIR.AI home">
            <Logo size="sm" variant="light" />
          </Link>
        </div>

        {/* Primary destinations — scrollable on small screens, never overflowing */}
        <nav
          aria-label="Primary"
          className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto scrollbar-none sm:justify-center"
        >
          {NAV_ITEMS.map((item) => {
            const active = isActivePath(pathname, item);
            return (
              <Link
                key={item.label}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`whitespace-nowrap rounded-full px-2.5 py-1.5 text-[11px] font-semibold transition-colors sm:px-3.5 sm:text-xs ${
                  active
                    ? "bg-white/10 text-mist-100"
                    : "text-mist-400 hover:bg-white/5 hover:text-mist-200"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <span
            title="Vacancy credits for job application packs"
            className="whitespace-nowrap rounded-full border border-emerald-400/25 bg-emerald-400/10 px-2.5 py-1 text-[10px] font-bold text-emerald-300 sm:text-[11px]"
          >
            {creditsLabel}
          </span>
          {isAdmin && (
            <Link
              href="/admin"
              className="whitespace-nowrap rounded-full border border-red-400/30 bg-red-500/10 px-2.5 py-1 text-[10px] font-bold text-red-300 transition-colors hover:bg-red-500/20 sm:text-[11px]"
            >
              Admin
            </Link>
          )}
        </div>
      </div>
      <div className="h-px w-full bg-gradient-to-r from-transparent via-cyan-400/40 to-transparent" />
    </header>
  );
}
