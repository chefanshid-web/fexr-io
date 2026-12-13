"use client";

import React, { useState } from "react";
import type { SimulatorEvaluationItem } from "@/lib/api";
import { formatClock, scoreClasses, scoreTone, strongestEvidence } from "@/lib/simulator/room";
import {
  ArrowRightIcon,
  PlayIcon,
  SparkIcon,
  TargetIcon,
} from "@/components/simulator/Icons";

interface CoachPanelProps {
  evaluation: SimulatorEvaluationItem;
  isLast: boolean;
  nextNumber: number;
  total: number;
  speaking: boolean;
  onHearModel: () => void;
  onNext: () => void;
}

export default function CoachPanel({
  evaluation,
  isLast,
  nextNumber,
  total,
  speaking,
  onHearModel,
  onNext,
}: CoachPanelProps) {
  const [expanded, setExpanded] = useState(false);
  const evidence = strongestEvidence(evaluation.answer_text);
  const tone = scoreTone(evaluation.score);
  const toneLabel =
    tone === "positive" ? "Strong answer" : tone === "caution" ? "Solid, needs proof" : "Needs a rebuild";

  return (
    <aside
      aria-labelledby="coach-heading"
      className="room-panel animate-room-rise space-y-5 p-5 sm:p-6 lg:sticky lg:top-24"
    >
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <p className="text-[12px] font-medium text-mist-500">Coach’s read</p>
          <h2
            id="coach-heading"
            className="text-balance text-[16px] font-semibold leading-snug text-mist-100"
          >
            What worked, and the next rep
          </h2>
        </div>
        <div className="shrink-0 text-right">
          <span
            className={`inline-flex items-baseline gap-1 rounded-full border px-2.5 py-1 text-[13px] font-bold tabular-nums ${scoreClasses(
              evaluation.score
            )}`}
          >
            {evaluation.score}
            <span className="text-[10px] font-semibold">/100</span>
          </span>
          <p className="mt-1.5 whitespace-nowrap text-[11px] text-mist-600">{toneLabel}</p>
        </div>
      </header>

      {evaluation.strengths.length ? (
        <div className="flex flex-wrap gap-1.5">
          {evaluation.strengths.slice(0, 3).map((strength) => (
            <span
              key={strength}
              className="rounded-full border border-positive/25 bg-positive/10 px-2.5 py-1 text-[11px] font-medium text-positive"
            >
              {strength}
            </span>
          ))}
        </div>
      ) : null}

      <div className="space-y-2 rounded-control border border-white/10 bg-white/[0.03] p-4">
        <div className="flex items-center gap-2 text-[11px] font-semibold text-caution">
          <SparkIcon size={14} />
          One change to make
        </div>
        <p className="text-[13.5px] leading-relaxed text-mist-300">
          {evaluation.improvement_tip}
        </p>
      </div>

      {evidence ? (
        <div className="space-y-1.5 border-l-2 border-signal/50 pl-3.5">
          <p className="text-[11px] font-medium text-mist-500">
            {evidence.kind === "metric" ? "Evidence from your answer" : "Your clearest line"}
          </p>
          <p className="text-[13px] italic leading-relaxed text-mist-300">
            “{evidence.quote}”
          </p>
          {evidence.kind === "claim" ? (
            <p className="text-[11px] text-mist-600">
              No measurable result detected. Add a percentage, amount, or timeframe.
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="space-y-2 rounded-control border border-signal/20 bg-signal/5 p-4">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-[11px] font-semibold text-signal-400">
            <TargetIcon size={14} />
            Model STAR answer
          </div>
          <button
            type="button"
            onClick={onHearModel}
            className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-signal-400 transition-colors hover:text-mist-100"
          >
            <PlayIcon size={12} />
            {speaking ? "Playing" : "Hear it"}
          </button>
        </div>
        <p
          className={`text-[13.5px] leading-relaxed text-mist-300 ${
            expanded ? "" : "line-clamp-5"
          }`}
        >
          {evaluation.star_rewrite}
        </p>
        <button
          type="button"
          onClick={() => setExpanded((current) => !current)}
          className="text-[11px] font-medium text-mist-500 transition-colors hover:text-mist-100"
        >
          {expanded ? "Show less" : "Read full answer"}
        </button>
      </div>

      <div className="flex items-center justify-between gap-3 text-[11px] text-mist-600">
        <span>Question {evaluation.question_index}</span>
        {typeof evaluation.audio_duration_seconds === "number" && evaluation.audio_duration_seconds > 0 ? (
          <span>Spoken {formatClock(evaluation.audio_duration_seconds)}</span>
        ) : (
          <span>Typed answer</span>
        )}
      </div>

      <button type="button" onClick={onNext} className="room-action w-full">
        {isLast ? "Open final scorecard" : `Next question (${nextNumber} of ${total})`}
        <ArrowRightIcon size={16} />
      </button>
    </aside>
  );
}
