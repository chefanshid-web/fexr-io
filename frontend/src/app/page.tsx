"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/match");
      return;
    }

    let active = true;
    void (async () => {
      try {
        const user = await api.getMe();
        if (!active) return;
        if (user.is_admin || user.is_super_admin || user.role === "admin") {
          router.replace("/admin");
          return;
        }
        router.replace("/profile");
      } catch {
        if (active) router.replace("/match");
      }
    })();

    return () => {
      active = false;
    };
  }, [router]);

  return (
    <div className="min-h-screen bg-slate-900 flex flex-col justify-between">
      <div className="flex-1 flex flex-col items-center justify-center gap-3">
        <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
        <p className="text-xs text-slate-400 font-medium">Redirecting to FLEXIR.AI...</p>
      </div>
      <footer className="border-t border-slate-800/80 py-4 text-center text-[11px] text-slate-500 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 px-4">
        <Link href="/ats-check" className="hover:text-slate-300 transition-colors">
          ATS Check
        </Link>
        <span>•</span>
        <Link href="/how-it-works" className="hover:text-slate-300 transition-colors">
          How It Works
        </Link>
        <span>•</span>
        <Link href="/about" className="hover:text-slate-300 transition-colors">
          About
        </Link>
        <span>•</span>
        <Link href="/changelog" className="hover:text-slate-300 transition-colors">
          Changelog
        </Link>
        <span>•</span>
        <Link href="/privacy" className="hover:text-slate-300 transition-colors">
          Privacy Policy
        </Link>
        <span>•</span>
        <Link href="/terms" className="hover:text-slate-300 transition-colors">
          Terms of Service
        </Link>
        <span>•</span>
        <Link href="/refund" className="hover:text-slate-300 transition-colors">
          Refund Policy
        </Link>
      </footer>
    </div>
  );
}
