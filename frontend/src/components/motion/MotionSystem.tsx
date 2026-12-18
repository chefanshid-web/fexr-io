"use client";

import React from "react";
import { MotionConfig, motion, type Variants } from "motion/react";

/**
 * Tactile precision spring (completes inside 140ms–200ms).
 */
export const TACTILE_SPRING = {
  type: "spring" as const,
  stiffness: 420,
  damping: 32,
  mass: 0.9,
};

/**
 * Editorial easing curve for crisp structural reveals.
 */
export const EDITORIAL_EASE = [0.22, 1, 0.36, 1] as const;

/**
 * 1/3 Stagger Rule:
 * Each item entrance is 0.15s (150ms), staggered by 0.05s (50ms),
 * overlapping by exactly 1/3 so groups read as a single fluid wave.
 */
export const STAGGER_CONTAINER: Variants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: {
      staggerChildren: 0.05,
      delayChildren: 0.02,
    },
  },
};

export const STAGGER_ITEM: Variants = {
  hidden: { opacity: 0, y: 10 },
  visible: {
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.15,
      ease: EDITORIAL_EASE,
    },
  },
};

export function MotionSystemProvider({ children }: { children: React.ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>;
}

export { motion };
