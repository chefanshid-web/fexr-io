"use client";

import React, { useEffect } from "react";
import type { SimulatorEvaluationItem, SimulatorQuestionItem } from "@/lib/api";
import { categoryLabel, scoreClasses } from "@/lib/simulator/room";
import { CloseIcon, HistoryIcon } from "@/components/simulator/Icons";

interface AnswersDrawerProps {
  open: boolean;
  evaluations: SimulatorEvaluationItem[];
  questions: SimulatorQuestionItem[];
  onClose: () => void;
}

export default function AnswersDrawer({
  open,
  evaluations,
  questions,
  onClose,
}: AnswersDrawerProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const ordered = [...evaluations].sort((a, b) => a.question_index - b.question_index);

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm">
      <button
        type="button"
        aria-label="Close answers"
        onClick={onClose}
        className="absolute inset-0 cursor-default"
        tabIndex={-1}
      />

      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="answers-title"
        className="relative flex h-full w-full max-w-md flex-col border-l border-white/10 bg-ink-950 shadow-room"
      >
        <header className="flex items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
          <div>
            <h2 id="answers-title" className="text-[16px] font-semibold text-mist-100">
              Your answers
            </h2>
            <p className="text-[11px] text-mist-600">
              {ordered.length} of {questions.length} reviewed
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close answers"
            className="rounded-control p-2 text-mist-500 transition-colors hover:bg-white/5 hover:text-mist-100"
          >
            <CloseIcon size={18} />
          </button>
        </header>

        <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
          {ordered.length === 0 ? (
            <div className="mt-16 text-center">
              <HistoryIcon size={28} className="mx-auto text-mist-600" />
              <p className="mt-3 text-[13px] text-mist-500">
                Answers appear here as you complete questions.
              </p>
            </div>
          ) : (
            ordered.map((evaluation) => {
              const question = questions.find(
                (item) => item.index === evaluation.question_index
              );
              return (
                <article
                  key={evaluation.question_index}
                  className="rounded-panel border border-white/10 bg-white/[0.02] p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-medium text-mist-500">
                      Q{evaluation.question_index}
                      {question ? ` · ${categoryLabel(question.category)}` : ""}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-bold tabular-nums ${scoreClasses(
                        evaluation.score
                      )}`}
                    >
                      {evaluation.score}
                    </span>
                  </div>

                  <p className="mt-2 text-[13.5px] font-medium leading-snug text-mist-100">
                    {evaluation.question}
                  </p>

                  <p className="mt-2 line-clamp-3 text-[12.5px] leading-relaxed text-mist-300">
                    {evaluation.answer_text || "No answer recorded."}
                  </p>

                  <details className="mt-2.5">
                    <summary className="cursor-pointer text-[11px] font-semibold text-signal-400">
                      Coach’s note
                    </summary>
                    <p className="mt-2 text-[12px] leading-relaxed text-mist-300">
                      {evaluation.improvement_tip}
                    </p>
                    <p className="mt-2 text-[12px] leading-relaxed text-mist-500">
                      {evaluation.star_rewrite}
                    </p>
                  </details>
                </article>
              );
            })
          )}
        </div>
      </aside>
    </div>
  );
}
