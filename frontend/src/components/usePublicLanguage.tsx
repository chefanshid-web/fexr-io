"use client";

import { useEffect, useSyncExternalStore } from "react";

const key = "flexir-public-language";
function subscribe(update: () => void) {
  window.addEventListener(key, update);
  window.addEventListener("storage", update);
  return () => {
    window.removeEventListener(key, update);
    window.removeEventListener("storage", update);
  };
}

export function usePublicLanguage() {
  const ar = useSyncExternalStore(subscribe, () => localStorage.getItem(key) === "ar", () => false);
  return { ar, t: (en: string, arabic: string) => ar ? arabic : en };
}

export function LanguageSwitch() {
  const { ar } = usePublicLanguage();
  useEffect(() => {
    const html = document.documentElement;
    html.lang = ar ? "ar" : "en";
    html.dir = ar ? "rtl" : "ltr";
    return () => { html.lang = "en"; html.dir = "ltr"; };
  }, [ar]);
  return <button type="button" className="min-h-11 min-w-11 text-sm font-semibold" onClick={() => {
    localStorage.setItem(key, ar ? "en" : "ar");
    window.dispatchEvent(new Event(key));
  }}>{ar ? "EN" : "العربية"}</button>;
}
