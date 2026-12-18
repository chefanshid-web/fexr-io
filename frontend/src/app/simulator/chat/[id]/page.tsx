// frontend/src/app/simulator/chat/[id]/page.tsx
"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useParams, useRouter } from "next/navigation";
import {
  api,
  SimulatorEvaluationItem,
  SimulatorQuestionItem,
  SimulatorSessionResponse,
} from "@/lib/api";
import { ArrowRightIcon, CheckIcon, ClockIcon, AlertIcon } from "@/components/simulator/Icons";
import RoomHeader from "@/components/simulator/RoomHeader";
import ProgressRail from "@/components/simulator/ProgressRail";
import QuestionStage from "@/components/simulator/QuestionStage";
import MicControl from "@/components/simulator/MicControl";
import TranscriptBox from "@/components/simulator/TranscriptBox";
import CoachPanel from "@/components/simulator/CoachPanel";
import StartGate from "@/components/simulator/StartGate";
import LeaveSheet from "@/components/simulator/LeaveSheet";
import AnswersDrawer from "@/components/simulator/AnswersDrawer";
import { useSpeechSynthesis, type RoomLanguage } from "@/lib/simulator/useSpeechSynthesis";
import { useSpeechRecognition } from "@/lib/simulator/useSpeechRecognition";
import { useAudioLevel } from "@/lib/simulator/useAudioLevel";
import { type RoomMode } from "@/lib/simulator/room";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export default function VoiceInterviewRoomPage() {
  const params = useParams();
  const router = useRouter();
  const pathname = usePathname();
  const routeId = (params?.id as string) || "";

  const testMicTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const clearTestMicTimer = useCallback(() => {
    if (testMicTimerRef.current) {
      clearTimeout(testMicTimerRef.current);
      testMicTimerRef.current = null;
    }
  }, []);

  useEffect(() => clearTestMicTimer, [clearTestMicTimer]);

  const [session, setSession] = useState<SimulatorSessionResponse | null>(null);
  const [evaluations, setEvaluations] = useState<SimulatorEvaluationItem[]>([]);
  const [activeQuestion, setActiveQuestion] = useState<SimulatorQuestionItem | null>(null);
  const [questionNumber, setQuestionNumber] = useState(1);
  const [totalQuestions, setTotalQuestions] = useState(5);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const [started, setStarted] = useState(false);
  const [mode, setMode] = useState<RoomMode>("coach");
  const [muted, setMuted] = useState(false);
  const [language, setLanguage] = useState<RoomLanguage>("en-US");

  const [transcript, setTranscript] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [lastEvaluation, setLastEvaluation] = useState<SimulatorEvaluationItem | null>(null);
  const [pendingNext, setPendingNext] = useState<{
    question: SimulatorQuestionItem | null;
    number: number;
    completed: boolean;
  } | null>(null);

  const [timerOn, setTimerOn] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [leaveOpen, setLeaveOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [toast, setToast] = useState("");
  const [micError, setMicError] = useState("");
  const [micTesting, setMicTesting] = useState(false);
  const coachRef = useRef<HTMLDivElement | null>(null);
  const micWantedRef = useRef(false);
  const micTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const speech = useSpeechSynthesis({ language, muted });
  const recognition = useSpeechRecognition({
    language,
    onTranscriptChange: setTranscript,
  });
  const audio = useAudioLevel();
  const stopAudioLevel = audio.stop;

  /* ------------------------------ load session ----------------------------- */
  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace(`/login?next=${encodeURIComponent(pathname || "/simulator")}`);
      return;
    }

    let cancelled = false;

    async function loadRoom() {
      setLoading(true);
      setLoadError("");
      let redirectedToResults = false;

      try {
        let loaded: SimulatorSessionResponse;

        try {
          loaded = await api.getSimulatorSession(routeId);
        } catch (sessionError) {
          const message =
            sessionError instanceof Error ? sessionError.message.toLowerCase() : "";
          // Only a missing session falls back to "this id is an application id".
          if (!UUID_PATTERN.test(routeId) || !message.includes("not found")) {
            throw sessionError;
          }
          const startedSession = await api.startVoiceSimulator({ application_id: routeId });
          loaded = await api.getSimulatorSession(startedSession.session_id);
          if (!cancelled) router.replace(`/simulator/chat/${startedSession.session_id}`);
        }

        if (cancelled) return;

        if (loaded.status === "completed") {
          try {
            localStorage.removeItem("flexir_last_interview");
          } catch {
            // ignore storage failures
          }
          redirectedToResults = true;
          router.replace(`/simulator/results/${loaded.session_id}`);
          return;
        }

        const restoredEvaluations = loaded.evaluations || [];
        setSession(loaded);
        setEvaluations(restoredEvaluations);
        setTotalQuestions(loaded.total_questions || 5);
        setQuestionNumber(loaded.current_question_number || 1);
        setActiveQuestion(loaded.current_question || loaded.questions?.[0] || null);

        const hasProgress =
          restoredEvaluations.length > 0 || (loaded.current_question_number || 1) > 1;
        setStarted(hasProgress);
      } catch (error) {
        if (!cancelled) {
          const message =
            error instanceof Error
              ? error.message
              : "We could not open this interview room.";
          if (message.toLowerCase().includes("not found")) {
            try {
              localStorage.removeItem("flexir_last_interview");
            } catch {
              // ignore storage failures
            }
          }
          setLoadError(message);
        }
      } finally {
        if (!cancelled && !redirectedToResults) {
          setLoading(false);
        }
      }
    }

    loadRoom();

    return () => {
      cancelled = true;
    };
    // Speech/language changes must never re-trigger a session load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routeId, router, pathname]);

  /* ------------------------------- resume point ---------------------------- */
  useEffect(() => {
    if (!session) return;
    try {
      localStorage.setItem(
        "flexir_last_interview",
        JSON.stringify({
          id: session.session_id,
          role: session.target_role,
          company: session.company_name,
          answered: evaluations.length,
          total: totalQuestions,
          updatedAt: Date.now(),
        })
      );
    } catch {
      // storage can be unavailable in private mode
    }
  }, [session, evaluations.length, totalQuestions]);

  /* --------------------------------- prefs -------------------------------- */
  useEffect(() => {
    try {
      const saved = localStorage.getItem("flexir_room_mode");
      if (saved === "coach" || saved === "realistic") setMode(saved);
    } catch {
      // ignore storage failures
    }
  }, []);

  const changeMode = useCallback((next: RoomMode) => {
    setMode(next);
    try {
      localStorage.setItem("flexir_room_mode", next);
    } catch {
      // ignore storage failures
    }
  }, []);

  /* -------------------------------- cleanup ------------------------------- */
  useEffect(() => {
    return () => {
      micWantedRef.current = false;
      if (micTimerRef.current) clearTimeout(micTimerRef.current);
      speech.stop();
      recognition.stop();
      audio.stop();
    };
    // hooks expose stable callbacks; this runs once on unmount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* --------------------------------- timer -------------------------------- */
  useEffect(() => {
    if (!timerOn) return;
    const id = setInterval(() => setRecordingSeconds((seconds) => seconds + 1), 1000);
    return () => clearInterval(id);
  }, [timerOn]);

  /* ---------------------- release mic when recognition dies ---------------- */
  useEffect(() => {
    if (!recognition.fatal) return;
    micWantedRef.current = false;
    if (micTimerRef.current) {
      clearTimeout(micTimerRef.current);
      micTimerRef.current = null;
    }
    setTimerOn(false);
    stopAudioLevel();
  }, [recognition.fatal, stopAudioLevel]);

  /* --------------------------------- toast -------------------------------- */
  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(""), 2400);
    return () => clearTimeout(id);
  }, [toast]);

  /* ------------------------- bring feedback into view ---------------------- */
  useEffect(() => {
    if (!lastEvaluation) return;
    if (typeof window === "undefined") return;
    if (window.matchMedia("(max-width: 1023px)").matches) {
      coachRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [lastEvaluation]);

  /* -------------------------------- actions ------------------------------- */
  const stopMic = useCallback(() => {
    micWantedRef.current = false;
    if (micTimerRef.current) {
      clearTimeout(micTimerRef.current);
      micTimerRef.current = null;
    }
    setTimerOn(false);
    recognition.stop();
    audio.stop();
  }, [audio, recognition]);

  const startMic = useCallback(() => {
    if (recognition.listening) return;
    micWantedRef.current = true;
    setMicError("");
    speech.stop();
    setRecordingSeconds(0);
    setTimerOn(true);
    // Recognition gets first claim on the microphone; the analyser is a second
    // stream and starts once the permission grant has settled.
    const startedRecognition = recognition.start();
    if (startedRecognition !== true) {
      micWantedRef.current = false;
      setTimerOn(false);
      return;
    }
    if (micTimerRef.current) clearTimeout(micTimerRef.current);
    micTimerRef.current = setTimeout(() => {
      micTimerRef.current = null;
      if (!micWantedRef.current) return;
      void audio.start();
    }, 400);
  }, [audio, recognition, speech]);

  const toggleMic = useCallback(() => {
    if (submitting || !recognition.supported) return;
    if (recognition.listening) stopMic();
    else startMic();
  }, [recognition.listening, recognition.supported, startMic, stopMic, submitting]);

  const advanceTo = useCallback(
    (question: SimulatorQuestionItem, number: number) => {
      speech.stop();
      stopMic();
      setLastEvaluation(null);
      setPendingNext(null);
      setActiveQuestion(question);
      setQuestionNumber(number);
      setTranscript("");
      recognition.reset();
      setRecordingSeconds(0);
      speech.speak(question.question);
    },
    [recognition, speech, stopMic]
  );

  const submitAnswer = useCallback(async () => {
    const answer = (recognition.transcript || transcript).trim();
    if (!answer || !session || submitting) return;

    stopMic();
    speech.stop();
    setSubmitting(true);
    setErrorMsg("");

    try {
      const response = await api.submitVoiceAnswer(session.session_id, {
        answer_text: answer,
        audio_duration_seconds: recordingSeconds > 0 ? recordingSeconds : undefined,
      });

      setEvaluations((current) => [...current, response.evaluation]);
      setTranscript("");
      recognition.reset();
      setRecordingSeconds(0);

      if (response.is_completed) {
        try {
          localStorage.removeItem("flexir_last_interview");
        } catch {
          // ignore
        }
        setLastEvaluation(response.evaluation);
        setPendingNext({
          question: null,
          number: response.current_question_number,
          completed: true,
        });
        if (mode === "realistic") {
          router.push(`/simulator/results/${session.session_id}`);
        }
        return;
      }

      const nextQuestion = response.next_question || null;
      setPendingNext({
        question: nextQuestion,
        number: response.current_question_number,
        completed: false,
      });

      if (mode === "realistic" && nextQuestion) {
        setToast("Answer saved. Next question.");
        advanceTo(nextQuestion, response.current_question_number);
      } else {
        setLastEvaluation(response.evaluation);
      }
    } catch (error) {
      setErrorMsg(
        error instanceof Error ? error.message : "We could not score that answer. Try again."
      );
    } finally {
      setSubmitting(false);
    }
  }, [
    advanceTo,
    mode,
    recognition,
    recordingSeconds,
    router,
    session,
    speech,
    stopMic,
    submitting,
    transcript,
  ]);

  const advance = useCallback(() => {
    if (!session || !pendingNext) return;
    if (pendingNext.completed || !pendingNext.question) {
      router.push(`/simulator/results/${session.session_id}`);
      return;
    }
    advanceTo(pendingNext.question, pendingNext.number);
  }, [advanceTo, pendingNext, router, session]);

  const beginInterview = useCallback(() => {
    clearTestMicTimer();
    audio.stop();
    setStarted(true);
    if (activeQuestion) speech.speak(activeQuestion.question);
  }, [activeQuestion, audio, clearTestMicTimer, speech]);

  const testMicrophone = useCallback(async () => {
    clearTestMicTimer();
    setMicTesting(true);
    setMicError("");
    const ok = await audio.start();
    setMicTesting(false);
    if (!ok) {
      setMicError(
        "We could not reach the microphone. Allow access in your browser, or type your answers instead."
      );
      return;
    }
    // Do not leave the microphone open while the candidate reads the intro.
    testMicTimerRef.current = setTimeout(() => {
      testMicTimerRef.current = null;
      audio.stop();
    }, 6000);
  }, [audio, clearTestMicTimer]);

  const changeLanguage = useCallback(
    (next: RoomLanguage) => {
      if (recognition.listening) stopMic();
      setLanguage(next);
    },
    [recognition.listening, stopMic]
  );

  /* ------------------------------- shortcuts ------------------------------ */
  const shortcuts = useRef({ toggleMic, submitAnswer, advance });
  shortcuts.current = { toggleMic, submitAnswer, advance };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing =
        target?.tagName === "TEXTAREA" ||
        target?.tagName === "INPUT" ||
        target?.tagName === "SELECT" ||
        Boolean(target?.isContentEditable);

      if (typing) {
        if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
          event.preventDefault();
          void shortcuts.current.submitAnswer();
        }
        return;
      }

      // Never hijack Space/Enter on a focused control.
      if (target?.closest('button, a, [role="button"], [role="menuitem"], summary, video, audio')) {
        return;
      }

      if (!started) return;

      if (event.code === "Space") {
        event.preventDefault();
        shortcuts.current.toggleMic();
      }
      if (event.key.toLowerCase() === "n" && !event.metaKey && !event.ctrlKey && !event.altKey) {
        shortcuts.current.advance();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [started]);

  /* --------------------------------- render ------------------------------- */
  if (loading) {
    return (
      <div className="room-shell min-h-screen">
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
          <div className="h-10 w-56 animate-pulse rounded-control bg-white/5" />
          <div className="mt-6 h-2 w-full animate-pulse rounded-full bg-white/5" />
          <div className="mt-8 grid gap-6 lg:grid-cols-[1.6fr_1fr]">
            <div className="room-panel h-[420px] animate-pulse" />
            <div className="room-panel h-[280px] animate-pulse" />
          </div>
        </div>
      </div>
    );
  }

  if (loadError || !session || !activeQuestion) {
    return (
      <div className="room-shell flex min-h-screen items-center justify-center px-4">
        <div className="room-panel w-full max-w-md p-6 text-center">
          <span className="mx-auto grid h-11 w-11 place-items-center rounded-full border border-caution/30 bg-caution/10 text-caution">
            <AlertIcon size={20} />
          </span>
          <h1 className="mt-4 text-[18px] font-semibold text-mist-100">
            This room could not open
          </h1>
          <p className="mt-2 text-[13px] leading-relaxed text-mist-300">
            {loadError || "The interview link may belong to another account, or it has expired."}
          </p>
          <div className="mt-6 flex flex-col gap-2 sm:flex-row sm:justify-center">
            <button type="button" onClick={() => window.location.reload()} className="room-ghost">
              Try again
            </button>
            <button
              type="button"
              onClick={() => router.push("/simulator")}
              className="room-action"
            >
              Back to simulator
            </button>
          </div>
        </div>
      </div>
    );
  }

  const historyCount = evaluations.length;
  const isLast = Boolean(pendingNext?.completed);

  return (
    <div className="room-shell min-h-screen">
      <RoomHeader
        role={session.target_role}
        company={session.company_name}
        currentNumber={questionNumber}
        total={totalQuestions}
        mode={mode}
        onModeChange={changeMode}
        muted={muted}
        onToggleMute={() => {
          if (!muted) speech.stop();
          setMuted((current) => !current);
        }}
        language={language}
        onLanguageChange={changeLanguage}
        historyCount={historyCount}
        onOpenHistory={() => setHistoryOpen(true)}
        onOpenScorecard={() => router.push(`/simulator/results/${session.session_id}`)}
        onExit={() => setLeaveOpen(true)}
      />

      {!started ? (
        <StartGate
          role={session.target_role}
          company={session.company_name}
          language={language}
          onLanguageChange={changeLanguage}
          micLevel={audio.level}
          micActive={audio.active}
          micError={micError}
          testing={micTesting}
          supported={recognition.supported}
          onTestMic={() => void testMicrophone()}
          onBegin={beginInterview}
        />
      ) : (
        <main className="mx-auto w-full max-w-6xl px-4 pb-28 pt-5 sm:px-6 sm:pb-16">
          <ProgressRail
            questions={session.questions}
            currentNumber={questionNumber}
            evaluations={evaluations}
          />

          {errorMsg ? (
            <div
              role="alert"
              className="mt-5 flex items-start justify-between gap-3 rounded-control border border-critical/30 bg-critical/10 px-4 py-3 text-[12.5px] text-critical"
            >
              <span className="flex items-start gap-2">
                <AlertIcon size={14} className="mt-0.5 shrink-0" />
                {errorMsg}
              </span>
              <button
                type="button"
                onClick={() => setErrorMsg("")}
                className="font-semibold underline-offset-2 hover:underline"
              >
                Dismiss
              </button>
            </div>
          ) : null}

          <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,1.62fr)_minmax(0,1fr)]">
            <section className="room-panel space-y-7 p-5 sm:p-7">
              <QuestionStage
                question={activeQuestion}
                currentNumber={questionNumber}
                total={totalQuestions}
                company={session.company_name}
                speaking={speech.speaking}
                onReplay={() => speech.speak(activeQuestion.question, { force: true })}
              />

              {lastEvaluation ? (
                <div className="space-y-3 rounded-panel border border-white/10 bg-white/[0.02] p-4">
                  <p className="flex items-center gap-2 text-[12px] font-semibold text-positive">
                    <CheckIcon size={14} />
                    Answer saved
                  </p>
                  <blockquote className="max-h-40 overflow-y-auto text-[13px] leading-relaxed text-mist-300">
                    {lastEvaluation.answer_text}
                  </blockquote>
                  <p className="text-[11px] text-mist-600">
                    Coach feedback is ready. Use “Next question” when you are done reading.
                  </p>
                </div>
              ) : (
                <>
                  <div className="flex flex-col items-center gap-4 rounded-panel border border-white/10 bg-white/[0.02] px-4 py-7 sm:py-8">
                    <MicControl
                      listening={recognition.listening}
                      level={audio.level}
                      active={audio.active}
                      seconds={recordingSeconds}
                      supported={recognition.supported}
                      disabled={submitting}
                      submitting={submitting}
                      onToggle={toggleMic}
                    />

                    {micError || recognition.notice ? (
                      <p className="max-w-sm text-center text-[11.5px] leading-relaxed text-caution">
                        {micError || recognition.notice}
                      </p>
                    ) : null}
                  </div>

                  <TranscriptBox
                    value={transcript}
                    onChange={recognition.setTranscript}
                    onClear={() => {
                      recognition.reset();
                      setTranscript("");
                    }}
                    disabled={submitting}
                    listening={recognition.listening}
                  />

                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-mist-600">
                      <kbd className="rounded border border-white/10 px-1.5 py-0.5 font-sans">Space</kbd>
                      record
                      <span aria-hidden="true">·</span>
                      <kbd className="rounded border border-white/10 px-1.5 py-0.5 font-sans">
                        Ctrl + Enter
                      </kbd>
                      submit
                    </p>

                    <button
                      type="button"
                      onClick={() => void submitAnswer()}
                      disabled={!transcript.trim() || submitting}
                      className="room-action w-full sm:w-auto"
                    >
                      {submitting ? (
                        <>
                          <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white" />
                          Scoring your answer…
                        </>
                      ) : (
                        <>
                          {recognition.listening && transcript.trim()
                            ? "Stop and submit"
                            : "Submit answer"}
                          <ArrowRightIcon size={16} />
                        </>
                      )}
                    </button>
                  </div>
                </>
              )}
            </section>

            {lastEvaluation ? (
              <div ref={coachRef} className="scroll-mt-20">
                <span role="status" aria-live="polite" className="sr-only">
                  Answer scored {lastEvaluation.score} out of 100. Coach feedback is ready.
                </span>
                <CoachPanel
                  evaluation={lastEvaluation}
                  isLast={isLast}
                  nextNumber={pendingNext?.number || questionNumber + 1}
                  total={totalQuestions}
                  speaking={speech.speaking}
                  onHearModel={() => speech.speak(lastEvaluation.star_rewrite, { force: true })}
                  onNext={advance}
                />
              </div>
            ) : (
              <aside className="room-panel h-fit space-y-5 p-5 sm:p-6 lg:sticky lg:top-24">
                <div>
                  <p className="text-[12px] font-medium text-mist-500">How this is scored</p>
                  <h2 className="mt-1 text-[16px] font-semibold text-mist-100">
                    Three things an executive listens for
                  </h2>
                </div>
                <ul className="space-y-3">
                  {[
                    {
                      title: "Structure",
                      body: "Situation, task, action, result — in that order, without rambling.",
                    },
                    {
                      title: "Evidence",
                      body: "A number, amount, percentage, or timeframe that proves the result.",
                    },
                    {
                      title: "Relevance",
                      body: "A direct link to this role, this employer, and the GCC market.",
                    },
                  ].map((item, index) => (
                    <li key={item.title} className="flex gap-3">
                      <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border border-white/10 text-[10px] font-bold text-mist-500">
                        {index + 1}
                      </span>
                      <div>
                        <p className="text-[12.5px] font-semibold text-mist-100">{item.title}</p>
                        <p className="text-[12px] leading-relaxed text-mist-500">{item.body}</p>
                      </div>
                    </li>
                  ))}
                </ul>

                <div className="rounded-control border border-white/10 bg-white/[0.02] p-3.5">
                  <p className="flex items-center gap-2 text-[11px] font-semibold text-mist-300">
                    <ClockIcon size={13} />
                    {mode === "coach" ? "Coach mode" : "Realistic mode"}
                  </p>
                  <p className="mt-1 text-[11.5px] leading-relaxed text-mist-600">
                    {mode === "coach"
                      ? "You get a score, one fix, and a model answer after every response."
                      : "Feedback is held until the final scorecard, like a real panel."}
                  </p>
                </div>

                <p className="text-[11px] leading-relaxed text-mist-600">
                  Need to stop? Leave the room and resume from the simulator hub — answers save
                  automatically.
                </p>
              </aside>
            )}
          </div>
        </main>
      )}

      {toast ? (
        <div
          role="status"
          className="fixed bottom-6 left-1/2 z-40 -translate-x-1/2 rounded-full border border-white/10 bg-ink-800 px-4 py-2 text-[12px] font-medium text-mist-100 shadow-room"
        >
          {toast}
        </div>
      ) : null}

      <LeaveSheet
        open={leaveOpen}
        answered={historyCount}
        total={totalQuestions}
        onStay={() => setLeaveOpen(false)}
        onLeave={() => router.push("/simulator")}
      />

      <AnswersDrawer
        open={historyOpen}
        evaluations={evaluations}
        questions={session.questions}
        onClose={() => setHistoryOpen(false)}
      />
    </div>
  );
}
