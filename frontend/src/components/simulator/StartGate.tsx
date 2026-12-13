"use client";

import React from "react";
import { ArrowRightIcon, CheckIcon, MicIcon, AlertIcon } from "@/components/simulator/Icons";
import type { RoomLanguage } from "@/lib/simulator/useSpeechSynthesis";

interface StartGateProps {
  role: string;
  company: string;
  language: RoomLanguage;
  onLanguageChange: (language: RoomLanguage) => void;
  micLevel: number;
  micActive: boolean;
  micError: string;
  testing: boolean;
  supported: boolean;
  onTestMic: () => void;
  onBegin: () => void;
}

const READY_POINTS = [
  "Five questions tailored to this role and employer.",
  "Speak naturally, or type if you are somewhere noisy.",
  "Coaching after every answer — or save it for the end.",
];

export default function StartGate({
  role,
  company,
  language,
  onLanguageChange,
  micLevel,
  micActive,
  micError,
  testing,
  supported,
  onTestMic,
  onBegin,
}: StartGateProps) {
  return (
    <main className="mx-auto flex min-h-[calc(100vh-4rem)] w-full max-w-2xl flex-col justify-center px-4 py-10 sm:px-6">
      <div className="room-panel animate-room-rise p-6 sm:p-9">
        <p className="text-[12px] font-medium text-signal-400">Voice interview room</p>

        <h1 className="mt-2 text-balance font-display text-[clamp(1.9rem,4.5vw,2.75rem)] font-medium leading-[1.15] text-mist-100">
          Five questions. One honest run-through.
        </h1>

        <p className="mt-3 max-w-xl text-[14px] leading-relaxed text-mist-300">
          You are interviewing for <span className="font-semibold text-mist-100">{role}</span> at{" "}
          <span className="font-semibold text-mist-100">{company}</span>. The interviewer reads each
          question aloud; you answer in your own words.
        </p>

        <ul className="mt-6 space-y-2.5">
          {READY_POINTS.map((point) => (
            <li key={point} className="flex items-start gap-2.5 text-[13px] text-mist-300">
              <CheckIcon size={15} className="mt-0.5 shrink-0 text-positive" />
              {point}
            </li>
          ))}
        </ul>

        <div className="mt-7 grid gap-3 sm:grid-cols-2">
          <div className="rounded-control border border-white/10 bg-white/[0.03] p-3.5">
            <p className="mb-2 text-[11px] font-medium text-mist-500">Answer language</p>
            <div className="flex gap-1.5">
              {(
                [
                  { id: "en-US" as const, label: "English" },
                  { id: "ar-SA" as const, label: "العربية" },
                ]
              ).map((option) => (
                <button
                  key={option.id}
                  type="button"
                  onClick={() => onLanguageChange(option.id)}
                  aria-pressed={language === option.id}
                  className={`flex-1 rounded-control border px-2 py-1.5 text-[12px] font-semibold transition-colors ${
                    language === option.id
                      ? "border-signal/40 bg-signal/15 text-signal-400"
                      : "border-white/10 text-mist-500 hover:text-mist-100"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-control border border-white/10 bg-white/[0.03] p-3.5">
            <p className="mb-2 text-[11px] font-medium text-mist-500">Microphone</p>
            <button
              type="button"
              onClick={onTestMic}
              disabled={!supported || testing}
              className="inline-flex w-full items-center justify-center gap-2 rounded-control border border-white/15 px-2.5 py-1.5 text-[12px] font-semibold text-mist-100 transition-colors hover:bg-white/5 disabled:opacity-45"
            >
              <MicIcon size={14} />
              {testing ? "Checking…" : micActive ? "Microphone ready" : "Test microphone"}
            </button>
            <div className="mt-2 flex h-4 items-end justify-center gap-1" aria-hidden="true">
              {[0, 1, 2, 3, 4].map((bar) => {
                const base = [0.45, 0.7, 1, 0.7, 0.45][bar];
                const scale = micActive ? Math.max(0.25, Math.min(1, micLevel * base * 2.2)) : 0.25;
                return (
                  <span
                    key={bar}
                    className={`w-1 rounded-full ${
                      micActive ? "bg-positive" : "bg-white/15"
                    }`}
                    style={{ height: "100%", transform: `scaleY(${scale})`, transformOrigin: "bottom" }}
                  />
                );
              })}
            </div>
            {micError ? (
              <p className="mt-1.5 flex items-start gap-1.5 text-[11px] leading-snug text-caution">
                <AlertIcon size={12} className="mt-0.5 shrink-0" />
                {micError}
              </p>
            ) : (
              <p className="mt-1.5 text-[11px] text-mist-600">
                {supported ? "A quick check prevents surprises." : "Voice input is unavailable here — typing works."}
              </p>
            )}
          </div>
        </div>

        <button type="button" onClick={onBegin} className="room-action mt-6 w-full">
          Begin interview
          <ArrowRightIcon size={16} />
        </button>

        <p className="mt-3 text-center text-[11px] text-mist-600">
          Your answers stay private to your account. You can leave and resume anytime.
        </p>
      </div>
    </main>
  );
}
