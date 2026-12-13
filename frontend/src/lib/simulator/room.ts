import type { SimulatorEvaluationItem, SimulatorQuestionItem } from "@/lib/api";

export type ScoreTone = "positive" | "caution" | "critical";
export type RoomMode = "coach" | "realistic";

export const CATEGORY_LABELS: Record<string, string> = {
  behavioral: "Behavioural",
  situational: "Situational",
  role_specific: "Role depth",
  gcc_market: "GCC market",
  leadership_impact: "Leadership impact",
};

export function categoryLabel(category: string): string {
  if (!category) return "Question";
  return (
    CATEGORY_LABELS[category] ||
    category
      .replace(/[_-]+/g, " ")
      .replace(/\b\w/g, (char) => char.toUpperCase())
  );
}

export function scoreTone(score: number): ScoreTone {
  if (score >= 75) return "positive";
  if (score >= 55) return "caution";
  return "critical";
}

export function scoreClasses(score: number): string {
  const tone = scoreTone(score);
  if (tone === "positive") return "text-positive border-positive/40 bg-positive/10";
  if (tone === "caution") return "text-caution border-caution/40 bg-caution/10";
  return "text-critical border-critical/40 bg-critical/10";
}

export function formatClock(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const minutes = Math.floor(safe / 60);
  const seconds = safe % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

export function wordCount(text: string): number {
  return text.trim() ? text.trim().split(/\s+/).filter(Boolean).length : 0;
}

/**
 * Finds the line in an answer that carries the most evidence, so the scorecard
 * can quote the candidate instead of asserting an unexplained number.
 */
export function strongestEvidence(answer: string): { quote: string; kind: "metric" | "claim" } | null {
  const clean = (answer || "").trim();
  if (!clean) return null;

  const sentences = clean
    .split(/(?<=[.!?])\s+/)
    .map((sentence) => sentence.trim())
    .filter(Boolean);

  if (!sentences.length) return null;

  const metricPattern = /(\d+(?:[.,]\d+)?\s?%|\b(?:AED|USD|SAR|QAR|KWD)\b|\b\d[\d,.]*\b|\bKPI\b|\bSLA\b|\bROI\b)/i;
  const withMetric = sentences.find((sentence) => metricPattern.test(sentence));
  if (withMetric) return { quote: withMetric, kind: "metric" };

  const ranked = [...sentences].sort((a, b) => b.length - a.length);
  return { quote: ranked[0], kind: "claim" };
}

export interface ScorecardStats {
  average: number;
  best: number;
  weakest: number;
  /** Null with a single answer — spread is undefined. */
  consistency: number | null;
  count: number;
}

/** Real, derived metrics only — never placeholder scores. */
export function computeStats(evaluations: SimulatorEvaluationItem[]): ScorecardStats | null {
  if (!evaluations.length) return null;

  const scores = evaluations.map((item) => Number(item.score) || 0);
  const average = Math.round(scores.reduce((sum, score) => sum + score, 0) / scores.length);
  const mean = scores.reduce((sum, score) => sum + score, 0) / scores.length;
  const variance =
    scores.reduce((sum, score) => sum + (score - mean) ** 2, 0) / scores.length;
  const spread = Math.sqrt(variance);

  return {
    average,
    best: Math.max(...scores),
    weakest: Math.min(...scores),
    consistency: scores.length < 2 ? null : Math.max(0, Math.min(100, Math.round(100 - spread))),
    count: scores.length,
  };
}

export function overallScore(
  evaluations: SimulatorEvaluationItem[],
  sessionOverall?: number | null,
  summaryOverall?: number | null
): number | null {
  if (typeof summaryOverall === "number") return summaryOverall;
  if (typeof sessionOverall === "number") return sessionOverall;
  const stats = computeStats(evaluations);
  return stats ? stats.average : null;
}

export function isAnswered(
  questions: SimulatorQuestionItem[],
  evaluations: SimulatorEvaluationItem[],
  index: number
): boolean {
  const question = questions[index];
  if (!question) return false;
  return evaluations.some(
    (evaluation) => evaluation.question_index === question.index
  );
}
