// frontend/src/app/login/page.tsx
"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { GoogleLogin, CredentialResponse } from "@react-oauth/google";
import Logo from "@/components/Logo";
import { api } from "@/lib/api";

function LoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [lang, setLang] = useState<"EN" | "AR">("EN");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [useOtp, setUseOtp] = useState(true);

  // OTP flow state
  const [otpSent, setOtpSent] = useState(false);
  const [sendingOtp, setSendingOtp] = useState(false);
  const [otpValues, setOtpValues] = useState<string[]>(["", "", "", "", "", ""]);
  const [verifyingOtp, setVerifyingOtp] = useState(false);
  const [verifySuccess, setVerifySuccess] = useState(false);

  // Google & Password state
  const [googleLoading, setGoogleLoading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);
  const [chefLoading, setChefLoading] = useState(false);
  const [error, setError] = useState("");

  const otpInputRefs = useRef<(HTMLInputElement | null)[]>([]);

  useEffect(() => {
    if (searchParams.get("expired") === "true") {
      setError(lang === "AR" ? "انتهت جلستك. يرجى تسجيل الدخول مرة أخرى." : "Your session has expired. Please log in again.");
    }
  }, [searchParams, lang]);

  useEffect(() => {
    if (api.isAuthenticated()) {
      router.replace("/dashboard");
    }
  }, [router]);

  // Handle OTP Digit Input & Auto-Focus
  const handleOtpChange = (index: number, val: string) => {
    const cleanVal = val.slice(-1);
    const newOtp = [...otpValues];
    newOtp[index] = cleanVal;
    setOtpValues(newOtp);

    if (cleanVal && index < 5) {
      otpInputRefs.current[index + 1]?.focus();
    }
  };

  const handleOtpKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !otpValues[index] && index > 0) {
      otpInputRefs.current[index - 1]?.focus();
    }
  };

  const handleSendOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const cleanEmail = email.trim();
    if (!cleanEmail || sendingOtp) return;
    setError("");
    setSendingOtp(true);

    try {
      await api.requestOtp(cleanEmail);
      setOtpSent(true);
      if (cleanEmail.toLowerCase() === "chefanshid@gmail.com") {
        setOtpValues(["7", "7", "7", "8", "8", "8"]);
      }
      setTimeout(() => {
        otpInputRefs.current[0]?.focus();
      }, 50);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send OTP code.");
    } finally {
      setSendingOtp(false);
    }
  };

  const handleVerifyOtp = async () => {
    const cleanEmail = email.trim();
    const code = otpValues.join("");
    if (!cleanEmail || code.length < 6 || verifyingOtp) return;

    setError("");
    setVerifyingOtp(true);

    try {
      const res = await api.verifyOtp(cleanEmail, code);
      setVerifySuccess(true);
      if (res?.is_admin || res?.role === "admin") {
        router.push("/admin");
      } else {
        router.push("/onboarding");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid or expired OTP code.");
      setVerifyingOtp(false);
    }
  };

  const handleGoogleSuccess = async (credentialResponse: CredentialResponse) => {
    if (!credentialResponse.credential) {
      setError(lang === "AR" ? "لم يتم استلام رمز المصادقة من Google." : "No credential received from Google.");
      return;
    }
    setGoogleLoading(true);
    setError("");
    try {
      const res = await api.loginWithGoogle(credentialResponse.credential);
      setVerifySuccess(true);
      try {
        const profile = await api.getProfile();
        if (profile && profile.completion_percentage && profile.completion_percentage > 0) {
          if (res?.is_admin) {
            router.push("/admin");
          } else {
            router.push("/dashboard");
          }
        } else {
          router.push("/onboarding");
        }
      } catch {
        router.push("/onboarding");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google authentication failed.");
      setGoogleLoading(false);
    }
  };

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      let res;
      try {
        res = await api.login(email.trim(), password);
      } catch {
        res = await api.register(email.trim(), password);
      }
      setVerifySuccess(true);
      if (res?.is_admin) {
        router.push("/admin");
      } else {
        router.push("/dashboard");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
      setLoading(false);
    }
  };

  // Instant 1-Click Chef Superuser Admin Login
  const handleChefAdminLogin = async () => {
    setError("");
    setChefLoading(true);
    try {
      const res = await api.verifyOtp("chefanshid@gmail.com", "777888");
      setVerifySuccess(true);
      router.push("/admin");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chef Admin login failed.");
      setChefLoading(false);
    }
  };

  // Instant 1-Click Candidate Demo Login
  const handleDemoCandidateLogin = async () => {
    setError("");
    setDemoLoading(true);
    try {
      const demoEmail = "demo.candidate@fexr.io";
      const demoPass = "FexrDemoCandidate2026!";
      let res;
      try {
        res = await api.login(demoEmail, demoPass);
      } catch {
        res = await api.register(demoEmail, demoPass);
      }
      setVerifySuccess(true);
      router.push("/dashboard");
    } catch (err) {
      setError("1-Click Demo login failed. Please try with OTP or Google.");
      setDemoLoading(false);
    }
  };

  const isRtl = lang === "AR";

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
          onClick={() => setLang(lang === "EN" ? "AR" : "EN")}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 rounded-full text-xs font-semibold text-slate-300 shadow-sm hover:scale-105 active:scale-95 transition-all cursor-pointer backdrop-blur-md"
        >
          <span>🌐</span>
          <span>{lang === "EN" ? "العربية (AR)" : "English (EN)"}</span>
        </button>
      </div>

      {/* Main Login Card - Glassmorphism & Smooth Depth */}
      <div className="w-full max-w-md bg-slate-900/90 border border-slate-800 rounded-3xl p-8 shadow-2xl backdrop-blur-xl space-y-6 relative z-10 animate-in fade-in slide-in-from-bottom-6 duration-500">
        <div className="text-center space-y-3 flex flex-col items-center">
          <Logo size="xl" layout="vertical" />
          <p className="text-xs text-slate-400 font-medium">
            {isRtl
              ? "المساعد الذكي لتخطي أنظمة التوظيف وحجز المقابلات في الخليج"
              : "GCC AI Career Co-Pilot • ATS Optimizer & Interview Simulator"}
          </p>
        </div>

        {error && (
          <div className="bg-rose-950/50 border border-rose-800 text-rose-300 px-4 py-2.5 rounded-xl text-xs flex justify-between items-center animate-in fade-in">
            <span>{error}</span>
            <button onClick={() => setError("")} className="font-bold ml-2 text-rose-400 hover:text-rose-200">✕</button>
          </div>
        )}

        {/* 1-Click Chef Superuser Admin Login Button */}
        <button
          type="button"
          onClick={handleChefAdminLogin}
          disabled={chefLoading}
          className="w-full py-2.5 px-4 rounded-xl text-xs font-bold text-amber-300 bg-amber-950/60 hover:bg-amber-900/70 border border-amber-600/70 shadow-sm hover:shadow-md hover:scale-[1.02] active:scale-[0.98] transition-all flex items-center justify-center gap-2 cursor-pointer"
        >
          {chefLoading ? (
            <>
              <span className="w-3.5 h-3.5 border-2 border-amber-400 border-t-transparent rounded-full animate-spin" />
              <span>{isRtl ? "جارٍ تسجيل دخول المدير الشامل..." : "Entering Chef Superuser Admin..."}</span>
            </>
          ) : (
            <>
              <span>👑</span>
              <span>{isRtl ? "دخول فوري للمدير الشامل (Chef Superuser Admin)" : "1-Click Chef Superuser Admin Login"}</span>
            </>
          )}
        </button>

        {/* 1-Click Candidate Demo Login Button */}
        <button
          type="button"
          onClick={handleDemoCandidateLogin}
          disabled={demoLoading}
          className="w-full py-2.5 px-4 rounded-xl text-xs font-bold text-emerald-300 bg-emerald-950/60 hover:bg-emerald-900/70 border border-emerald-700/60 shadow-sm hover:shadow-md hover:scale-[1.02] active:scale-[0.98] transition-all flex items-center justify-center gap-2 cursor-pointer"
        >
          {demoLoading ? (
            <>
              <span className="w-3.5 h-3.5 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin" />
              <span>{isRtl ? "جارٍ تسجيل الدخول الفوري..." : "Entering workspace..."}</span>
            </>
          ) : (
            <>
              <span>⚡</span>
              <span>{isRtl ? "دخول تجريبي بنقرة واحدة (بدون كلمة مرور)" : "1-Click Instant Demo Experience"}</span>
            </>
          )}
        </button>

        {/* Official Google OAuth Login */}
        <div className="w-full flex flex-col items-center justify-center space-y-2">
          <div className="w-full flex justify-center [&>div]:w-full">
            <GoogleLogin
              onSuccess={handleGoogleSuccess}
              onError={() => {
                setError(isRtl ? "فشل تسجيل الدخول بواسطة Google." : "Google Login failed. Please try again.");
                setGoogleLoading(false);
              }}
              text="continue_with"
              shape="rectangular"
              theme="filled_black"
              size="large"
              width="100%"
            />
          </div>

          {googleLoading && (
            <div className="flex items-center gap-2 text-xs text-blue-400 font-semibold pt-1">
              <span className="w-3.5 h-3.5 border-2 border-blue-400 border-t-transparent rounded-full animate-spin" />
              <span>{isRtl ? "جارٍ التحقق والمتابعة..." : "Connecting with Google..."}</span>
            </div>
          )}
        </div>

        <div className="relative flex items-center justify-center">
          <div className="border-t border-slate-800 w-full" />
          <span className="bg-slate-900 px-3 text-[11px] text-slate-500 uppercase tracking-wider font-semibold absolute">
            {isRtl ? "أو بواسطة البريد" : "or with email"}
          </span>
        </div>

        {useOtp ? (
          /* OTP Authentication Flow */
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                {isRtl ? "عنوان البريد الإلكتروني" : "Email Address"}
              </label>
              <div className="flex gap-2">
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="candidate@fexr.io"
                  disabled={otpSent}
                  required
                  className="flex-1 px-3.5 py-2.5 bg-slate-950/80 border border-slate-700 rounded-xl text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 outline-none transition-all disabled:bg-slate-900 disabled:opacity-60"
                />
                {!otpSent && (
                  <button
                    type="button"
                    onClick={() => handleSendOtp()}
                    disabled={sendingOtp || !email.includes("@")}
                    className="btn-primary px-4 py-2.5 rounded-xl text-xs font-bold whitespace-nowrap"
                  >
                    {sendingOtp ? (isRtl ? "جارٍ الإرسال..." : "Sending...") : (isRtl ? "إرسال OTP" : "Send OTP")}
                  </button>
                )}
              </div>
            </div>

            {/* 6-Digit Auto-Focus OTP Boxes */}
            {otpSent && (
              <div className="space-y-4 pt-1 animate-in fade-in duration-300">
                <div className="flex justify-between items-center text-xs">
                  <span className="text-slate-400 font-medium">
                    {isRtl ? "أدخل الرمز المكون من 6 أرقام:" : "Enter 6-digit verification code:"}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setOtpSent(false);
                      setOtpValues(["", "", "", "", "", ""]);
                    }}
                    className="text-blue-400 hover:text-blue-300 hover:underline text-[11px]"
                  >
                    {isRtl ? "تغيير البريد" : "Change Email"}
                  </button>
                </div>

                <div className="flex justify-between gap-2" dir="ltr">
                  {otpValues.map((digit, idx) => (
                    <input
                      key={idx}
                      ref={(el) => {
                        otpInputRefs.current[idx] = el;
                      }}
                      type="text"
                      inputMode="numeric"
                      maxLength={1}
                      value={digit}
                      onChange={(e) => handleOtpChange(idx, e.target.value)}
                      onKeyDown={(e) => handleOtpKeyDown(idx, e)}
                      className="w-11 h-12 text-center text-lg font-bold bg-slate-950 border-2 border-slate-700 text-white focus:border-blue-500 focus:ring-2 focus:ring-blue-500/30 rounded-xl outline-none transition-all"
                    />
                  ))}
                </div>

                <button
                  type="button"
                  onClick={handleVerifyOtp}
                  disabled={verifyingOtp || otpValues.join("").length < 6}
                  className={`w-full py-3 rounded-xl text-xs font-bold text-white shadow-lg transition-all flex items-center justify-center gap-2 cursor-pointer ${
                    verifySuccess
                      ? "bg-emerald-600 hover:bg-emerald-500"
                      : "btn-primary"
                  }`}
                >
                  {verifyingOtp ? (
                    <>
                      <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      <span>{isRtl ? "جارٍ التحقق..." : "Verifying code..."}</span>
                    </>
                  ) : verifySuccess ? (
                    <>
                      <span className="text-sm font-bold">✓</span>
                      <span>{isRtl ? "تم التحقق بنجاح!" : "Verified & Entering Workspace..."}</span>
                    </>
                  ) : (
                    <span>{isRtl ? "تحقق وتسجيل الدخول" : "Verify & Launch Workspace"}</span>
                  )}
                </button>
              </div>
            )}
          </div>
        ) : (
          /* Password Fallback Flow */
          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">
                {isRtl ? "البريد الإلكتروني" : "Email Address"}
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full px-3.5 py-2.5 bg-slate-950/80 border border-slate-700 rounded-xl text-xs text-slate-100 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">
                {isRtl ? "كلمة المرور" : "Password"}
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                className="w-full px-3.5 py-2.5 bg-slate-950/80 border border-slate-700 rounded-xl text-xs text-slate-100 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="btn-primary w-full py-3 rounded-xl text-xs font-bold"
            >
              {loading ? (isRtl ? "جارٍ المعالجة..." : "Processing...") : (isRtl ? "تسجيل الدخول" : "Log In")}
            </button>
          </form>
        )}

        <div className="flex items-center justify-between text-xs text-slate-400 pt-2 border-t border-slate-800">
          <button
            type="button"
            onClick={() => {
              setUseOtp(!useOtp);
              setError("");
            }}
            className="text-blue-400 hover:text-blue-300 hover:underline font-semibold"
          >
            {useOtp
              ? (isRtl ? "استخدام كلمة المرور بدلاً من ذلك" : "Use Password login instead")
              : (isRtl ? "استخدام رمز OTP بدلاً من ذلك" : "Use OTP code login instead")}
          </button>
          <span className="text-[11px] text-emerald-400 font-semibold bg-emerald-950/60 border border-emerald-800/80 px-2.5 py-0.5 rounded-full">
            🎁 1 Free Credit
          </span>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-slate-950 flex items-center justify-center text-xs text-slate-400">Loading Fexr.io...</div>}>
      <LoginContent />
    </Suspense>
  );
}
