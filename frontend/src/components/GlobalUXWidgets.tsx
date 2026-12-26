"use client";

import { usePublicLanguage } from "./usePublicLanguage";
import React, { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import SupportModal from "@/components/SupportModal";
import { api } from "@/lib/api";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
}

export default function GlobalUXWidgets() {
  const { t } = usePublicLanguage();
  const [longWait, setLongWait] = useState(false);
  const pathname = usePathname();
  const [coldStartActive, setColdStartActive] = useState(false);
  useEffect(() => {
    if (!coldStartActive) { setLongWait(false); return; }
    const timer = setTimeout(() => setLongWait(true), 10000);
    return () => clearTimeout(timer);
  }, [coldStartActive]);
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [installing, setInstalling] = useState(false);
  const [showIosInstall, setShowIosInstall] = useState(false);
  const [pwaDismissed, setPwaDismissed] = useState(true);
  const [showHelpMenu, setShowHelpMenu] = useState(false);
  const [showSupportModal, setShowSupportModal] = useState(false);
  const [isAuthed, setIsAuthed] = useState(false);
  const helpContainerRef = useRef<HTMLDivElement | null>(null);

  // Immersive routes (auth and the interview room) hide floating overlays so
  // they can never cover the microphone, transcript or submit controls.
  const immersive =
    Boolean(pathname?.startsWith("/simulator/chat")) ||
    Boolean(pathname?.startsWith("/simulator/results")) ||
    Boolean(pathname?.startsWith("/profile")) ||
    Boolean(pathname?.startsWith("/login"));

  useEffect(() => {
    setShowHelpMenu(false);
    setIsAuthed(api.isAuthenticated());
  }, [pathname]);

  useEffect(() => {
    if (!showHelpMenu) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setShowHelpMenu(false);
    };
    const onClickOutside = (e: MouseEvent) => {
      if (helpContainerRef.current && !helpContainerRef.current.contains(e.target as Node)) {
        setShowHelpMenu(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onClickOutside);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onClickOutside);
    };
  }, [showHelpMenu]);

  useEffect(() => {
    const handleColdStart = (ev: Event) => {
      const custom = ev as CustomEvent<{ active?: boolean }>;
      setColdStartActive(Boolean(custom.detail?.active));
    };
    window.addEventListener("flexir:cold-start", handleColdStart);
    return () => window.removeEventListener("flexir:cold-start", handleColdStart);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const dismissed = localStorage.getItem("flexir_pwa_dismissed") === "1";
    setPwaDismissed(dismissed);

    const isStandalone =
      window.matchMedia?.("(display-mode: standalone)").matches ||
      Boolean((window.navigator as Navigator & { standalone?: boolean }).standalone);
    const isIos = /iphone|ipad|ipod/i.test(window.navigator.userAgent);
    if (isIos && !isStandalone && !dismissed) {
      setShowIosInstall(true);
    }

    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    return () => window.removeEventListener("beforeinstallprompt", onBeforeInstall);
  }, []);

  const dismissPwa = () => {
    setPwaDismissed(true);
    setShowIosInstall(false);
    setDeferredPrompt(null);
    if (typeof window !== "undefined") {
      localStorage.setItem("flexir_pwa_dismissed", "1");
    }
  };

  const handleInstallClick = async () => {
    if (!deferredPrompt || installing) return;
    setInstalling(true);
    try {
      await deferredPrompt.prompt();
      await deferredPrompt.userChoice;
    } catch (err) {
      console.error("PWA install prompt failed:", err);
    } finally {
      setInstalling(false);
      dismissPwa();
    }
  };

  const supportWhatsappNumber = (process.env.NEXT_PUBLIC_SUPPORT_WHATSAPP || "").replace(/[^\d]/g, "");
  const whatsappHelpUrl = supportWhatsappNumber
    ? `https://wa.me/${supportWhatsappNumber}?text=${encodeURIComponent(
        "Hi FLEXIR.AI Support, I need help with my GCC application pack."
      )}`
    : null;

  return (
    <>
      {coldStartActive && (
        <div
          role="status"
          aria-live="polite"
          className="fixed top-3 left-1/2 -translate-x-1/2 z-50 w-[92%] max-w-lg bg-slate-900/95 border border-blue-500/60 text-white px-4 py-2.5 rounded-2xl shadow-2xl flex items-center justify-center gap-3 text-xs font-semibold backdrop-blur-md"
        >
          <span className="w-3.5 h-3.5 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin shrink-0" />
          <span>
            {longWait
              ? t("Still working on your request. You don’t need to submit it again.", "ما زلنا نعالج طلبك. لا حاجة لإعادة الإرسال.")
              : t("Getting things ready… Your first visit may take longer. Please keep this page open.", "جارٍ التجهيز… قد تستغرق الزيارة الأولى وقتًا أطول. أبقِ الصفحة مفتوحة.")}
          </span>
        </div>
      )}

      {!immersive && !pwaDismissed && (deferredPrompt || showIosInstall) && (
        <div className="fixed bottom-36 left-3 right-3 sm:bottom-5 sm:left-4 sm:right-auto sm:max-w-sm max-w-[calc(100vw-1.5rem)] z-40 bg-slate-900 text-white border border-slate-700 rounded-2xl px-4 py-3 shadow-2xl flex items-center justify-between gap-3 text-xs">
          <div className="space-y-0.5">
            <div className="font-extrabold text-emerald-400">Install App on Home Screen</div>
            {showIosInstall && !deferredPrompt ? (
              <p className="text-[11px] text-slate-300">
                On iPhone/iPad: tap Share, then choose &ldquo;Add to Home Screen&rdquo;.
              </p>
            ) : (
              <p className="text-[11px] text-slate-300">
                Quick 1-tap access to verified GCC jobs and CV packs.
              </p>
            )}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {deferredPrompt && (
              <button
                type="button"
                disabled={installing}
                onClick={handleInstallClick}
                className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-xl text-[11px] cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
              >
                {installing ? "Installing…" : "Install"}
              </button>
            )}
            <button
              type="button"
              onClick={dismissPwa}
              aria-label="Dismiss install prompt"
              className="text-slate-400 hover:text-white font-bold px-1.5 py-1 cursor-pointer"
            >
              Close
            </button>
          </div>
        </div>
      )}

      {/* Floating Need Help Support Pill */}
      {!immersive ? (
        <div ref={helpContainerRef} className="public-help fixed bottom-[calc(1rem+env(safe-area-inset-bottom))] end-4 z-40 flex flex-col items-end gap-2">
        {showHelpMenu && (
          <div className="bg-white border border-gray-200 rounded-2xl shadow-2xl p-3 w-56 space-y-2 text-xs animate-in fade-in slide-in-from-bottom-2 duration-150">
            <div className="font-bold text-gray-900 px-1">{t("Need Help?", "تحتاج مساعدة؟")}</div>
            {isAuthed && (
              <button
                type="button"
                onClick={() => {
                  setShowHelpMenu(false);
                  setShowSupportModal(true);
                }}
                className="w-full text-left px-3 py-2 rounded-xl bg-blue-50 hover:bg-blue-100 text-blue-800 font-semibold cursor-pointer transition-colors"
              >
                {t("Open Support Ticket", "فتح تذكرة دعم")}
              </button>
            )}
            {whatsappHelpUrl ? (
              <a
                href={whatsappHelpUrl}
                target="_blank"
                rel="noopener noreferrer"
                onClick={() => setShowHelpMenu(false)}
                className="block w-full text-left px-3 py-2 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold transition-colors"
              >
                {t("WhatsApp Help Chat", "الدعم عبر واتساب")}
              </a>
            ) : (
              <a
                href="mailto:flexirjobsuae@gmail.com?subject=FLEXIR.AI%20Support"
                onClick={() => setShowHelpMenu(false)}
                className="block w-full text-left px-3 py-2 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold transition-colors"
              >
                {t("Email Support", "الدعم بالبريد")} (flexirjobsuae@gmail.com)
              </a>
            )}
          </div>
        )}

        <button
          type="button"
          aria-expanded={showHelpMenu}
          aria-haspopup="menu"
          onClick={() => setShowHelpMenu((v) => !v)}
          className="px-4 py-2.5 rounded-full bg-slate-900 hover:bg-slate-800 text-white border border-slate-700 shadow-xl text-xs font-bold flex items-center gap-2 cursor-pointer transition-all hover:scale-105 active:scale-95"
        >
          <span className="w-2 h-2 rounded-full bg-emerald-400" />
          <span>{t("Need Help?", "تحتاج مساعدة؟")}</span>
        </button>
        </div>
      ) : null}

      <SupportModal
        isOpen={showSupportModal}
        onClose={() => setShowSupportModal(false)}
        defaultSubject="Candidate UX / Application Pack Help"
      />
    </>
  );
}
