"use client";

import React from "react";
import { MicIcon, StopIcon, ClockIcon } from "@/components/simulator/Icons";
import { formatClock } from "@/lib/simulator/room";

interface MicControlProps {
  listening: boolean;
  level: number;
  active: boolean;
  seconds: number;
  supported: boolean;
  disabled?: boolean;
  submitting?: boolean;
  onToggle: () => void;
}

export default function MicControl({
  listening,
  level,
  active,
  seconds,
  supported,
  disabled = false,
  submitting = false,
  onToggle,
}: MicControlProps) {
  const ringScale = 1 + Math.min(0.45, level * 0.45);
  const isDisabled = disabled || submitting || !supported;

  const caption = !supported
    ? "Voice input is unavailable in this browser. Type your answer below."
    : submitting
    ? "Saving your answer…"
    : listening
    ? "Listening. Tap to stop."
    : "Tap to speak, or type below.";

  return (
    <div className="flex flex-col items-center gap-3.5">
      <div className="relative grid h-[104px] w-[104px] place-items-center">
        {/* Breathing halo when the analyser is unavailable */}
        {listening && !active ? (
          <span
            aria-hidden="true"
            className="absolute inset-0 rounded-full border border-critical/40 animate-room-breathe"
          />
        ) : null}

        {/* Live amplitude ring */}
        <span
          aria-hidden="true"
          className={`absolute inset-0 rounded-full border transition-transform duration-100 ease-out ${
            listening ? "border-critical/50" : "border-signal/35"
          }`}
          style={{ transform: `scale(${listening ? ringScale : 1})` }}
        />
        <span
          aria-hidden="true"
          className={`absolute inset-2 rounded-full border transition-transform duration-150 ease-out ${
            listening ? "border-critical/35" : "border-white/10"
          }`}
          style={{ transform: `scale(${listening ? 1 + level * 0.18 : 1})` }}
        />

        <button
          type="button"
          onClick={onToggle}
          disabled={isDisabled}
          aria-pressed={listening}
          aria-label={listening ? "Stop recording your answer" : "Start recording your answer"}
          className={`relative z-10 grid h-[76px] w-[76px] place-items-center rounded-full text-white shadow-room transition duration-200 ease-room disabled:opacity-45 ${
            listening ? "bg-rose-600 hover:bg-rose-700" : "bg-signal-600 hover:bg-signal-700"
          }`}
        >
          {listening ? <StopIcon size={26} /> : <MicIcon size={28} />}
        </button>
      </div>

      <div className="flex min-h-[22px] items-center gap-2 text-[13px] text-mist-300">
        {listening ? (
          <>
            <ClockIcon size={14} className="text-critical" />
            <span className="tabular-nums">{formatClock(seconds)}</span>
            <span className="text-mist-600">recording</span>
          </>
        ) : (
          <span className="text-mist-500">{caption}</span>
        )}
      </div>

      <span role="status" className="sr-only">
        {listening ? "Recording started" : submitting ? "Saving answer" : "Recording stopped"}
      </span>
    </div>
  );
}
