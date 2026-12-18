"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onstart: (() => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onresult: ((event: any) => void) | null;
};

const FATAL_ERRORS = new Set([
  "not-allowed",
  "service-not-allowed",
  "audio-capture",
  "network",
]);

interface RecognitionOptions {
  language: string;
  onTranscriptChange?: (text: string) => void;
}

/**
 * Speech recognition with resilient restarts.
 *
 * Browsers end a continuous session after a short silence; the hook restarts
 * it automatically until the candidate stops the microphone.
 */
export function useSpeechRecognition({ language, onTranscriptChange }: RecognitionOptions) {
  const [supported, setSupported] = useState(true);
  const [listening, setListening] = useState(false);
  const [finalText, setFinalText] = useState("");
  const [interimText, setInterimText] = useState("");
  const [notice, setNotice] = useState("");
  const [fatal, setFatal] = useState(false);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const shouldRunRef = useRef(false);
  const finalRef = useRef("");
  const languageRef = useRef(language);
  const restartCountRef = useRef(0);
  const restartTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onChangeRef = useRef(onTranscriptChange);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  useEffect(() => {
    onChangeRef.current = onTranscriptChange;
  }, [onTranscriptChange]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    setSupported(Boolean(SpeechRecognition));
    return () => {
      shouldRunRef.current = false;
      if (restartTimerRef.current) clearTimeout(restartTimerRef.current);
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
      }
    };
  }, []);

  const emit = useCallback((final: string) => {
    onChangeRef.current?.(final);
  }, []);

  const clearRestartTimer = () => {
    if (restartTimerRef.current) {
      clearTimeout(restartTimerRef.current);
      restartTimerRef.current = null;
    }
  };

  const stop = useCallback(() => {
    shouldRunRef.current = false;
    clearRestartTimer();
    if (recognitionRef.current) {
      try {
        recognitionRef.current.onresult = null;
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
    }
    setListening(false);
    setInterimText("");
    setFatal(false);
  }, []);

  const start = useCallback(() => {
    if (typeof window === "undefined") return;

    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setSupported(false);
      setFatal(true);
      setNotice("Voice input is unavailable in this browser. Type your answer below.");
      return false;
    }

    setNotice("");
    setFatal(false);

    try {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
      }

      const recognition: SpeechRecognitionLike = new SpeechRecognition();
      recognition.lang = languageRef.current;
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;

      recognition.onstart = () => {
        setListening(true);
        setInterimText("");
      };

      recognition.onresult = (event: any) => {
        if (!shouldRunRef.current) return;
        restartCountRef.current = 0;
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i];
          const transcript = result[0]?.transcript || "";
          if (result.isFinal) {
            finalRef.current = `${finalRef.current} ${transcript}`.replace(/\s+/g, " ").trim();
            setFinalText(finalRef.current);
          } else {
            interim += ` ${transcript}`;
          }
        }
        setInterimText(interim.trim());
        emit(`${finalRef.current} ${interim}`.replace(/\s+/g, " ").trim());
      };

      recognition.onerror = (event: any) => {
        const error = String(event?.error || "");
        if (error === "no-speech" || error === "aborted") return;

        if (FATAL_ERRORS.has(error)) {
          shouldRunRef.current = false;
          setListening(false);
          setFatal(true);
        }

        if (error === "not-allowed" || error === "service-not-allowed") {
          setNotice("Microphone permission was denied. Allow access or type your answer.");
        } else if (error === "audio-capture") {
          setNotice("No microphone was detected. Check your device or type your answer.");
        } else if (error === "network") {
          setNotice("Voice recognition lost its connection. Keep typing, or tap the mic again.");
        } else {
          setNotice(`Voice input paused (${error}). You can keep typing or tap the mic again.`);
        }
      };

      recognition.onend = () => {
        setListening(false);
        setInterimText("");

        if (!shouldRunRef.current) return;
        if (restartCountRef.current >= 6) {
          shouldRunRef.current = false;
          setFatal(true);
          setNotice("Voice input stopped. Tap the mic to continue, or type your answer.");
          return;
        }

        restartCountRef.current += 1;
        clearRestartTimer();
        restartTimerRef.current = setTimeout(() => {
          if (!shouldRunRef.current) return;
          try {
            recognition.start();
          } catch {
            // A slower restart is handled by the next user tap.
          }
        }, 280);
      };

      recognitionRef.current = recognition;
      shouldRunRef.current = true;
      restartCountRef.current = 0;
      recognition.start();
      return true;
    } catch {
      shouldRunRef.current = false;
      setListening(false);
      setFatal(true);
      setNotice("Could not start the microphone. Type your answer below.");
      return false;
    }
  }, [emit]);

  const reset = useCallback(() => {
    finalRef.current = "";
    setFinalText("");
    setInterimText("");
    emit("");
  }, [emit]);

  const setTranscript = useCallback(
    (text: string) => {
      finalRef.current = text;
      setFinalText(text);
      setInterimText("");
      emit(text);
    },
    [emit]
  );

  const transcript = `${finalText} ${interimText}`.replace(/\s+/g, " ").trim();

  return {
    supported,
    listening,
    transcript,
    finalText,
    interimText,
    notice,
    fatal,
    setNotice,
    start,
    stop,
    reset,
    setTranscript,
  };
}
