// frontend/src/app/login/page.tsx
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { GoogleLogin, type CredentialResponse } from "@react-oauth/google";
import GoogleAuthProvider from "@/components/GoogleAuthProvider";
import Logo from "@/components/Logo";
import JourneyStepper from "@/components/JourneyStepper";
import SamplePackModal from "@/components/SamplePackModal";
import { api, AuthResponse } from "@/lib/api";
import { trackSignUpOnce } from "@/lib/redditPixel";

/** Only same-origin, absolute paths are allowed as a post-login destination. */
function safeNextPath(value: string | null): string | null {
  if (!value) return null;
  if (!value.startsWith("/") || value.startsWith("//")) return null;
  if (value.includes("\\") || value.includes("\n") || value.includes("\r")) return null;
  return value;
}

function LoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));

  const [lang, setLang] = useState<"EN" | "AR">("EN");
  const [isSignUp, setIsSignUp] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // Admin-only 2FA Email OTP state
  const [otpRequired, setOtpRequired] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [otpNotice, setOtpNotice] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [resendCooldown, setResendCooldown] = useState(0);

  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");
  const [referralCode, setReferralCode] = useState<string | null>(null);
  const [showSamplePack, setShowSamplePack] = useState(false);
  const [publicRating, setPublicRating] = useState<{ avg: number; count: number } | null>(null);

  useEffect(() => {
    const refParam = (searchParams.get("ref") || "").trim().toUpperCase();
    if (refParam) {
      if (typeof window !== "undefined") localStorage.setItem("flexir_referral_code", refParam);
      setReferralCode(refParam);
      setIsSignUp(true);
    } else if (typeof window !== "undefined") {
      const stored = (localStorage.getItem("flexir_referral_code") || "").trim().toUpperCase();
      if (stored) setReferralCode(stored);
    }
    if (searchParams.get("expired") === "true") {
      setError("Your session has expired. Please sign in again.");
    }
  }, [searchParams]);

  useEffect(() => {
    if (api.isAuthenticated()) {
      void api
        .getMe()
        .then(async (me) => {
          if (me.is_admin || me.is_super_admin || me.role === "admin") {
            router.replace("/admin");
            return;
          }
          const profile = await api.getProfile().catch(() => null);
          const isComplete = Boolean(
            profile && profile.completion_percentage && profile.completion_percentage > 0
          );
          router.replace(
            isComplete
              ? nextPath || "/profile"
              : nextPath
                ? `/onboarding?next=${encodeURIComponent(nextPath)}`
                : "/onboarding"
          );
        })
        .catch(() => {
          api.clearToken();
          setError("Could not resume your previous session. Please sign in again.");
          api.getPublicReviews(1)
            .then((res) => {
              if (res && res.total_reviews > 0) {
                setPublicRating({ avg: res.average_rating, count: res.total_reviews });
              }
            })
            .catch(() => null);
        });
      return;
    }
    api.getPublicReviews(1)
      .then((res) => {
        if (res && res.total_reviews > 0) {
          setPublicRating({ avg: res.average_rating, count: res.total_reviews });
        }
      })
      .catch(() => null);
  }, [router, nextPath]);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = setTimeout(() => setResendCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => clearTimeout(timer);
  }, [resendCooldown]);

  const isRtl = lang === "AR";

  const routeAfterAuthentication = async (res: AuthResponse) => {
    if (res?.role === "admin" || res?.is_admin || res?.is_super_admin) {
      router.replace("/admin");
      return;
    }

    const profile = await api.getProfile().catch(() => null);
    const profileComplete = Boolean(
      profile && profile.completion_percentage && profile.completion_percentage > 0
    );
    if (profileComplete) {
      router.replace(nextPath || "/profile");
    } else {
      router.replace(
        nextPath ? `/onboarding?next=${encodeURIComponent(nextPath)}` : "/onboarding"
      );
    }
  };

  const handleGoogleSuccess = async (credentialResponse: CredentialResponse) => {
    if (!credentialResponse.credential || loading) {
      if (!credentialResponse.credential) setError("Google sign-in did not return a credential.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      const res = await api.loginWithGoogle(credentialResponse.credential, referralCode);
      if (res.is_new_user) trackSignUpOnce(res.email);
      setSuccess(true);
      await routeAfterAuthentication(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google sign-in failed. Please try again.");
      setLoading(false);
    }
  };

  const handlePasswordSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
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
        ? await api.register(cleanEmail, password, referralCode)
        : await api.login(cleanEmail, password);

      if (res?.requires_otp) {
        setOtpRequired(true);
        setOtpCode("");
        setDevOtp(res.dev_otp || null);
        setResendCooldown(60);
        setOtpNotice(
          res.message ||
            (isRtl
              ? "تم إرسال رمز التحقق المكون من 6 أرقام إلى بريد المشرف."
              : "A 6-digit verification code was sent to your admin Gmail inbox.")
        );
        setLoading(false);
        return;
      }

      setSuccess(true);

      // Reddit Ads: the account was just created. Guarded so refreshes and
      // repeated submissions never double count.
      if (isSignUp) {
        trackSignUpOnce(cleanEmail);
      }

      await routeAfterAuthentication(res);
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

  const handleVerifyAdminOtp = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (loading) return;

    const cleanCode = otpCode.replace(/\D/g, "").slice(0, 6);
    if (cleanCode.length !== 6) {
      setError(
        isRtl
          ? "يرجى إدخال رمز التحقق المكون من 6 أرقام."
          : "Please enter the 6-digit verification code from your email."
      );
      return;
    }

    setError("");
    setLoading(true);

    try {
      const res = await api.verifyOtp(email.trim().toLowerCase(), cleanCode, password, referralCode);
      setSuccess(true);
      await routeAfterAuthentication(res);
    } catch (err) {
      setSuccess(false);
      setError(err instanceof Error ? err.message : "Invalid or expired OTP code.");
      setLoading(false);
    }
  };

  const handleResendAdminOtp = async () => {
    if (loading || resendCooldown > 0) return;
    setError("");
    setLoading(true);
    try {
      const res = await api.login(email.trim().toLowerCase(), password);
      if (res.access_token && !res.requires_otp) {
        setSuccess(true);
        await routeAfterAuthentication(res);
        return;
      }
      setResendCooldown(60);
      setDevOtp(res.dev_otp || null);
      setOtpNotice(
        res.message ||
          (isRtl
            ? "تم إرسال رمز تحقق جديد إلى بريد المشرف."
            : "A new 6-digit verification code was sent to your admin Gmail inbox.")
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend verification code.");
    } finally {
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
              : "GCC AI Career Co-Pilot • Verified HR Emails & White-Label Packs"}
          </p>
        </div>

        <JourneyStepper currentStep={1} variant="dark" />
        {publicRating && (
          <div className="flex items-center justify-center">
            <Link
              href="/match"
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-500/10 border border-amber-500/30 text-[11px] font-semibold text-amber-300 hover:bg-amber-500/15 transition-colors"
            >
              <svg className="w-3.5 h-3.5 fill-amber-400 text-amber-400" viewBox="0 0 20 20" fill="currentColor">
                <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
              </svg>
              <span>
                {publicRating.avg.toFixed(1)}/5 from {publicRating.count} verified GCC {publicRating.count === 1 ? "review" : "reviews"}
              </span>
            </Link>
          </div>
        )}

        {!otpRequired && (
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
        )}

        {referralCode && (
          <div className="bg-emerald-950/60 border border-emerald-700/80 text-emerald-300 px-3.5 py-2 rounded-xl text-[11px] font-semibold text-center">
            Referral invite active ({referralCode}) — claim your 1st free unlock to reward your friend.
          </div>
        )}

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
              className="font-bold ms-2 text-rose-400 hover:text-rose-200 cursor-pointer"
            >
              ×
            </button>
          </div>
        )}

        {!otpRequired ? (
          <>
          <form onSubmit={handlePasswordSubmit} method="post" className="space-y-4">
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
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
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
              className={`w-full py-3 rounded-xl text-xs font-bold shadow-lg transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60 ${
                success
                  ? "bg-emerald-600 hover:bg-emerald-500 text-white"
                  : "btn-primary"
              }`}
            >
              {loading ? (
                <>
                  <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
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
          <div className="flex items-center gap-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            <span className="h-px flex-1 bg-slate-700" />
            <span>{isRtl ? "أو" : "or"}</span>
            <span className="h-px flex-1 bg-slate-700" />
          </div>
          <div className="flex justify-center">
            <GoogleLogin
              onSuccess={handleGoogleSuccess}
              onError={() => setError("Google sign-in failed. Please try again.")}
              text={isSignUp ? "signup_with" : "signin_with"}
              shape="pill"
              theme="outline"
              size="large"
            />
          </div>
          </>
        ) : (
          <form onSubmit={handleVerifyAdminOtp} className="space-y-4 animate-in fade-in duration-300">
            <div className="bg-blue-950/50 border border-blue-800/80 text-blue-200 px-3.5 py-2.5 rounded-xl text-xs leading-relaxed">
              {otpNotice}
            </div>

            {devOtp && (
              <div className="bg-amber-950/50 border border-amber-600/70 text-amber-300 px-3.5 py-2 rounded-xl text-xs font-semibold flex items-center justify-between">
                <span>
                  Local Dev OTP:{" "}
                  <span className="font-mono font-bold tracking-wider text-amber-200">{devOtp}</span>
                </span>
                <button
                  type="button"
                  onClick={() => setOtpCode(devOtp)}
                  className="text-[11px] bg-amber-800/60 hover:bg-amber-700/60 text-amber-200 px-2 py-0.5 rounded cursor-pointer"
                >
                  Auto-Fill
                </button>
              </div>
            )}

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label
                  htmlFor="admin-otp"
                  className="block text-xs font-semibold text-slate-300"
                >
                  {isRtl ? "رمز التحقق من البريد (6 أرقام)" : "Admin Email OTP (6 digits)"}
                </label>
                <button
                  type="button"
                  onClick={handleResendAdminOtp}
                  disabled={loading || resendCooldown > 0}
                  className="text-[11px] font-semibold text-emerald-400 hover:text-emerald-300 disabled:text-slate-500 cursor-pointer disabled:cursor-not-allowed"
                >
                  {resendCooldown > 0 ? `Resend (${resendCooldown}s)` : "Resend OTP"}
                </button>
              </div>
              <input
                id="admin-otp"
                name="otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                placeholder="123456"
                dir="ltr"
                required
                className="w-full px-3.5 py-3 bg-slate-950/80 border border-slate-700 rounded-xl text-center text-lg font-mono font-bold tracking-[0.4em] text-slate-100 placeholder-slate-600 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 outline-none transition-all"
              />
            </div>

            <button
              type="submit"
              disabled={loading || success || otpCode.length < 6}
              className={`w-full py-3 rounded-xl text-xs font-bold shadow-lg transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60 ${
                success ? "bg-emerald-600 hover:bg-emerald-500 text-white" : "btn-primary"
              }`}
            >
              {loading ? (
                <>
                  <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
                  <span>{isRtl ? "جارٍ التحقق..." : "Verifying Admin OTP..."}</span>
                </>
              ) : success ? (
                <span>{isRtl ? "تم التحقق! جارٍ فتح لوحة الإدارة..." : "Verified! Opening Admin Console..."}</span>
              ) : (
                <span>{isRtl ? "تحقق ودخول لوحة الإدارة" : "Verify OTP & Enter Admin"}</span>
              )}
            </button>

            <button
              type="button"
              onClick={() => {
                setOtpRequired(false);
                setOtpCode("");
                setDevOtp(null);
                setError("");
              }}
              className="w-full text-center text-[11px] text-slate-400 hover:text-slate-200 cursor-pointer"
            >
              {isRtl ? "العودة لتسجيل الدخول" : "Back to Sign In"}
            </button>
          </form>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400 pt-2 border-t border-slate-800">
          <Link
            href="/match"
            className="text-[11px] font-semibold text-blue-400 hover:text-blue-300 hover:underline"
          >
            Preview matches first (60s) &rarr;
          </Link>
          <button
            type="button"
            onClick={() => setShowSamplePack(true)}
            className="text-[11px] font-bold text-emerald-300 hover:text-emerald-200 underline cursor-pointer"
          >
            See a Real Sample Pack
          </button>
          <span className="text-[11px] text-emerald-400 font-semibold bg-emerald-950/60 border border-emerald-800/80 px-2.5 py-0.5 rounded-full">
            1st Job Application FREE
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-3 text-[11px] text-slate-500 pt-1">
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
          <Link href="/tools" className="hover:text-slate-300 transition-colors">
            UAE Tools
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
          <span>•</span>
          <a
            href={
              (process.env.NEXT_PUBLIC_SUPPORT_WHATSAPP || "").replace(/[^\d]/g, "")
                ? `https://wa.me/${(process.env.NEXT_PUBLIC_SUPPORT_WHATSAPP || "").replace(/[^\d]/g, "")}?text=${encodeURIComponent(
                    "Hi FLEXIR.AI Support, I need help signing in."
                  )}`
                : "mailto:flexirjobsuae@gmail.com?subject=FLEXIR.AI%20Sign-In%20Help"
            }
            target="_blank"
            rel="noopener noreferrer"
            className="font-semibold text-emerald-400 hover:text-emerald-300 transition-colors"
          >
            Need help signing in?
          </a>
        </div>
      </div>

      <SamplePackModal
        isOpen={showSamplePack}
        onClose={() => setShowSamplePack(false)}
        ctaHref="/match"
        ctaLabel="Preview Matches First (60s)"
      />
    </div>
  );
}

export default function LoginPage() {
  return (
    <GoogleAuthProvider>
      <Suspense
        fallback={
          <div className="min-h-screen bg-slate-950 flex items-center justify-center text-xs text-slate-400">
            Loading FLEXIR.AI...
          </div>
        }
      >
        <LoginContent />
      </Suspense>
    </GoogleAuthProvider>
  );
}
