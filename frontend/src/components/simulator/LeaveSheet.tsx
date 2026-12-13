"use client";

import React, { useEffect } from "react";
import { CloseIcon } from "@/components/simulator/Icons";

interface LeaveSheetProps {
  open: boolean;
  answered: number;
  total: number;
  onStay: () => void;
  onLeave: () => void;
}

export default function LeaveSheet({ open, answered, total, onStay, onLeave }: LeaveSheetProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onStay();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onStay]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 p-4 backdrop-blur-sm sm:items-center">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="leave-title"
        className="room-panel w-full max-w-md animate-room-rise p-6"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="leave-title" className="text-[18px] font-semibold text-mist-100">
              Leave the room?
            </h2>
            <p className="mt-1.5 text-[13px] leading-relaxed text-mist-300">
              {answered > 0
                ? `${answered} of ${total} answers are saved. You can resume this interview from the simulator hub.`
                : "Your interview has not started yet. Nothing will be lost."}
            </p>
          </div>
          <button
            type="button"
            onClick={onStay}
            aria-label="Close and stay in the interview"
            className="rounded-control p-1.5 text-mist-500 transition-colors hover:bg-white/5 hover:text-mist-100"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button type="button" onClick={onLeave} className="room-ghost">
            Leave and save
          </button>
          <button type="button" onClick={onStay} className="room-action" autoFocus>
            Stay in the room
          </button>
        </div>
      </div>
    </div>
  );
}
