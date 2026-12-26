// frontend/src/components/SupportModal.tsx
"use client";

import React, { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

interface SupportModalProps {
  isOpen: boolean;
  onClose: () => void;
  applicationId?: string;
  transactionId?: string;
  defaultSubject?: string;
}

export default function SupportModal({
  isOpen,
  onClose,
  applicationId,
  transactionId,
  defaultSubject = "",
}: SupportModalProps) {
  const [subject, setSubject] = useState(defaultSubject);
  const [message, setMessage] = useState("");
  const [statusState, setStatusState] = useState<"idle" | "sending" | "success">("idle");
  const [error, setError] = useState("");
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (isOpen) {
      setSubject(defaultSubject);
      setError("");
      setStatusState("idle");
    }
  }, [isOpen, defaultSubject]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && statusState !== "sending") {
        onClose();
        return;
      }
      if (e.key !== "Tab" || !dialogRef.current) return;
      const items = dialogRef.current.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
      );
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (!dialogRef.current.contains(document.activeElement)) {
        e.preventDefault();
        first.focus();
      } else if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen, statusState, onClose]);

  useEffect(() => {
    return () => {
      if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
    };
  }, []);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (statusState === "sending" || statusState === "success") return;
    const cleanSubject = (subject.trim() || "Candidate Support Request");
    const cleanMessage = message.trim();
    if (cleanSubject.length < 2) {
      setError("Subject must be at least 2 characters.");
      return;
    }
    if (cleanMessage.length < 5) {
      setError("Please describe the issue in at least 5 characters.");
      return;
    }

    setError("");
    setStatusState("sending");

    try {
      await api.createSupportTicket({
        subject: cleanSubject,
        message: cleanMessage,
        application_id: applicationId,
        transaction_id: transactionId,
      });

      setStatusState("success");
      if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
      closeTimerRef.current = setTimeout(() => {
        setStatusState("idle");
        setMessage("");
        onClose();
      }, 1500);
    } catch (err) {
      console.error("Support ticket creation error:", err);
      setError(err instanceof Error ? err.message : "Failed to open support ticket. Please try again.");
      setStatusState("idle");
    }
  };

  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-label="Support and Dispute Ticket"
      onClick={(e) => {
        if (e.target === e.currentTarget && statusState !== "sending") onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 animate-in fade-in duration-200"
    >
      <div className="bg-white text-gray-900 rounded-2xl max-w-md w-full p-6 shadow-2xl border border-gray-100 space-y-4 animate-in slide-in-from-bottom-4 duration-300">
        <div className="flex items-center justify-between border-b border-gray-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="text-xl" aria-hidden="true">🛡️</span>
            <div>
              <h3 className="text-base font-bold text-gray-900">Support &amp; Dispute Ticket</h3>
              <p className="text-[11px] text-gray-500">Report an issue with an application or line manager contact</p>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close support dialog"
            disabled={statusState === "sending"}
            onClick={onClose}
            className="text-gray-400 hover:text-gray-700 font-bold p-1 hover:scale-105 active:scale-95 transition-transform cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            ✕
          </button>
        </div>

        {error && (
          <div role="alert" className="bg-red-50 border border-red-200 text-red-700 text-xs p-3 rounded-lg flex items-center justify-between">
            <span>{error}</span>
            <button type="button" aria-label="Dismiss error" onClick={() => setError("")} className="font-bold ml-2">✕</button>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div>
            <label htmlFor="support-modal-subject" className="block text-xs font-semibold text-gray-700 mb-1">Subject</label>
            <input
              id="support-modal-subject"
              name="subject"
              type="text"
              minLength={2}
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="e.g. Line Manager contact bounced or inaccurate"
              required
              className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs text-gray-900 focus:ring-2 focus:ring-blue-600 outline-none transition-all"
            />
          </div>

          <div>
            <label htmlFor="support-modal-message" className="block text-xs font-semibold text-gray-700 mb-1">Message / Details</label>
            <textarea
              id="support-modal-message"
              name="message"
              rows={4}
              minLength={5}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Describe the issue in detail. If this is a line manager dispute, our admin team will review and refund your credit upon verification."
              required
              className="w-full px-3.5 py-2.5 border border-gray-300 rounded-xl text-xs text-gray-900 focus:ring-2 focus:ring-blue-600 outline-none resize-none font-sans transition-all"
            />
          </div>

          <div className="bg-blue-50 border border-blue-100 p-3 rounded-xl text-[11px] text-blue-800">
            💡 Verified contact disputes are refunded automatically with +1 credit directly to your account.
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              disabled={statusState === "sending"}
              onClick={onClose}
              className="px-4 py-2 border border-gray-300 text-gray-700 rounded-xl text-xs font-semibold hover:bg-gray-50 hover:scale-105 active:scale-95 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={statusState === "sending" || statusState === "success" || !message.trim()}
              className={`px-5 py-2 text-white font-bold rounded-xl text-xs shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer disabled:cursor-not-allowed ${
                statusState === "success"
                  ? "bg-emerald-600"
                  : "bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300"
              }`}
            >
              {statusState === "sending" ? (
                <>
                  <span className="inline-block animate-spin">⏳</span>
                  Sending...
                </>
              ) : statusState === "success" ? (
                <>
                  <span>✓</span> Ticket Open
                </>
              ) : (
                "Submit Ticket"
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

