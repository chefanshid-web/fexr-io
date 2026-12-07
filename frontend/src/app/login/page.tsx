// frontend/src/app/login/page.tsx
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import Logo from "@/components/Logo";
import { api } from "@/lib/api";

function LoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [lang, setLang] = useState<"EN" | "AR">("EN");
  const [isSignUp, setIsSignUp] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (searchParams.get("expired") === "true") {
      setError(
        lang === "AR"
          ? "انتهت جلستك. يرجى تسجيل الدخول مرة أخرى."
          : "Your session has expired. Please sign in again."
      );
    }
  }, [searchParams, lang]);

  useEffect(() => {
    if (api.isAuthenticated()) {
      router.replace("/dashboard");
    }
  }, [router]);

  const isRtl = lang === "AR";

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (loading) return;

    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !cleanEmail.includes("@")) {
      setError(
        isRtl
          ? "يرجى إدخال عنوان بريد إلكتروني صحيح."
          : "Please enter a valid email address."
      );
      return;
    }

    if (password.length < 6) {
      setError(
        isRtl
          ? "يجب أن تتكون كلمة المرور من 6 أحرف على الأقل."
          : "Password must be at least 6 characters."
      );
      return;
    }

    setError("");
    setLoading(true);

    try {
      const res = isSignUp
        ? await api.register(cleanEmail, password)
        : await api.login(cleanEmail, password);

      setSuccess(true);

      if (res?.role === "admin" || res?.is_admin) {
        router.push("/admin");
        return;
      }

      const profile = await api.getProfile().catch(() => null);
      if (profile && profile.completion_percentage && profile.completion_percentage > 0) {
        router.push("/dashboard");
      } else {
        router.push("/onboarding");
      }
    } catch (err) {
      setSuccess(false);
      setError(
        err instanceof Error
          ? err.message
          : isSignUp
          ? "Could not create account. Please try again."
          : "Incorrect email or password."
      );
      setLoading(false);
    }
  };

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      className="min-h-screen bg-slate-900 bg-radial from-slate-900 via-slate-950 to-black text-slate-100 flex flex-col justify-center items-center p-4 selection:bg-blue-500 selection:text-white relative overflow-hidden"
    >
      {/* Subtle Glow Backdrop */}
      <div className="absolute top-1/4 -left-32 w-96 h-96 bg-blue-600/15 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-1/4 -right-32 w-96 h-96 bg-emerald-500/10 rounded-full blur-3xl pointer-events-none" />

      {/* Top Language Toggle */}
      <div className="w-full max-w-md flex justify-end mb-4 relative z-10">
        <button
          type="button"
          onClick={() => setLang(lang === "EN" ? "AR" : "EN")}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 rounded-full text-xs font-semibold text-slate-300 shadow-sm hover:scale-105 active:scale-95 transition-all cursor-pointer backdrop-blur-md"
        >
          <span>{lang === "EN" ? "العربية (AR)" : "English (EN)"}</span>
        </button>
      </div>

      {/* Main Auth Card */}
      <div className="w-full max-w-md bg-slate-900/90 border border-slate-800 rounded-3xl p-8 shadow-2xl backdrop-blur-xl space-y-6 relative z-10 animate-in fade-in slide-in-from-bottom-6 duration-500">
        <div className="text-center space-y-3 flex flex-col items-center">
          <Logo size="xl" layout="vertical" variant="light" />
          <p className="text-xs text-slate-400 font-medium">
            {isRtl
              ? "المساعد الذكي لتخطي أنظمة التوظيف وحجز المقابلات في الخليج"
              : "GCC AI Career Co-Pilot • ATS Optimizer & Interview Simulator"}
          </p>
        </div>

        {/* Sign In / Create Account Mode Toggle */}
        <div
          role="tablist"
          aria-label={isRtl ? "وضع المصادقة" : "Authentication mode"}
          className="grid grid-cols-2 gap-1.5 p-1 bg-slate-950/90 border border-slate-800 rounded-2xl"
        >
          <button
            type="button"
            role="tab"
            aria-selected={!isSignUp}
            onClick={() => {
              setIsSignUp(false);
              setError("");
            }}
            className={`py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
              !isSignUp
                ? "bg-blue-600 text-white shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {isRtl ? "تسجيل الدخول" : "Sign In"}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={isSignUp}
            onClick={() => {
              setIsSignUp(true);
              setError("");
            }}
            className={`py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
              isSignUp
                ? "bg-emerald-600 text-white shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {isRtl ? "إنشاء حساب" : "Create Account"}
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="bg-rose-950/50 border border-rose-800 text-rose-300 px-4 py-2.5 rounded-xl text-xs flex justify-between items-center animate-in fade-in"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={() => setError("")}
              aria-label="Dismiss error"
              className="font-bold ml-2 text-rose-400 hover:text-rose-200 cursor-pointer"
            >
              ×
            </button>
          </div>
        )}

        <form onSubmit={handleSubmit} method="post" className="space-y-4">
          <div>
            <label
              htmlFor="email"
              className="block text-xs font-semibold text-slate-300 mb-1.5"
            >
              {isRtl ? "البريد الإلكتروني" : "Email Address"}
            </label>
            <input
              id="email"
              name="email"
              type="email"
              inputMode="email"
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
              className="w-full px-3.5 py-2.5 bg-slate-950/80 border border-slate-700 rounded-xl text-sm sm:text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 outline-none transition-all"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label
                htmlFor="password"
                className="block text-xs font-semibold text-slate-300"
              >
                {isRtl ? "كلمة المرور" : "Password"}
              </label>
              {isSignUp && (
                <span className="text-[11px] text-slate-400">
                  {isRtl ? "6 أحرف على الأقل" : "Min. 6 characters"}
                </span>
              )}
            </div>
            <div className="relative">
              <input
                id="password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete={isSignUp ? "new-password" : "current-password"}
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
                className="w-full px-3.5 py-2.5 pe-16 bg-slate-950/80 border border-slate-700 rounded-xl text-sm sm:text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 outline-none transition-all"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 end-2.5 flex items-center text-[11px] font-semibold text-slate-400 hover:text-slate-200 cursor-pointer"
              >
                {showPassword
                  ? isRtl
                    ? "إخفاء"
                    : "Hide"
                  : isRtl
                  ? "إظهار"
                  : "Show"}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading || success}
            className={`w-full py-3 rounded-xl text-xs font-bold text-white shadow-lg transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60 ${
              success
                ? "bg-emerald-600 hover:bg-emerald-500"
                : "btn-primary"
            }`}
          >
            {loading ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                <span>
                  {isSignUp
                    ? isRtl
                      ? "جارٍ إنشاء الحساب..."
                      : "Creating Account..."
                    : isRtl
                    ? "جارٍ تسجيل الدخول..."
                    : "Signing In..."}
                </span>
              </>
            ) : success ? (
              <span>
                {isRtl
                  ? "تم تسجيل الدخول! جارٍ التحويل..."
                  : "Authenticated & Entering Workspace..."}
              </span>
            ) : isSignUp ? (
              <span>{isRtl ? "إنشاء حساب والبدء" : "Create Account & Continue"}</span>
            ) : (
              <span>{isRtl ? "تسجيل الدخول" : "Sign In to Workspace"}</span>
            )}
          </button>
        </form>

        <div className="flex items-center justify-between text-xs text-slate-400 pt-2 border-t border-slate-800">
          <Link
            href="/match"
            className="text-[11px] font-semibold text-blue-400 hover:text-blue-300 hover:underline"
          >
            Preview matches first (60s) &rarr;
          </Link>
          <span className="text-[11px] text-emerald-400 font-semibold bg-emerald-950/60 border border-emerald-800/80 px-2.5 py-0.5 rounded-full">
            1st Job Application FREE
          </span>
        </div>

        <div className="flex items-center justify-center gap-4 text-[11px] text-slate-500 pt-1">
          <Link href="/privacy" className="hover:text-slate-300 transition-colors">
            Privacy Policy
          </Link>
          <span>•</span>
          <Link href="/terms" className="hover:text-slate-300 transition-colors">
            Terms of Service
          </Link>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-950 flex items-center justify-center text-xs text-slate-400">
          Loading FLEXIR.AI...
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  );
}
