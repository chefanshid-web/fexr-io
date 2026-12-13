"use client";

import React from "react";
import Link from "next/link";
import type {
  SimulatorEvaluationItem,
  SimulatorSummary,
} from "@/lib/api";
import {
  computeStats,
  overallScore,
  scoreClasses,
  strongestEvidence,
} from "@/lib/simulator/room";
import {
  AlertIcon,
  ArrowRightIcon,
  DownloadIcon,
  PlayIcon,
  PulseIcon,
  RefreshIcon,
  TrendIcon,
} from "@/components/simulator/Icons";

interface ScorecardReportProps {
  sessionId: string;
  role: string;
  company: string;
  status: string;
  totalQuestions: number;
  evaluations: SimulatorEvaluationItem[];
  summary?: SimulatorSummary | null;
  sessionOverall?: number | null;
  restarting: boolean;
  speaking: boolean;
  onPracticeAgain: () => void;
  onSpeak: (text: string) => void;
}

export default function ScorecardReport({
  sessionId,
  role,
  company,
  status,
  totalQuestions,
  evaluations,
  summary,
  sessionOverall,
  restarting,
  speaking,
  onPracticeAgain,
  onSpeak,
}: ScorecardReportProps) {
  const stats = computeStats(evaluations);
  const overall = overallScore(evaluations, sessionOverall, summary?.overall_score);
  const isComplete = status === "completed";

  const readiness =
    summary?.readiness_label ||
    (overall === null
      ? "Not scored yet"
      : overall >= 85
      ? "Executive Ready"
      : overall >= 70
      ? "Strong Contender"
      : "Needs Refinement");

  let summaryText: string;
  if (summary?.executive_summary) {
    summaryText = summary.executive_summary;
  } else if (overall === null || !stats) {
    summaryText =
      "No answers have been scored yet. Continue the interview and your report will build as you go.";
  } else {
    const weakest = evaluations.reduce((lowest, item) =>
      item.score < lowest.score ? item : lowest
    );
    summaryText = `Across ${evaluations.length} of ${totalQuestions} questions, your average is ${overall}%. Your strongest answer scored ${stats.best}%; question ${weakest.question_index} is the one to practise next.`;
  }

  const ringCirc = 2 * Math.PI * 54;
  const ringOffset = overall === null ? ringCirc : ringCirc - (overall / 100) * ringCirc;

  const clarity = typeof summary?.clarity_score === "number" ? summary.clarity_score : null;
  const confidence =
    typeof summary?.confidence_score === "number" ? summary.confidence_score : null;

  return (
    <div className="space-y-8">
      {!isComplete ? (
        <div className="no-print flex flex-col gap-3 rounded-control border border-caution/30 bg-caution/10 px-4 py-3 text-[12.5px] text-caution sm:flex-row sm:items-center sm:justify-between">
          <span>
            This interview is still in progress. You can keep answering or review what is already
            scored.
          </span>
          <Link href={`/simulator/chat/${sessionId}`} className="room-action !py-2 !text-[12px]">
            Continue interview
            <ArrowRightIcon size={14} />
          </Link>
        </div>
      ) : null}

      <section className="room-panel print-plain overflow-hidden">
        <div className="grid gap-7 p-6 sm:p-8 lg:grid-cols-[auto_minmax(0,1fr)] lg:items-center">
          <div className="flex items-center gap-5">
            <div
              className="relative grid h-32 w-32 shrink-0 place-items-center"
              role="img"
              aria-label={
                overall === null
                  ? "No readiness score yet"
                  : `Readiness score ${overall} out of 100`
              }
            >
              <svg className="h-full w-full -rotate-90" viewBox="0 0 124 124" aria-hidden="true">
                <circle
                  cx="62"
                  cy="62"
                  r="54"
                  fill="none"
                  stroke="rgba(255,255,255,0.08)"
                  strokeWidth="7"
                />
                <circle
                  cx="62"
                  cy="62"
                  r="54"
                  fill="none"
                  stroke="var(--room-signal)"
                  strokeWidth="7"
                  strokeLinecap="round"
                  strokeDasharray={ringCirc}
                  strokeDashoffset={ringOffset}
                  className="transition-[stroke-dashoffset] duration-1000 ease-room"
                />
              </svg>
              <div className="absolute text-center">
                <span className="font-display text-[44px] leading-none text-mist-100">
                  {overall === null ? "—" : overall}
                </span>
                <span className="mt-1 block text-[10px] font-semibold uppercase tracking-[0.08em] text-mist-600">
                  of 100
                </span>
              </div>
            </div>

            <div className="min-w-0">
              <p className="text-[12px] font-medium text-signal-400">Readiness score</p>
              <h1 className="mt-1 text-balance font-display text-[clamp(1.7rem,3.4vw,2.3rem)] font-medium leading-tight text-mist-100">
                {readiness}
              </h1>
              <p className="mt-1.5 text-[12.5px] text-mist-500">
                {evaluations.length} of {totalQuestions} questions evaluated
              </p>
            </div>
          </div>

          <div className="space-y-4 lg:border-l lg:border-white/10 lg:pl-7">
            <div>
              <p className="text-[12px] font-medium text-mist-500">{role}</p>
              <p className="text-[12px] text-mist-600">{company}</p>
            </div>
            <p className="max-w-prose text-[13.5px] leading-relaxed text-mist-300">{summaryText}</p>

            <div className="no-print flex flex-wrap gap-2">
              <button
                type="button"
                onClick={onPracticeAgain}
                disabled={restarting}
                className="room-action !py-2.5 !text-[12.5px]"
              >
                <RefreshIcon size={15} />
                {restarting ? "Starting…" : "Practice again"}
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="room-ghost !py-2.5 !text-[12.5px]"
              >
                <DownloadIcon size={15} />
                Save as PDF
              </button>
            </div>
          </div>
        </div>
      </section>

      {stats ? (
        <section aria-label="Score breakdown" className="grid gap-3 sm:grid-cols-3">
          {[
            { label: "Best answer", value: `${stats.best}%`, icon: TrendIcon },
            { label: "Needs another rep", value: `${stats.weakest}%`, icon: AlertIcon },
            {
              label: "Consistency",
              value: stats.consistency === null ? "—" : `${stats.consistency}%`,
              icon: PulseIcon,
            },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.label} className="room-panel print-plain flex items-center gap-4 p-5">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full border border-white/10 text-mist-500">
                  <Icon size={16} />
                </span>
                <div>
                  <p className="text-[11px] font-medium text-mist-500">{item.label}</p>
                  <p className="text-[22px] font-semibold leading-tight tabular-nums text-mist-100">
                    {item.value}
                  </p>
                </div>
              </div>
            );
          })}
        </section>
      ) : null}

      {clarity !== null || confidence !== null ? (
        <section
          aria-label="Derived interview metrics"
          className="room-panel print-plain space-y-3 p-5 sm:p-6"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-[15px] font-semibold text-mist-100">Delivery signals</h2>
            <p className="text-[11px] text-mist-600">
              Derived from your scored answers, not a separate recording analysis.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            {[
              {
                label: "STAR clarity",
                value: clarity,
                body: "How consistently your answers hold the Situation → Task → Action → Result shape.",
              },
              {
                label: "Executive readiness",
                value: confidence,
                body: "Conviction and role alignment across the full set of answers.",
              },
            ]
              .filter((item) => item.value !== null)
              .map((item) => (
                <div
                  key={item.label}
                  className="flex items-center gap-4 rounded-control border border-white/10 bg-white/[0.02] p-4"
                >
                  <div className="relative grid h-16 w-16 shrink-0 place-items-center">
                    <svg className="h-full w-full -rotate-90" viewBox="0 0 72 72" aria-hidden="true">
                      <circle
                        cx="36"
                        cy="36"
                        r="30"
                        fill="none"
                        stroke="rgba(255,255,255,0.08)"
                        strokeWidth="5"
                      />
                      <circle
                        cx="36"
                        cy="36"
                        r="30"
                        fill="none"
                        stroke="var(--room-signal)"
                        strokeWidth="5"
                        strokeLinecap="round"
                        strokeDasharray={2 * Math.PI * 30}
                        strokeDashoffset={
                          2 * Math.PI * 30 - ((item.value as number) / 10) * (2 * Math.PI * 30)
                        }
                      />
                    </svg>
                    <span className="absolute text-[15px] font-semibold tabular-nums text-mist-100">
                      {item.value}
                    </span>
                  </div>
                  <div className="min-w-0">
                    <p className="text-[12.5px] font-semibold text-mist-100">{item.label}</p>
                    <p className="mt-0.5 text-[11.5px] leading-relaxed text-mist-500">
                      {item.body}
                    </p>
                  </div>
                </div>
              ))}
          </div>
        </section>
      ) : null}

      <section className="space-y-4">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="text-[16px] font-semibold text-mist-100">Question by question</h2>
          <span className="text-[11px] text-mist-600">{evaluations.length} scored</span>
        </div>

        {evaluations.length === 0 ? (
          <div className="room-panel p-8 text-center">
            <p className="text-[13.5px] text-mist-300">
              No answers yet. Your report builds as you complete questions.
            </p>
            <Link href={`/simulator/chat/${sessionId}`} className="room-action mt-4 !text-[12.5px]">
              Open the interview room
              <ArrowRightIcon size={14} />
            </Link>
          </div>
        ) : (
          <div className="space-y-4">
            {evaluations.map((evaluation) => {
              const evidence = strongestEvidence(evaluation.answer_text);
              const toneClass = scoreClasses(evaluation.score);
              return (
                <article
                  key={evaluation.question_index}
                  className="room-panel print-plain space-y-4 p-5 sm:p-6"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[12px] font-semibold text-mist-500">
                      Question {evaluation.question_index}
                    </span>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[12px] font-bold tabular-nums ${toneClass}`}
                    >
                      {evaluation.score}%
                    </span>
                  </div>

                  <p className="text-[15px] font-medium leading-snug text-mist-100">
                    {evaluation.question}
                  </p>

                  <details className="group">
                    <summary className="cursor-pointer text-[11px] font-semibold text-mist-500 transition-colors hover:text-mist-100">
                      Your answer
                    </summary>
                    <p className="mt-2 whitespace-pre-wrap text-[13px] leading-relaxed text-mist-300">
                      {evaluation.answer_text}
                    </p>
                  </details>

                  {evidence ? (
                    <div className="border-l-2 border-signal/50 pl-3.5">
                      <p className="text-[10.5px] font-medium text-mist-500">
                        {evidence.kind === "metric" ? "Evidence" : "Strongest line"}
                      </p>
                      <p className="mt-1 text-[12.5px] italic leading-relaxed text-mist-300">
                        “{evidence.quote}”
                      </p>
                    </div>
                  ) : null}

                  <div className="rounded-control border border-caution/20 bg-caution/5 p-3.5">
                    <p className="text-[10.5px] font-semibold text-caution">One change to make</p>
                    <p className="mt-1 text-[12.5px] leading-relaxed text-mist-300">
                      {evaluation.improvement_tip}
                    </p>
                  </div>

                  <div className="rounded-control border border-signal/20 bg-signal/5 p-3.5">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-[10.5px] font-semibold text-signal-400">
                        Model STAR answer
                      </p>
                      <button
                        type="button"
                        onClick={() => onSpeak(evaluation.star_rewrite)}
                        className="no-print inline-flex items-center gap-1.5 text-[11px] font-semibold text-signal-400 transition-colors hover:text-mist-100"
                      >
                        <PlayIcon size={12} />
                        {speaking ? "Playing" : "Hear it"}
                      </button>
                    </div>
                    <p className="mt-1.5 text-[12.5px] leading-relaxed text-mist-300">
                      {evaluation.star_rewrite}
                    </p>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
