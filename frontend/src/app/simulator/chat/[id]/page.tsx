// frontend/src/app/simulator/chat/[id]/page.tsx
"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import {
  api,
  SimulatorEvaluationItem,
  SimulatorQuestionItem,
  SimulatorSessionResponse,
} from "@/lib/api";

export default function VoiceInterviewRoomPage() {
  const params = useParams();
  const router = useRouter();
  const routeId = (params?.id as string) || "";

  const [session, setSession] = useState<SimulatorSessionResponse | null>(null);
  const [activeQuestion, setActiveQuestion] = useState<SimulatorQuestionItem | null>(null);
  const [questionNumber, setQuestionNumber] = useState(1);
  const [totalQuestions, setTotalQuestions] = useState(5);
  const [loadingSession, setLoadingSession] = useState(true);

  // Voice playback & SpeechRecognition states
  const [voiceMuted, setVoiceMuted] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [selectedLang, setSelectedLang] = useState<"en-US" | "ar-SA">("en-US");
  const [isListening, setIsListening] = useState(false);
  const [micSupported, setMicSupported] = useState(true);
  const [recordingSeconds, setRecordingSeconds] = useState(0);

  // Answer & Coaching states
  const [transcript, setTranscript] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [lastEvaluation, setLastEvaluation] = useState<SimulatorEvaluationItem | null>(null);
  const [pendingNextQuestion, setPendingNextQuestion] = useState<SimulatorQuestionItem | null>(null);
  const [pendingNextNumber, setPendingNextNumber] = useState<number>(2);
  const [sessionCompleted, setSessionCompleted] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const recognitionRef = useRef<any>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopSpeech = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore browser speech cancel failures
      }
    }
    setIsSpeaking(false);
  }, []);

  const speakText = useCallback(
    (text: string, forceSpeak: boolean = false) => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
      if (!forceSpeak && voiceMuted) return;
      const clean = (text || "").trim();
      if (!clean) return;

      try {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(clean);
        utterance.lang = selectedLang;
        utterance.rate = 0.98;
        utterance.pitch = 1.0;
        utterance.onstart = () => setIsSpeaking(true);
        utterance.onend = () => setIsSpeaking(false);
        utterance.onerror = () => setIsSpeaking(false);
        window.speechSynthesis.speak(utterance);
      } catch {
        setIsSpeaking(false);
      }
    },
    [selectedLang, voiceMuted]
  );

  // Initialize SpeechRecognition support detection & cleanup
  useEffect(() => {
    if (typeof window !== "undefined") {
      const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      setMicSupported(Boolean(SR));
    }
    return () => {
      stopSpeech();
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {}
      }
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [stopSpeech]);

  // Recording elapsed timer
  useEffect(() => {
    if (isListening) {
      setRecordingSeconds(0);
      timerRef.current = setInterval(() => {
        setRecordingSeconds((s) => s + 1);
      }, 1000);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [isListening]);

  // Load persisted session (or auto-start session if routeId was an application_id)
  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    let cancelled = false;

    async function loadRoom() {
      setLoadingSession(true);
      setErrorMsg("");
      try {
        let loaded: SimulatorSessionResponse;
        try {
          loaded = await api.getSimulatorSession(routeId);
        } catch {
          const started = await api.startVoiceSimulator({
            application_id: /^[0-9a-f-]{36}$/i.test(routeId) ? routeId : undefined,
            target_role: /^[0-9a-f-]{36}$/i.test(routeId) ? undefined : "GCC Executive Specialist",
          });
          loaded = await api.getSimulatorSession(started.session_id);
          if (!cancelled) {
            router.replace(`/simulator/chat/${started.session_id}`);
          }
        }

        if (cancelled) return;
        setSession(loaded);
        setTotalQuestions(loaded.total_questions || 5);
        setQuestionNumber(loaded.current_question_number || 1);

        if (loaded.status === "completed") {
          router.replace(`/simulator/results/${loaded.session_id}`);
          return;
        }

        const firstQ = loaded.current_question || loaded.questions?.[0] || null;
        setActiveQuestion(firstQ);
        if (firstQ?.question) {
          speakText(firstQ.question);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : "Failed to initialize voice interview room.");
        }
      } finally {
        if (!cancelled) {
          setLoadingSession(false);
        }
      }
    }

    loadRoom();
    return () => {
      cancelled = true;
    };
  }, [routeId, router, speakText]);

  const stopListening = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {}
    }
    setIsListening(false);
  };

  const startListening = () => {
    setErrorMsg("");
    stopSpeech();

    if (typeof window === "undefined") return;
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) {
      setMicSupported(false);
      setErrorMsg("Microphone speech recognition is unavailable in this browser. Type your response below.");
      return;
    }

    try {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {}
      }

      const recognition = new SR();
      recognition.lang = selectedLang;
      recognition.continuous = true;
      recognition.interimResults = true;

      recognition.onstart = () => setIsListening(true);
      recognition.onresult = (event: any) => {
        let combined = "";
        for (let i = 0; i < event.results.length; i++) {
          combined += event.results[i][0].transcript + " ";
        }
        setTranscript(combined.trim());
      };
      recognition.onerror = (event: any) => {
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          setErrorMsg("Microphone permission was denied. Allow mic access or type your answer below.");
        } else if (event.error !== "no-speech") {
          setErrorMsg(`Microphone notice (${event.error}). You can edit or type your answer below.`);
        }
        setIsListening(false);
      };
      recognition.onend = () => setIsListening(false);

      recognitionRef.current = recognition;
      recognition.start();
    } catch {
      setIsListening(false);
      setErrorMsg("Could not start microphone. Please type your answer below.");
    }
  };

  const handleSubmitAnswer = async () => {
    if (!session || !transcript.trim() || submitting) return;
    stopListening();
    stopSpeech();

    setSubmitting(true);
    setErrorMsg("");

    try {
      const res = await api.submitVoiceAnswer(session.session_id, {
        answer_text: transcript.trim(),
        audio_duration_seconds: recordingSeconds > 0 ? recordingSeconds : undefined,
      });

      setLastEvaluation(res.evaluation);
      setTranscript("");
      setRecordingSeconds(0);
      setSessionCompleted(res.is_completed);
      setPendingNextQuestion(res.next_question || null);
      setPendingNextNumber(res.current_question_number);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to evaluate spoken answer.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleAdvanceQuestion = () => {
    if (!session) return;
    if (sessionCompleted || !pendingNextQuestion) {
      stopSpeech();
      router.push(`/simulator/results/${session.session_id}`);
      return;
    }

    setLastEvaluation(null);
    setActiveQuestion(pendingNextQuestion);
    setQuestionNumber(pendingNextNumber);
    setPendingNextQuestion(null);
    speakText(pendingNextQuestion.question);
  };

  if (loadingSession) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
        <div className="text-center space-y-3">
          <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="text-xs text-slate-400">Connecting to Voice Interview Room...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col pb-12">
      {/* Top Bar */}
      <header className="bg-slate-900/90 border-b border-slate-800 px-4 sm:px-6 py-3.5 sticky top-0 z-20 backdrop-blur-md">
        <div className="max-w-4xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link href="/simulator" className="text-xs font-bold text-slate-400 hover:text-white">
              &larr; Exit
            </Link>
            <Logo size="sm" variant="light" />
            <div>
              <h1 className="text-sm font-bold text-white">
                {session?.target_role || "Mock Interview"}
              </h1>
              <p className="text-[11px] text-slate-400">
                {session?.company_name || "GCC Employer"} • Question {questionNumber} of {totalQuestions}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <select
              value={selectedLang}
              onChange={(e) => {
                setSelectedLang(e.target.value as "en-US" | "ar-SA");
                if (isListening) stopListening();
              }}
              className="bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1.5 text-xs font-semibold text-slate-200 outline-none"
            >
              <option value="en-US">English (Free)</option>
              <option value="ar-SA">Arabic (ar-SA)</option>
            </select>

            <button
              type="button"
              onClick={() => {
                if (!voiceMuted) stopSpeech();
                setVoiceMuted((m) => !m);
              }}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-all cursor-pointer ${
                voiceMuted
                  ? "bg-slate-800 border-slate-700 text-slate-400"
                  : "bg-blue-950/70 border-blue-700 text-blue-300"
              }`}
            >
              {voiceMuted ? "Voice Muted" : "Voice On"}
            </button>

            {session && (
              <Link
                href={`/simulator/results/${session.session_id}`}
                className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-xs font-semibold text-slate-200"
              >
                Scorecard
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-4xl w-full mx-auto px-4 py-6 space-y-6 flex-1">
        {/* Progress Bar */}
        <div className="space-y-1.5">
          <div className="flex justify-between text-[11px] font-semibold text-slate-400">
            <span>Interview Progress</span>
            <span>
              Question {questionNumber} / {totalQuestions}
            </span>
          </div>
          <div className="w-full h-2 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
            <div
              className="h-full bg-gradient-to-r from-blue-500 to-emerald-500 transition-all duration-500"
              style={{ width: `${Math.min(100, (questionNumber / Math.max(1, totalQuestions)) * 100)}%` }}
            />
          </div>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="bg-amber-950/60 border border-amber-700/80 text-amber-200 px-4 py-3 rounded-2xl text-xs flex justify-between items-center"
          >
            <span>{errorMsg}</span>
            <button type="button" onClick={() => setErrorMsg("")} className="font-bold ms-3 cursor-pointer">
              ×
            </button>
          </div>
        )}

        {/* AI Recruiter Question Stage */}
        {activeQuestion && (
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-2xl space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-blue-950 text-blue-300 border border-blue-800">
                  AI Recruiter • {activeQuestion.category.replace("_", " ")}
                </span>

                {/* Animated Speaking Waveform */}
                {isSpeaking && (
                  <div className="flex items-end gap-0.5 h-4 px-2" aria-label="AI speaking">
                    <span className="w-1 bg-emerald-400 rounded-full h-2 animate-pulse" />
                    <span className="w-1 bg-emerald-400 rounded-full h-4 animate-pulse" />
                    <span className="w-1 bg-emerald-400 rounded-full h-2.5 animate-pulse" />
                    <span className="w-1 bg-emerald-400 rounded-full h-3.5 animate-pulse" />
                    <span className="w-1 bg-emerald-400 rounded-full h-2 animate-pulse" />
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => speakText(activeQuestion.question, true)}
                className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 rounded-xl text-xs font-semibold cursor-pointer transition-colors"
              >
                {isSpeaking ? "Replaying..." : "Replay Question"}
              </button>
            </div>

            <h2 className="text-lg sm:text-xl font-bold text-white leading-relaxed">
              &ldquo;{activeQuestion.question}&rdquo;
            </h2>
          </section>
        )}

        {/* Instant STAR Coaching Feedback Card (after submitting answer) */}
        {lastEvaluation ? (
          <section className="bg-slate-900 border border-emerald-700/60 rounded-3xl p-6 shadow-2xl space-y-4 animate-in fade-in duration-300">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <span
                  className={`text-sm font-black px-3.5 py-1 rounded-full border ${
                    lastEvaluation.score >= 80
                      ? "bg-emerald-950 text-emerald-300 border-emerald-700"
                      : lastEvaluation.score >= 60
                      ? "bg-amber-950 text-amber-300 border-amber-700"
                      : "bg-rose-950 text-rose-300 border-rose-700"
                  }`}
                >
                  Answer Score: {lastEvaluation.score}%
                </span>
                <span className="text-xs font-bold text-slate-300">Instant STAR Coaching</span>
              </div>

              <button
                type="button"
                onClick={() => speakText(lastEvaluation.star_rewrite, true)}
                className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-xs font-bold cursor-pointer transition-all"
              >
                Hear Ideal STAR Answer
              </button>
            </div>

            {lastEvaluation.strengths.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {lastEvaluation.strengths.map((st, idx) => (
                  <span
                    key={idx}
                    className="text-[11px] font-semibold bg-emerald-950/70 text-emerald-300 border border-emerald-800/80 px-2.5 py-1 rounded-full"
                  >
                    + {st}
                  </span>
                ))}
              </div>
            )}

            <div className="bg-slate-950/80 border border-slate-800 rounded-2xl p-4 space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-wider text-amber-400">
                Quick Coaching Tip
              </div>
              <p className="text-xs text-slate-200 leading-relaxed">{lastEvaluation.improvement_tip}</p>
            </div>

            <div className="bg-blue-950/30 border border-blue-800/70 rounded-2xl p-4 space-y-1.5">
              <div className="text-[11px] font-bold uppercase tracking-wider text-blue-300">
                Executive STAR Model Answer
              </div>
              <p className="text-xs text-slate-100 leading-relaxed">{lastEvaluation.star_rewrite}</p>
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={handleAdvanceQuestion}
                className="px-6 py-3 btn-primary rounded-xl text-xs font-bold text-white cursor-pointer"
              >
                {sessionCompleted
                  ? "View Final Interview Scorecard"
                  : `Next Question (${pendingNextNumber}/${totalQuestions})`}
              </button>
            </div>
          </section>
        ) : (
          /* 1-Tap Microphone Answer + Editable Transcript Fallback */
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-2xl space-y-5">
            <div className="flex flex-col items-center justify-center space-y-3 py-2">
              <button
                type="button"
                onClick={isListening ? stopListening : startListening}
                className={`w-24 h-24 rounded-full flex flex-col items-center justify-center gap-1 font-bold text-xs transition-all cursor-pointer shadow-2xl ${
                  isListening
                    ? "bg-rose-600 hover:bg-rose-500 text-white ring-8 ring-rose-500/30 animate-pulse"
                    : "bg-blue-600 hover:bg-blue-500 text-white ring-4 ring-blue-500/20 hover:scale-105"
                }`}
              >
                <svg className="w-7 h-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                  <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                  <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                  <line x1="12" x2="12" y1="19" y2="22" />
                </svg>
                <span className="text-[10px] uppercase tracking-wide">
                  {isListening ? `${recordingSeconds}s` : "Tap"}
                </span>
              </button>

              <p className="text-xs font-semibold text-slate-300 text-center">
                {isListening
                  ? "Listening to your answer... Tap the mic to stop or click Stop & Submit Answer."
                  : micSupported
                  ? "Tap to Speak Answer (or edit/type in the transcript box below)"
                  : "Speech recognition unavailable in this browser — type your answer below"}
              </p>
            </div>

            <div className="space-y-2">
              <label htmlFor="spoken-transcript" className="block text-[11px] font-bold text-slate-400">
                Live Spoken Transcript / Text Fallback
              </label>
              <textarea
                id="spoken-transcript"
                rows={4}
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
                placeholder="Your spoken words appear here in real time. You can also type or refine your answer before submitting..."
                className="w-full p-4 bg-slate-950 border border-slate-700 rounded-2xl text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-blue-500 resize-none leading-relaxed"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="text-[11px] text-slate-500">
                Tip: Structure with Situation, Task, Action, and quantified Result.
              </span>

              <button
                type="button"
                onClick={handleSubmitAnswer}
                disabled={!transcript.trim() || submitting}
                className="px-6 py-3 bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-800 disabled:text-slate-500 text-white rounded-xl text-xs font-bold shadow-lg transition-all flex items-center gap-2 cursor-pointer"
              >
                {submitting ? (
                  <>
                    <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>Evaluating STAR Answer...</span>
                  </>
                ) : (
                  <span>{isListening ? "Stop & Submit Answer" : "Submit Answer"}</span>
                )}
              </button>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
