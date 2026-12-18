// frontend/src/components/SimulationChat.tsx
"use client";

import React, { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

interface Message {
  role: "interviewer" | "candidate";
  content: string;
  timestamp?: string;
}

interface SimulationChatProps {
  applicationId: string;
  jobTitle?: string;
  companyName?: string;
  onClose?: () => void;
}

export default function SimulationChat({
  applicationId,
  jobTitle = "Target Role",
  companyName = "Company",
  onClose,
}: SimulationChatProps) {
  const [simulationStarted, setSimulationStarted] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [currentTranscript, setCurrentTranscript] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [selectedLang, setSelectedLang] = useState<"en-US" | "ar-SA">("en-US");
  const [speechSupported, setSpeechSupported] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [simulationEnded, setSimulationEnded] = useState(false);

  const recognitionRef = useRef<any>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);

  // Check browser SpeechRecognition support on mount
  useEffect(() => {
    if (typeof window !== "undefined") {
      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (!SpeechRecognition) {
        setSpeechSupported(false);
      }
    }
  }, []);

  // Auto-scroll chat to latest message
  useEffect(() => {
    if (chatScrollRef.current) {
      chatScrollRef.current.scrollTop = chatScrollRef.current.scrollHeight;
    }
  }, [messages, currentTranscript, isSubmitting]);

  // Clean up speech recognition on unmount
  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // Ignore abort errors on unmount
        }
      }
    };
  }, []);

  const startSimulation = async () => {
    setErrorMsg("");
    setSimulationStarted(true);
    setSimulationEnded(false);
    setMessages([]);
    setCurrentTranscript("");
    setIsSubmitting(true);

    try {
      const res = await api.simulateReply(applicationId, {
        user_message: "START_SIMULATION",
        conversation_history: [],
      });

      setMessages([
        {
          role: "interviewer",
          content: res.response,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        },
      ]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to start interview simulation.");
      setSimulationStarted(false);
    } finally {
      setIsSubmitting(false);
    }
  };

  const toggleListening = () => {
    if (isListening) {
      stopListening();
    } else {
      startListening();
    }
  };

  const startListening = () => {
    setErrorMsg("");
    if (typeof window === "undefined") return;

    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setErrorMsg("Voice recognition is not supported in this browser. Please type your answer.");
      return;
    }

    try {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {}
      }

      const recognition = new SpeechRecognition();
      recognition.lang = selectedLang;
      recognition.continuous = true;
      recognition.interimResults = true;

      recognition.onstart = () => {
        setIsListening(true);
      };

      const baseline = currentTranscript.trim();
      recognition.onresult = (event: any) => {
        let spoken = "";
        for (let i = 0; i < event.results.length; i++) {
          spoken += (i > 0 ? " " : "") + (event.results[i][0]?.transcript || "").trim();
        }
        const combined = [baseline, spoken.trim()].filter(Boolean).join(" ").trim();
        setCurrentTranscript(combined);
      };

      recognition.onerror = (event: any) => {
        console.warn("Speech recognition error:", event.error);
        if (event.error !== "no-speech") {
          setErrorMsg(`Voice recognition notice: ${event.error}. You can also type your answer.`);
        }
        setIsListening(false);
      };

      recognition.onend = () => {
        setIsListening(false);
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      console.error("Speech recognition startup error:", err);
      setIsListening(false);
      setErrorMsg("Could not access microphone. Please check browser permissions or type.");
    }
  };

  const stopListening = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {}
    }
    setIsListening(false);
  };

  const handleSendAnswer = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!currentTranscript.trim() || isSubmitting) return;

    stopListening();

    const candidateAnswer = currentTranscript.trim();
    const candidateMessage: Message = {
      role: "candidate",
      content: candidateAnswer,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    const updatedMessages = [...messages, candidateMessage];
    setMessages(updatedMessages);
    setCurrentTranscript("");
    setIsSubmitting(true);
    setErrorMsg("");

    try {
      // Build history payload for Gemini
      const conversationHistory = updatedMessages.map((m) => ({
        role: m.role,
        content: m.content,
      }));

      const res = await api.simulateReply(applicationId, {
        user_message: candidateAnswer,
        conversation_history: conversationHistory,
      });

      setMessages((prev) => [
        ...prev,
        {
          role: "interviewer",
          content: res.response,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        },
      ]);
    } catch (err) {
      setMessages((prev) => prev.slice(0, -1));
      setCurrentTranscript(candidateAnswer);
      setErrorMsg(err instanceof Error ? err.message : "Failed to receive follow-up question.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleEndSimulation = () => {
    stopListening();
    setSimulationEnded(true);
  };

  return (
    <div className="ledger-panel rounded-panel overflow-hidden flex flex-col">
      {/* Simulation Header */}
      <div className="bg-[var(--surface-recessed)] border-b hairline px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 mb-1 font-mono text-[10px]">
            <span className="bg-[var(--status-verified)]/10 text-[var(--status-verified)] border border-[var(--status-verified)]/30 px-2 py-0.5 rounded-control font-semibold uppercase tracking-wider">
              FREE Mode
            </span>
            <span className="border hairline bg-[var(--surface-elevated)] text-[var(--ink-muted)] px-2 py-0.5 rounded-control">
              Simulation Mode
            </span>
          </div>
          <h3 className="text-sm font-bold text-[var(--ink-primary)] tracking-tight">
            AI Interview Simulator: {jobTitle}
          </h3>
          <p className="text-[11px] text-[var(--ink-muted)]">
            Target Company: {companyName} · AI outputs text questions, you speak or type your answers
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 ledger-recessed px-2.5 py-1 rounded-control">
            <span className="font-mono text-[11px] text-[var(--ink-muted)]">Lang:</span>
            <select
              value={selectedLang}
              onChange={(e) => {
                const newLang = e.target.value as "en-US" | "ar-SA";
                setSelectedLang(newLang);
                if (isListening && recognitionRef.current) {
                  stopListening();
                }
              }}
              className="bg-transparent text-[var(--ink-primary)] text-xs font-semibold outline-none cursor-pointer"
            >
              <option value="en-US" className="bg-ink-900">English (en-US)</option>
              <option value="ar-SA" className="bg-ink-900">Arabic (ar-SA)</option>
            </select>
          </div>

          {onClose && (
            <button
              type="button"
              onClick={() => {
                stopListening();
                onClose();
              }}
              className="slate-ghost !px-2.5 !py-1"
            >
              Close
            </button>
          )}
        </div>
      </div>

      {/* Accuracy & Browser Notice */}
      <div className="bg-[var(--surface-base)] border-b hairline px-5 py-2 text-[11px] text-[var(--ink-muted)] flex items-center justify-between gap-2">
        <span>Voice recognition works best in Chrome and Edge. For Arabic, accuracy may vary.</span>
        {!speechSupported && (
          <span className="text-[var(--accent-brass)] font-mono font-semibold border border-[var(--accent-brass)]/35 bg-[var(--accent-brass)]/10 px-2 py-0.5 rounded-control">
            Keyboard typing enabled
          </span>
        )}
      </div>

      {/* Main Body */}
      <div className="p-5 flex-1 flex flex-col justify-between min-h-[360px] bg-[var(--surface-elevated)]">
        {errorMsg && (
          <div className="mb-3 bg-[var(--status-critical)]/10 border border-[var(--status-critical)]/40 text-[var(--ink-primary)] text-xs px-3.5 py-2 rounded-control flex items-center justify-between">
            <span>{errorMsg}</span>
            <button type="button" onClick={() => setErrorMsg("")} className="font-mono font-semibold text-[var(--status-critical)] ml-2">
              Dismiss
            </button>
          </div>
        )}

        {/* Not started view */}
        {!simulationStarted ? (
          <div className="flex-1 flex flex-col items-center justify-center text-center p-6 space-y-4 my-auto">
            <div className="max-w-md space-y-1.5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--accent-brass)]">
                Voice &amp; Text Practice
              </p>
              <h4 className="text-base font-bold text-[var(--ink-primary)]">
                Ready to practice your behavioral &amp; technical interview?
              </h4>
              <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                The AI roleplays as a hiring panelist. Read the questions, speak your responses via microphone or keyboard, and get follow-up challenges.
              </p>
            </div>
            <div className="pt-1">
              <button
                type="button"
                onClick={startSimulation}
                className="brass-cta px-6 py-2.5"
              >
                Start Simulation (Free)
              </button>
            </div>
            <p className="font-mono text-[11px] text-[var(--ink-muted)]">
              No credits deducted · Unlimited practice
            </p>
          </div>
        ) : simulationEnded ? (
          /* Ended view */
          <div className="flex-1 flex flex-col items-center justify-center text-center p-6 space-y-4 my-auto">
            <div className="max-w-md space-y-1">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--status-verified)]">
                Session Complete
              </p>
              <h4 className="text-sm font-bold text-[var(--ink-primary)]">Simulation Complete</h4>
              <p className="text-xs text-[var(--ink-muted)] tabular-nums">
                You completed {Math.floor(messages.length / 2)} question-and-answer exchange{Math.floor(messages.length / 2) !== 1 ? "s" : ""}.
              </p>
            </div>
            <div className="flex items-center gap-2 pt-2">
              <button
                type="button"
                onClick={startSimulation}
                className="brass-cta"
              >
                Restart Simulation
              </button>
              {onClose && (
                <button
                  type="button"
                  onClick={onClose}
                  className="slate-ghost"
                >
                  Close
                </button>
              )}
            </div>
          </div>
        ) : (
          /* Active chat view */
          <div className="flex-1 flex flex-col">
            <div
              ref={chatScrollRef}
              className="flex-1 overflow-y-auto pr-1 space-y-4 max-h-[340px] mb-4"
            >
              {messages.map((m, idx) => (
                <div
                  key={idx}
                  className={`flex flex-col ${
                    m.role === "candidate" ? "items-end" : "items-start"
                  }`}
                >
                  <div className="flex items-center gap-1.5 mb-1 px-1">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--ink-muted)]">
                      {m.role === "candidate" ? "You (Candidate)" : "AI Interviewer"}
                    </span>
                    {m.timestamp && (
                      <span className="font-mono text-[10px] tabular-nums text-[var(--ink-muted)]">{m.timestamp}</span>
                    )}
                  </div>
                  <div
                    className={`max-w-[85%] rounded-control p-3.5 text-xs leading-relaxed ${
                      m.role === "candidate"
                        ? "bg-[var(--accent-brass)] text-ink-950 font-medium"
                        : "ledger-recessed text-[var(--ink-primary)]"
                    }`}
                  >
                    {m.content}
                  </div>
                </div>
              ))}

              {isSubmitting && (
                <div className="flex flex-col items-start">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--accent-brass)] mb-1 px-1">
                    AI Interviewer
                  </span>
                  <div className="ledger-recessed rounded-control p-3.5 text-xs text-[var(--accent-brass)] flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-[var(--accent-brass)] animate-ping" />
                    <span>Evaluating answer &amp; formulating follow-up...</span>
                  </div>
                </div>
              )}
            </div>

            {/* Answer Input Area: Voice-to-Text & Textarea */}
            <div className="border-t hairline pt-3 space-y-2">
              <div className="relative">
                <textarea
                  rows={3}
                  value={currentTranscript}
                  onChange={(e) => setCurrentTranscript(e.target.value)}
                  placeholder={
                    isListening
                      ? "Listening... Speak your answer into the microphone now..."
                      : "Click Speak to dictate, or type your answer here..."
                  }
                  className={`ledger-input pr-24 resize-none ${
                    isListening ? "border-[var(--status-critical)]" : ""
                  }`}
                />

                <div className="absolute right-2.5 top-2.5 flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={toggleListening}
                    title={isListening ? "Stop listening" : "Start speaking"}
                    className={`px-2.5 py-1.5 rounded-control text-xs font-semibold transition-colors duration-150 cursor-pointer ${
                      isListening
                        ? "bg-[var(--status-critical)] text-white animate-pulse"
                        : "slate-ghost"
                    }`}
                  >
                    <span>{isListening ? "Stop" : "Speak"}</span>
                  </button>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pt-1">
                <div className="flex items-center gap-2">
                  {isListening && (
                    <span className="font-mono text-[11px] text-[var(--status-critical)] font-semibold flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[var(--status-critical)] animate-pulse" />
                      Listening in {selectedLang === "en-US" ? "English" : "Arabic"}...
                    </span>
                  )}
                  {!isListening && currentTranscript && (
                    <span className="font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                      {currentTranscript.split(/\s+/).filter(Boolean).length} words
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2 self-end sm:self-auto">
                  <button
                    type="button"
                    onClick={handleEndSimulation}
                    className="slate-ghost"
                  >
                    End Simulation
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSendAnswer()}
                    disabled={!currentTranscript.trim() || isSubmitting}
                    className="brass-cta"
                  >
                    Send Answer
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

