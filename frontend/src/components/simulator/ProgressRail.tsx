"use client";

import React from "react";
import type { SimulatorEvaluationItem, SimulatorQuestionItem } from "@/lib/api";
import { categoryLabel } from "@/lib/simulator/room";

interface ProgressRailProps {
  questions: SimulatorQuestionItem[];
  currentNumber: number;
  evaluations: SimulatorEvaluationItem[];
}

export default function ProgressRail({
  questions,
  currentNumber,
  evaluations,
}: ProgressRailProps) {
  const total = Math.max(1, questions.length);
  const activeQuestion = questions[currentNumber - 1];

  return (
    <div className="space-y-2.5">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-[12px] font-medium text-mist-500">
          Question <span className="text-mist-100">{currentNumber}</span> of {total}
          {activeQuestion ? (
            <span className="text-mist-600"> · {categoryLabel(activeQuestion.category)}</span>
          ) : null}
        </p>
        <p className="hidden text-[12px] text-mist-600 sm:block">
          {evaluations.length} answered
        </p>
      </div>

      <div
        role="progressbar"
        aria-valuemin={1}
        aria-valuemax={total}
        aria-valuenow={currentNumber}
        aria-valuetext={`Question ${currentNumber} of ${total}`}
        className="flex gap-1.5"
      >
        {questions.map((question, index) => {
          const isAnswered = evaluations.some(
            (evaluation) => evaluation.question_index === question.index
          );
          const isActive = index + 1 === currentNumber;
          return (
            <span
              key={question.index}
              className={`h-1.5 flex-1 rounded-full transition-colors duration-300 ease-room ${
                isActive
                  ? "bg-signal"
                  : isAnswered
                  ? "bg-signal/45"
                  : "bg-white/10"
              }`}
            />
          );
        })}
      </div>

      <div
        className="hidden gap-1.5 sm:grid"
        style={{ gridTemplateColumns: `repeat(${total}, minmax(0, 1fr))` }}
      >
        {questions.map((question, index) => (
          <span
            key={`label-${question.index}`}
            className={`truncate text-[11px] leading-4 ${
              index + 1 === currentNumber ? "text-mist-300" : "text-mist-600"
            }`}
          >
            {categoryLabel(question.category)}
          </span>
        ))}
      </div>
    </div>
  );
}
