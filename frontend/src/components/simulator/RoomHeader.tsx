"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import Logo from "@/components/Logo";
import {
  ArrowLeftIcon,
  CheckIcon,
  HistoryIcon,
  MenuIcon,
  TargetIcon,
  VolumeIcon,
  VolumeOffIcon,
} from "@/components/simulator/Icons";
import type { RoomLanguage } from "@/lib/simulator/useSpeechSynthesis";
import type { RoomMode } from "@/lib/simulator/room";

interface RoomHeaderProps {
  role: string;
  company: string;
  currentNumber: number;
  total: number;
  mode: RoomMode;
  onModeChange: (mode: RoomMode) => void;
  muted: boolean;
  onToggleMute: () => void;
  language: RoomLanguage;
  onLanguageChange: (language: RoomLanguage) => void;
  historyCount: number;
  onOpenHistory: () => void;
  onOpenScorecard: () => void;
  onExit: () => void;
}

function ModeToggle({
  mode,
  onModeChange,
  className = "",
}: {
  mode: RoomMode;
  onModeChange: (mode: RoomMode) => void;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label="Interview mode"
      className={`rounded-full border border-white/10 bg-white/[0.03] p-0.5 ${className}`}
    >
      {(
        [
          { id: "coach" as const, label: "Coach" },
          { id: "realistic" as const, label: "Realistic" },
        ]
      ).map((option) => (
        <button
          key={option.id}
          type="button"
          onClick={() => onModeChange(option.id)}
          aria-pressed={mode === option.id}
          className={`rounded-full px-3 py-1.5 text-[11.5px] font-semibold transition-colors duration-200 ${
            mode === option.id
              ? "bg-signal-600 text-white"
              : "text-mist-500 hover:text-mist-100"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

export default function RoomHeader({
  role,
  company,
  currentNumber,
  total,
  mode,
  onModeChange,
  muted,
  onToggleMute,
  language,
  onLanguageChange,
  historyCount,
  onOpenHistory,
  onOpenScorecard,
  onExit,
}: RoomHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!menuOpen) return;

    const onClick = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setMenuOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };

    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  return (
    <header className="sticky top-0 z-30 border-b border-white/10 bg-ink-950/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4 sm:px-6">
        <button
          type="button"
          onClick={onExit}
          className="inline-flex items-center gap-1.5 rounded-control px-2.5 py-2 text-[12px] font-medium text-mist-500 transition-colors hover:bg-white/5 hover:text-mist-100"
          aria-label="Leave the interview room"
        >
          <ArrowLeftIcon size={16} />
          <span className="hidden sm:inline">Leave</span>
        </button>

        <span aria-hidden="true" className="hidden h-6 w-px bg-white/10 sm:block" />

        <Link href="/dashboard" className="hidden shrink-0 items-center sm:flex" aria-label="FLEXIR.AI dashboard">
          <Logo size="sm" variant="light" showText={false} />
        </Link>

        <div className="min-w-0 flex-1">
          <p className="truncate text-[13px] font-semibold text-mist-100">{role}</p>
          <p className="truncate text-[11px] text-mist-600">
            {company} · Question {currentNumber} of {total}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-2" ref={menuRef}>
          <ModeToggle mode={mode} onModeChange={onModeChange} className="hidden sm:inline-flex" />

          <button
            type="button"
            onClick={() => setMenuOpen((current) => !current)}
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-label="Interview settings"
            className="grid h-9 w-9 place-items-center rounded-control border border-white/10 text-mist-300 transition-colors hover:bg-white/5 hover:text-mist-100"
          >
            <MenuIcon size={18} />
          </button>

          {menuOpen ? (
            <div
              role="menu"
              aria-label="Interview settings"
              className="absolute right-4 top-[60px] z-40 w-64 rounded-panel border border-white/10 bg-ink-900 p-2 shadow-room animate-room-rise sm:right-6"
            >
              <div className="space-y-1.5 px-2 py-2">
                <p className="text-[11px] font-medium text-mist-500">Answer language</p>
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
                      className={`flex-1 rounded-control border px-2.5 py-1.5 text-[12px] font-semibold transition-colors ${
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

              <div className="my-1 h-px bg-white/10" />

              <div className="px-2 py-1.5">
                <p className="mb-1.5 text-[11px] font-medium text-mist-500">Mode</p>
                <ModeToggle mode={mode} onModeChange={onModeChange} className="flex sm:hidden" />
                <p className="hidden text-[11px] leading-relaxed text-mist-600 sm:block">
                  {mode === "coach"
                    ? "Feedback after every answer."
                    : "Feedback only on the final scorecard."}
                </p>
              </div>

              <div className="my-1 h-px bg-white/10" />

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onToggleMute();
                }}
                className="flex w-full items-center justify-between rounded-control px-2.5 py-2 text-[12.5px] text-mist-300 transition-colors hover:bg-white/5 hover:text-mist-100"
              >
                <span className="inline-flex items-center gap-2">
                  {muted ? <VolumeOffIcon size={15} /> : <VolumeIcon size={15} />}
                  Interviewer voice
                </span>
                <span className="text-[11px] text-mist-600">{muted ? "Off" : "On"}</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onOpenHistory();
                }}
                disabled={historyCount === 0}
                className="flex w-full items-center justify-between rounded-control px-2.5 py-2 text-[12.5px] text-mist-300 transition-colors hover:bg-white/5 hover:text-mist-100 disabled:opacity-40"
              >
                <span className="inline-flex items-center gap-2">
                  <HistoryIcon size={15} />
                  Review answers
                </span>
                <span className="text-[11px] text-mist-600">{historyCount}</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onOpenScorecard();
                }}
                disabled={historyCount === 0}
                className="flex w-full items-center gap-2 rounded-control px-2.5 py-2 text-[12.5px] text-mist-300 transition-colors hover:bg-white/5 hover:text-mist-100 disabled:opacity-40"
              >
                <TargetIcon size={15} />
                Open scorecard
              </button>

              <div className="my-1 h-px bg-white/10" />

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onExit();
                }}
                className="flex w-full items-center gap-2 rounded-control px-2.5 py-2 text-[12.5px] text-critical transition-colors hover:bg-critical/10"
              >
                Leave interview
              </button>

              <p className="flex items-center gap-1.5 px-2.5 pb-1.5 pt-2 text-[10.5px] text-mist-600">
                <CheckIcon size={11} className="text-positive" />
                Progress is saved automatically
              </p>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  );
}
