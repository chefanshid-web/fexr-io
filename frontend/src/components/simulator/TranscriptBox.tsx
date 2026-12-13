"use client";

import React, { useEffect, useRef } from "react";
import { wordCount } from "@/lib/simulator/room";

interface TranscriptBoxProps {
  value: string;
  onChange: (value: string) => void;
  onClear: () => void;
  disabled?: boolean;
  listening?: boolean;
  placeholder?: string;
}

export default function TranscriptBox({
  value,
  onChange,
  onClear,
  disabled = false,
  listening = false,
  placeholder = "Your spoken words appear here. You can edit before submitting.",
}: TranscriptBoxProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const words = wordCount(value);

  useEffect(() => {
    const node = textareaRef.current;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(260, Math.max(128, node.scrollHeight))}px`;
  }, [value]);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-3">
        <label htmlFor="spoken-transcript" className="text-[12px] font-medium text-mist-500">
          Live transcript
        </label>
        <div className="flex items-center gap-3">
          <span className="text-[11px] tabular-nums text-mist-600">
            {words} {words === 1 ? "word" : "words"}
          </span>
          {value ? (
            <button
              type="button"
              onClick={onClear}
              disabled={disabled}
              className="text-[11px] font-medium text-mist-500 transition-colors hover:text-mist-100 disabled:opacity-40"
            >
              Clear
            </button>
          ) : null}
        </div>
      </div>

      <textarea
        ref={textareaRef}
        id="spoken-transcript"
        dir="auto"
        rows={4}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
        placeholder={listening ? "Listening…" : placeholder}
        className={`w-full resize-none rounded-panel border bg-ink-950 px-4 py-3.5 text-[15px] leading-relaxed text-mist-100 placeholder:text-mist-600 transition-colors duration-200 disabled:opacity-60 ${
          listening ? "border-critical/40" : "border-white/10 hover:border-white/15"
        }`}
      />

      <p className="text-[11px] text-mist-600">
        Aim for one clear situation, the action you took, and a result with a number.
      </p>
    </div>
  );
}
