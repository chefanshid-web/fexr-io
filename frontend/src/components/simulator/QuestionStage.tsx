"use client";

import React from "react";
import type { SimulatorQuestionItem } from "@/lib/api";
import { categoryLabel } from "@/lib/simulator/room";
import { PlayIcon } from "@/components/simulator/Icons";

interface QuestionStageProps {
  question: SimulatorQuestionItem;
  currentNumber: number;
  total: number;
  company: string;
  speaking: boolean;
  onReplay: () => void;
}

export default function QuestionStage({
  question,
  currentNumber,
  total,
  company,
  speaking,
  onReplay,
}: QuestionStageProps) {
  return (
    <section aria-labelledby="interview-question" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center rounded-full border border-signal/30 bg-signal/10 px-3 py-1 text-[11px] font-semibold text-signal-400">
            {categoryLabel(question.category)}
          </span>
          <span className="text-[12px] text-mist-600">
            {company}
          </span>
        </div>

        <button
          type="button"
          onClick={onReplay}
          className="room-ghost !px-3 !py-1.5 text-[12px]"
          aria-label={speaking ? "Replay the question" : "Hear the question again"}
        >
          <PlayIcon size={14} />
          {speaking ? "Playing" : "Hear again"}
        </button>
      </div>

      <div className="relative">
        <span
          aria-hidden="true"
          className="absolute -left-4 top-1 hidden h-[calc(100%-0.5rem)] w-px bg-white/10 sm:block"
        />
        <h1
          id="interview-question"
          dir="auto"
          className="text-balance font-display text-[clamp(1.65rem,3.6vw,2.6rem)] font-medium leading-[1.18] tracking-[-0.01em] text-mist-100"
        >
          {question.question}
        </h1>
      </div>

      <p className="text-[12px] text-mist-600">
        Question {currentNumber} of {total}. Answer in your own words — specifics beat polish.
      </p>
    </section>
  );
}
