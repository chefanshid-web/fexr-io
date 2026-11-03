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

      recognition.onresult = (event: any) => {
        let transcript = "";
        for (let i = 0; i < event.results.length; i++) {
          transcript += event.results[i][0].transcript;
        }
        setCurrentTranscript(transcript);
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
    <div className="bg-white rounded-2xl border border-indigo-100 shadow-md overflow-hidden flex flex-col">
      {/* Simulation Header */}
      <div className="bg-gradient-to-r from-indigo-900 via-indigo-800 to-purple-900 text-white px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs bg-emerald-500/20 text-emerald-300 border border-emerald-400/30 px-2 py-0.5 rounded font-bold uppercase tracking-wider">
              FREE Mode
            </span>
            <span className="text-xs bg-indigo-500/30 text-indigo-200 px-2 py-0.5 rounded font-medium">
              Simulation Mode
            </span>
          </div>
          <h3 className="text-sm font-bold text-white tracking-tight">
            Live AI Interview Simulator: {jobTitle}
          </h3>
          <p className="text-[11px] text-indigo-200">
            Target Company: {companyName} • AI outputs text questions, you speak your answers
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Language Selector */}
          <div className="flex items-center gap-1.5 bg-indigo-950/60 px-2.5 py-1 rounded-lg border border-indigo-700/50">
            <span className="text-[11px] text-indigo-300 font-medium">Lang:</span>
            <select
              value={selectedLang}
              onChange={(e) => {
                const newLang = e.target.value as "en-US" | "ar-SA";
                setSelectedLang(newLang);
                if (isListening && recognitionRef.current) {
                  stopListening();
                }
              }}
              className="bg-transparent text-white text-xs font-semibold outline-none cursor-pointer"
            >
              <option value="en-US" className="text-gray-900">English (en-US)</option>
              <option value="ar-SA" className="text-gray-900">Arabic (ar-SA)</option>
            </select>
          </div>

          {onClose && (
            <button
              onClick={() => {
                stopListening();
                onClose();
              }}
              className="text-indigo-300 hover:text-white font-bold text-sm px-2 py-1 rounded hover:bg-white/10 transition-colors"
            >
              ✕
            </button>
          )}
        </div>
      </div>

      {/* Accuracy & Browser Notice */}
      <div className="bg-indigo-50/70 border-b border-indigo-100 px-5 py-2 text-[11px] text-indigo-800 flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5">
          <span>🎙️</span>
          <span>Voice recognition works best in Chrome and Edge. For Arabic, accuracy may vary.</span>
        </span>
        {!speechSupported && (
          <span className="text-amber-800 font-bold bg-amber-100 px-2 py-0.5 rounded">
            Keyboard typing enabled
          </span>
        )}
      </div>

      {/* Main Body */}
      <div className="p-5 flex-1 flex flex-col justify-between min-h-[380px]">
        {errorMsg && (
          <div className="mb-3 bg-red-50 border border-red-200 text-red-700 text-xs px-3.5 py-2 rounded-lg flex items-center justify-between">
            <span>{errorMsg}</span>
            <button onClick={() => setErrorMsg("")} className="font-bold text-red-600 hover:text-red-800 ml-2">
              ✕
            </button>
          </div>
        )}

        {/* Not started view */}
        {!simulationStarted ? (
          <div className="flex-1 flex flex-col items-center justify-center text-center p-6 space-y-4 my-auto">
            <div className="w-16 h-16 rounded-2xl bg-indigo-50 border border-indigo-100 text-indigo-600 flex items-center justify-center text-3xl shadow-xs">
              🎙️
            </div>
            <div className="max-w-md space-y-1.5">
              <h4 className="text-base font-bold text-gray-900">
                Ready to practice your behavioral & technical interview?
              </h4>
              <p className="text-xs text-gray-600 leading-relaxed">
                The AI will roleplay as a tough industry hiring expert. Read the questions, speak your responses via microphone, and get instant follow-ups challenging your reasoning.
              </p>
            </div>
            <div className="pt-2">
              <button
                onClick={startSimulation}
                className="px-6 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs shadow-md transition-all flex items-center gap-2 cursor-pointer"
              >
                <span>⚡</span> Start Simulation (Free)
              </button>
            </div>
            <p className="text-[11px] text-gray-400">
              No credits deducted • 100% Free unlimited practice
            </p>
          </div>
        ) : simulationEnded ? (
          /* Ended view */
          <div className="flex-1 flex flex-col items-center justify-center text-center p-6 space-y-4 my-auto">
            <div className="w-14 h-14 rounded-2xl bg-emerald-50 border border-emerald-100 text-emerald-600 flex items-center justify-center text-2xl">
              ✓
            </div>
            <div className="max-w-md space-y-1">
              <h4 className="text-sm font-bold text-gray-900">Simulation Complete!</h4>
              <p className="text-xs text-gray-600">
                You completed {Math.floor(messages.length / 2)} question-and-answer exchange{Math.floor(messages.length / 2) !== 1 ? "s" : ""}. Review the conversation log below or start a new round.
              </p>
            </div>
            <div className="flex items-center gap-2 pt-2">
              <button
                onClick={startSimulation}
                className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded-lg text-xs transition-colors"
              >
                Restart Simulation
              </button>
              {onClose && (
                <button
                  onClick={onClose}
                  className="px-4 py-2 border border-gray-300 text-gray-700 hover:bg-gray-50 rounded-lg text-xs font-semibold transition-colors"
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
                    <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400">
                      {m.role === "candidate" ? "You (Candidate)" : "AI Tough Interviewer"}
                    </span>
                    {m.timestamp && (
                      <span className="text-[10px] text-gray-400">{m.timestamp}</span>
                    )}
                  </div>
                  <div
                    className={`max-w-[85%] rounded-2xl p-4 text-xs leading-relaxed shadow-2xs ${
                      m.role === "candidate"
                        ? "bg-indigo-600 text-white rounded-tr-xs"
                        : "bg-gray-50 border border-gray-200 text-gray-900 rounded-tl-xs font-medium"
                    }`}
                  >
                    {m.content}
                  </div>
                </div>
              ))}

              {isSubmitting && (
                <div className="flex flex-col items-start">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 mb-1 px-1">
                    AI Tough Interviewer
                  </span>
                  <div className="bg-indigo-50/60 border border-indigo-100 rounded-2xl rounded-tl-xs p-3.5 text-xs text-indigo-700 flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-indigo-600 animate-ping" />
                    <span>Evaluating answer & formulating follow-up challenge...</span>
                  </div>
                </div>
              )}
            </div>

            {/* Answer Input Area: Voice-to-Text & Textarea */}
            <div className="border-t border-gray-100 pt-3 space-y-2">
              <div className="relative">
                <textarea
                  rows={3}
                  value={currentTranscript}
                  onChange={(e) => setCurrentTranscript(e.target.value)}
                  placeholder={
                    isListening
                      ? "Listening... Speak your answer into the microphone now..."
                      : "Click the mic to speak, or type your answer here..."
                  }
                  className={`w-full p-3 pr-24 rounded-xl border text-xs focus:ring-2 outline-none resize-none font-sans transition-all ${
                    isListening
                      ? "border-red-400 ring-2 ring-red-100 bg-red-50/20"
                      : "border-gray-200 focus:ring-indigo-500 bg-white"
                  }`}
                />

                {/* Floating Microphone Control inside Textarea */}
                <div className="absolute right-2.5 top-2.5 flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={toggleListening}
                    title={isListening ? "Stop listening" : "Start speaking"}
                    className={`p-2 rounded-lg text-xs font-semibold transition-all flex items-center gap-1 cursor-pointer ${
                      isListening
                        ? "bg-red-600 text-white animate-pulse shadow-md"
                        : "bg-indigo-50 text-indigo-700 hover:bg-indigo-100 border border-indigo-200"
                    }`}
                  >
                    <span>{isListening ? "⏹️ Stop" : "🎤 Speak"}</span>
                  </button>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pt-1">
                <div className="flex items-center gap-2">
                  {isListening && (
                    <span className="text-[11px] text-red-600 font-semibold flex items-center gap-1 animate-pulse">
                      <span className="w-2 h-2 rounded-full bg-red-600" />
                      Listening in {selectedLang === "en-US" ? "English" : "Arabic"}...
                    </span>
                  )}
                  {!isListening && currentTranscript && (
                    <span className="text-[11px] text-gray-500">
                      {currentTranscript.split(/\s+/).filter(Boolean).length} words transcribed
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2 self-end sm:self-auto">
                  <button
                    type="button"
                    onClick={handleEndSimulation}
                    className="px-3 py-1.5 border border-gray-200 text-gray-600 hover:bg-gray-50 rounded-lg text-xs font-medium transition-colors"
                  >
                    End Simulation
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSendAnswer()}
                    disabled={!currentTranscript.trim() || isSubmitting}
                    className="px-4 py-1.5 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 text-white font-bold rounded-lg text-xs shadow-xs transition-colors flex items-center gap-1.5 cursor-pointer"
                  >
                    <span>➤</span> Send Answer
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

