"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const ARABIC_CHARS = /[\u0600-\u06FF]/;

export type RoomLanguage = "en-US" | "ar-SA";

/** Pick the voice language from the text itself, not from the UI toggle. */
export function detectSpeechLanguage(text: string): RoomLanguage {
  return ARABIC_CHARS.test(text) ? "ar-SA" : "en-US";
}

function rankVoice(voice: SpeechSynthesisVoice, target: RoomLanguage): number {
  const voiceLang = voice.lang.replace("_", "-").toLowerCase();
  const targetLang = target.toLowerCase();
  const exact = voiceLang === targetLang;
  const family = voiceLang.startsWith(targetLang.slice(0, 2));
  if (!exact && !family) return -1;

  let rank = exact ? 20 : 10;
  if (/natural|neural/i.test(voice.name)) rank += 6;
  if (/google/i.test(voice.name)) rank += 4;
  if (voice.localService) rank += 2;
  if (/compact|espeak/i.test(voice.name)) rank -= 5;
  return rank;
}

interface SpeechSynthesisOptions {
  language: RoomLanguage;
  muted: boolean;
}

/**
 * Gesture-safe speech synthesis with per-text language detection.
 * English questions are never read with an Arabic voice (or vice versa).
 */
export function useSpeechSynthesis({ language, muted }: SpeechSynthesisOptions) {
  const [speaking, setSpeaking] = useState(false);
  const [supported, setSupported] = useState(false);

  const mutedRef = useRef(muted);
  const languageRef = useRef(language);
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null);
  const voicesRef = useRef<SpeechSynthesisVoice[]>([]);

  useEffect(() => {
    mutedRef.current = muted;
  }, [muted]);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setSupported(false);
      return;
    }
    setSupported(true);

    const loadVoices = () => {
      try {
        voicesRef.current = window.speechSynthesis.getVoices() || [];
      } catch {
        voicesRef.current = [];
      }
    };

    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;

    return () => {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // ignore
      }
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, []);

  const stop = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // ignore
      }
    }
    setSpeaking(false);
  }, []);

  const speak = useCallback((text: string, options?: { force?: boolean }) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    if (!options?.force && mutedRef.current) return;

    const clean = (text || "").trim();
    if (!clean) return;

    const target = detectSpeechLanguage(clean) || languageRef.current;

    try {
      window.speechSynthesis.cancel();

      const utterance = new SpeechSynthesisUtterance(clean);
      utterance.lang = target;
      utterance.rate = 0.98;
      utterance.pitch = 1;

      const voices = voicesRef.current.length
        ? voicesRef.current
        : window.speechSynthesis.getVoices();

      let best: SpeechSynthesisVoice | null = null;
      let bestRank = -1;
      for (const voice of voices) {
        const rank = rankVoice(voice, target);
        if (rank > bestRank) {
          best = voice;
          bestRank = rank;
        }
      }
      if (best && bestRank >= 0) utterance.voice = best;

      utterance.onstart = () => setSpeaking(true);
      utterance.onend = () => setSpeaking(false);
      utterance.onerror = () => setSpeaking(false);

      utteranceRef.current = utterance;
      window.speechSynthesis.speak(utterance);
    } catch {
      setSpeaking(false);
    }
  }, []);

  return { speak, stop, speaking, supported };
}
