"use client";

import React, { useEffect } from "react";
import { MotionConfig, motion, type Variants } from "motion/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";

gsap.registerPlugin(ScrollTrigger);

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

/**
 * SmoothScrollController — binds Lenis directly to gsap.ticker
 * with ScrollTrigger synchronization and reduced-motion guard.
 * Mounts on editorial/landing routes where smooth scroll storytelling applies.
 */
export function SmoothScrollController() {
  useEffect(() => {
    if (typeof window === "undefined") return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;

    const lenis = new Lenis({
      duration: 1.05,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
    });

    lenis.on("scroll", ScrollTrigger.update);

    const tick = (time: number) => {
      lenis.raf(time * 1000);
    };

    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);

    return () => {
      gsap.ticker.remove(tick);
      lenis.destroy();
    };
  }, []);

  return null;
}

export { motion, gsap, ScrollTrigger };
