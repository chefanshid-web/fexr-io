// frontend/src/app/login/page.tsx
"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { GoogleLogin, CredentialResponse } from "@react-oauth/google";
import { isGoogleConfigured } from "@/components/GoogleAuthProvider";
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
    const cleanVal = val.slice(-1); // Only keep last character
    const newOtp = [...otpValues];
    newOtp[index] = cleanVal;
    setOtpValues(newOtp);

    // Auto focus next box if character entered
    if (cleanVal && index < 5) {
      otpInputRefs.current[index + 1]?.focus();
    }
  };

  const handleOtpKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !otpValues[index] && index > 0) {
      otpInputRefs.current[index - 1]?.focus();
    }
  };

  const handleSendOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanEmail = email.trim();
    if (!cleanEmail || sendingOtp) return;
    setError("");
    setSendingOtp(true);

    try {
      await api.requestOtp(cleanEmail);
      setOtpSent(true);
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
      if (res?.is_admin) {
        router.push("/admin");
      } else {
        router.push("/dashboard");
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

  const handleGoogleLogin = async () => {
    setGoogleLoading(true);
    setError("");
    try {
      const res = await api.loginWithGoogle("mock_google_id_token_dev");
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

  const isRtl = lang === "AR";

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      className="min-h-screen bg-gray-50 flex flex-col justify-center items-center p-4 selection:bg-blue-100 selection:text-blue-900"
    >
      {/* Top Language Toggle */}
      <div className="w-full max-w-md flex justify-end mb-4">
        <button
          onClick={() => setLang(lang === "EN" ? "AR" : "EN")}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-white border border-gray-200 hover:border-gray-300 rounded-full text-xs font-semibold text-gray-700 shadow-2xs hover:scale-105 active:scale-95 transition-all cursor-pointer"
        >
          <span>🌐</span>
          <span>{lang === "EN" ? "العربية (AR)" : "English (EN)"}</span>
        </button>
      </div>

      {/* Main Login Card - Fades in & Slides Up smoothly */}
      <div className="w-full max-w-md bg-white rounded-3xl p-8 shadow-xl border border-gray-100 space-y-6 animate-in fade-in slide-in-from-bottom-6 duration-500">
        <div className="text-center space-y-3 flex flex-col items-center">
          <Logo size="xl" layout="vertical" />
          <p className="text-xs text-gray-500 font-medium">
            {isRtl
              ? "المساعد الذكي لتخطي أنظمة التوظيف وحجز المقابلات في الخليج"
              : "GCC AI Career Co-Pilot • ATS Optimizer & Interview Simulator"}
          </p>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-xl text-xs flex justify-between items-center">
            <span>{error}</span>
            <button onClick={() => setError("")} className="font-bold ml-2">✕</button>
          </div>
        )}

        {/* Google OAuth Login Button with Fallback */}
        <div className="w-full flex flex-col items-center justify-center space-y-2">
          {isGoogleConfigured ? (
            <div className="w-full flex flex-col items-center space-y-2">
              <div className="w-full flex justify-center">
                <GoogleLogin
                  onSuccess={handleGoogleSuccess}
                  onError={() => {
                    setError(isRtl ? "فشل تسجيل الدخول بواسطة Google." : "Google Login failed. Please try again.");
                    setGoogleLoading(false);
                  }}
                  text="continue_with"
                  shape="rectangular"
                  theme="outline"
                  size="large"
                  width="100%"
                />
              </div>
              <button
                type="button"
                onClick={handleGoogleLogin}
                disabled={googleLoading}
                className="text-[11px] text-gray-400 hover:text-gray-600 underline font-medium cursor-pointer"
              >
                {isRtl ? "استخدم حساب Google التجريبي (وضع التطوير)" : "Use Mock Google Login (Dev Mode)"}
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={handleGoogleLogin}
              disabled={googleLoading}
              className="w-full py-2.5 px-4 bg-white border border-gray-300 hover:bg-gray-50 text-gray-700 rounded-xl text-xs font-bold shadow-2xs hover:scale-102 active:scale-98 transition-all flex items-center justify-center gap-2 cursor-pointer"
            >
              <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24">
                <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
                <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
                <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
                <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
              </svg>
              <span>{isRtl ? "تسجيل دخول تجريبي عبر Google (Mock Dev)" : "Sign in with Mock Google (Dev Fallback)"}</span>
            </button>
          )}
          {googleLoading && (
            <div className="flex items-center gap-2 text-xs text-blue-600 font-semibold pt-1">
              <span className="w-3.5 h-3.5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
              <span>{isRtl ? "جارٍ التحقق والمتابعة..." : "Connecting with Google..."}</span>
            </div>
          )}
        </div>

        <div className="relative flex items-center justify-center">
          <div className="border-t border-gray-200 w-full" />
          <span className="bg-white px-3 text-[11px] text-gray-400 uppercase tracking-wider font-semibold absolute">
            {isRtl ? "أو بواسطة البريد" : "or with email"}
          </span>
        </div>

        {useOtp ? (
          /* OTP Authentication Flow */
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1.5">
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
                  className="flex-1 px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none transition-all disabled:bg-gray-50"
                />
                {!otpSent && (
                  <button
                    type="button"
                    onClick={handleSendOtp}
                    disabled={sendingOtp || !email.includes("@")}
                    className="px-4 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all whitespace-nowrap cursor-pointer"
                  >
                    {sendingOtp ? (isRtl ? "جارٍ الإرسال..." : "Sending...") : (isRtl ? "إرسال رمز OTP" : "Send OTP Code")}
                  </button>
                )}
              </div>
            </div>

            {/* 6-Digit Auto-Focus OTP Boxes */}
            {otpSent && (
              <div className="space-y-4 pt-1 animate-in fade-in duration-300">
                <div className="flex justify-between items-center text-xs">
                  <span className="text-gray-600 font-medium">
                    {isRtl ? "أدخل الرمز المكون من 6 أرقام:" : "Enter 6-digit verification code:"}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setOtpSent(false);
                      setOtpValues(["", "", "", "", "", ""]);
                    }}
                    className="text-blue-600 hover:underline text-[11px]"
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
                      className="w-11 h-12 text-center text-lg font-bold border-2 border-gray-300 focus:border-blue-600 focus:ring-2 focus:ring-blue-100 rounded-xl outline-none transition-all"
                    />
                  ))}
                </div>

                <button
                  type="button"
                  onClick={handleVerifyOtp}
                  disabled={verifyingOtp || otpValues.join("").length < 6}
                  className={`w-full py-3 rounded-xl text-xs font-bold text-white shadow-md hover:scale-105 active:scale-95 transition-all flex items-center justify-center gap-2 cursor-pointer ${
                    verifySuccess
                      ? "bg-emerald-600"
                      : "bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300"
                  }`}
                >
                  {verifyingOtp ? (
                    <>
                      <span className="inline-block animate-spin">⏳</span>
                      <span>{isRtl ? "جارٍ التحقق..." : "Verifying code..."}</span>
                    </>
                  ) : verifySuccess ? (
                    <>
                      <span className="text-sm font-bold">✓</span>
                      <span>{isRtl ? "تم التحقق بنجاح!" : "Verified & Logging In..."}</span>
                    </>
                  ) : (
                    <span>{isRtl ? "تحقق وتسجيل الدخول" : "Verify & Login"}</span>
                  )}
                </button>
              </div>
            )}
          </div>
        ) : (
          /* Password Fallback Flow */
          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">
                {isRtl ? "البريد الإلكتروني" : "Email Address"}
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">
                {isRtl ? "كلمة المرور" : "Password"}
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs focus:ring-2 focus:ring-blue-600 outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all"
            >
              {loading ? (isRtl ? "جارٍ المعالجة..." : "Processing...") : (isRtl ? "تسجيل الدخول" : "Log In")}
            </button>
          </form>
        )}

        <div className="flex items-center justify-between text-xs text-gray-500 pt-2 border-t border-gray-100">
          <button
            type="button"
            onClick={() => {
              setUseOtp(!useOtp);
              setError("");
            }}
            className="text-blue-600 hover:underline font-semibold"
          >
            {useOtp
              ? (isRtl ? "استخدام كلمة المرور بدلاً من ذلك" : "Use Password login instead")
              : (isRtl ? "استخدام رمز OTP بدلاً من ذلك" : "Use OTP code login instead")}
          </button>
          <span className="text-[11px] text-emerald-600 font-semibold bg-emerald-50 px-2 py-0.5 rounded-full">
            🎁 1 Free Credit
          </span>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-gray-50 flex items-center justify-center text-xs text-gray-500">Loading Fexr.io...</div>}>
      <LoginContent />
    </Suspense>
  );
}
