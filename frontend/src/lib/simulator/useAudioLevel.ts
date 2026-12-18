"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

/**
 * Microphone amplitude for the living ring.
 *
 * Fails soft: if the browser cannot open a second audio stream, the ring falls
 * back to a breathing animation and voice recognition keeps working.
 */
export function useAudioLevel() {
  const [level, setLevel] = useState(0);
  const [active, setActive] = useState(false);

  const streamRef = useRef<MediaStream | null>(null);
  const contextRef = useRef<AudioContext | null>(null);
  const frameRef = useRef<number | null>(null);
  const lastPaintRef = useRef(0);

  const stop = useCallback(() => {
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (contextRef.current) {
      contextRef.current.close().catch(() => null);
      contextRef.current = null;
    }
    setLevel(0);
    setActive(false);
  }, []);

  const start = useCallback(async () => {
    if (typeof window === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      return false;
    }
    if (active) return true;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      streamRef.current = stream;

      const AudioContextClass =
        window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioContextClass) {
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        return false;
      }

      const context: AudioContext = new AudioContextClass();
      const source = context.createMediaStreamSource(stream);
      const analyser = context.createAnalyser();
      analyser.fftSize = 512;
      analyser.smoothingTimeConstant = 0.75;
      source.connect(analyser);

      const buffer = new Uint8Array(analyser.frequencyBinCount);
      contextRef.current = context;
      setActive(true);

      const paint = (time: number) => {
        if (!contextRef.current) return;
        if (time - lastPaintRef.current > 70) {
          analyser.getByteFrequencyData(buffer);
          let sum = 0;
          for (let i = 0; i < buffer.length; i += 1) sum += buffer[i] * buffer[i];
          const rms = Math.sqrt(sum / buffer.length) / 255;
          const next = Math.min(1, Math.max(0, rms * 2.6));
          // Quantise so the whole room does not re-render on every frame.
          setLevel((previous) => (Math.abs(previous - next) > 0.02 ? next : previous));
          lastPaintRef.current = time;
        }
        frameRef.current = requestAnimationFrame(paint);
      };
      frameRef.current = requestAnimationFrame(paint);
      return true;
    } catch {
      stop();
      return false;
    }
  }, [active, stop]);

  useEffect(() => stop, [stop]);

  return useMemo(() => ({ level, active, start, stop }), [level, active, start, stop]);
}
