"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function HomePage() {
  const router = useRouter();

  useEffect(() => {
    const token =
      typeof window !== "undefined"
        ? localStorage.getItem("flexir_token") || localStorage.getItem("fexr_token") || localStorage.getItem("token")
        : null;
    if (token) {
      router.replace("/dashboard");
    } else {
      router.replace("/match");
    }
  }, [router]);

  return (
    <div className="min-h-screen bg-slate-900 flex flex-col justify-between">
      <div className="flex-1 flex flex-col items-center justify-center gap-3">
        <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
        <p className="text-xs text-slate-400 font-medium">Redirecting to FLEXIR.AI...</p>
      </div>
      <footer className="border-t border-slate-800/80 py-4 text-center text-[11px] text-slate-500 flex items-center justify-center gap-4">
        <Link href="/terms" className="hover:text-slate-300 transition-colors">
          Terms of Service
        </Link>
        <span>•</span>
        <Link href="/privacy" className="hover:text-slate-300 transition-colors">
          Privacy Policy
        </Link>
        <span>•</span>
        <Link href="/refund" className="hover:text-slate-300 transition-colors">
          Refund Policy
        </Link>
      </footer>
    </div>
  );
}
