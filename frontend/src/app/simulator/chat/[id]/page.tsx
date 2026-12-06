// frontend/src/app/simulator/chat/[id]/page.tsx
"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { api, ApplicationDetail } from "@/lib/api";

interface Message {
  role: "interviewer" | "candidate";
  content: string;
  timestamp?: string;
}

export default function LiveVoiceChatPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const router = useRouter();

  const applicationId = (params?.id as string) || "demo-app";
  const scenarioKey = searchParams.get("scenario") || "municipality-audit";

  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [currentQuestion, setCurrentQuestion] = useState("");
  const [typedQuestion, setTypedQuestion] = useState("");
  const [isTyping, setIsTyping] = useState(false);

  const [selectedLang, setSelectedLang] = useState<"en-US" | "ar-SA">("en-US");
  const [arabicBalanceChecked, setArabicBalanceChecked] = useState(false);

  const [isListening, setIsListening] = useState(false);
  const [transcribedText, setTranscribedText] = useState("");
  const [evaluating, setEvaluating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const recognitionRef = useRef<any>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);

  // Typewriter effect for AI question
  useEffect(() => {
    if (!currentQuestion) return;
    setIsTyping(true);
    setTypedQuestion("");
    let idx = 0;
    const interval = setInterval(() => {
      setTypedQuestion(currentQuestion.slice(0, idx + 1));
      idx++;
      if (idx >= currentQuestion.length) {
        clearInterval(interval);
        setIsTyping(false);
      }
    }, 20);

    return () => clearInterval(interval);
  }, [currentQuestion]);

  // Load application details & initial tough question
  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function initChat() {
      try {
        const detail = await api.getApplicationDetail(applicationId).catch(() => null);
        if (detail) setApplication(detail);

        // Fetch initial scenario question
        const res = await api.simulateReply(applicationId, {
          user_message: "START_SIMULATION",
          conversation_history: [],
        });

        const initialQ = res?.response || "Welcome to the simulation. Walk me through how you handle unexpected regulatory failure in your department.";
        setCurrentQuestion(initialQ);
        setMessages([
          {
            role: "interviewer",
            content: initialQ,
            timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          },
        ]);
      } catch (err) {
        console.warn("Using default scenario opening question:", err);
        const fallbackQ = "Welcome to the simulation. Walk me through a time a client questioned your methodology, and how you defended your decisions with data.";
        setCurrentQuestion(fallbackQ);
        setMessages([{ role: "interviewer", content: fallbackQ }]);
      }
    }

    initChat();
  }, [applicationId, router]);

  // Scroll to bottom
  useEffect(() => {
    if (chatScrollRef.current) {
      chatScrollRef.current.scrollTop = chatScrollRef.current.scrollHeight;
    }
  }, [messages, transcribedText, typedQuestion]);

  // Handle SpeechRecognition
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
        setTranscribedText(transcript);
      };

      recognition.onerror = (event: any) => {
        console.warn("Speech recognition notice:", event.error);
        if (event.error !== "no-speech") {
          setErrorMsg(`Microphone event: ${event.error}. You can also type directly.`);
        }
        setIsListening(false);
      };

      recognition.onend = () => {
        setIsListening(false);
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      console.error("Microphone startup error:", err);
      setIsListening(false);
      setErrorMsg("Please grant microphone permissions in your browser.");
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

  const handleSubmitAnswer = async () => {
    if (!transcribedText.trim() || evaluating) return;
    stopListening();

    const candidateAnswer = transcribedText.trim();
    const candidateMsg: Message = {
      role: "candidate",
      content: candidateAnswer,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    const updated = [...messages, candidateMsg];
    setMessages(updated);
    setTranscribedText("");
    setEvaluating(true);
    setErrorMsg("");

    try {
      const history = updated.map((m) => ({ role: m.role, content: m.content }));
      const res = await api.simulateReply(applicationId, {
        user_message: candidateAnswer,
        conversation_history: history,
      });

      const nextQuestion = res?.response || "Can you elaborate on how your team tracked the financial outcome of that initiative?";
      setCurrentQuestion(nextQuestion);
      setMessages((prev) => [
        ...prev,
        {
          role: "interviewer",
          content: nextQuestion,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        },
      ]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to receive follow-up question.");
    } finally {
      setEvaluating(false);
    }
  };

  const handleEndSimulation = () => {
    stopListening();
    // Navigate to Results page with exchange count
    router.push(`/simulator/results/${applicationId}?count=${messages.length}`);
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col justify-between text-gray-900 pb-8">
      {/* Top Header */}
      <header className="bg-white border-b border-gray-200 px-6 py-4 sticky top-0 z-20 shadow-2xs">
        <div className="max-w-4xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link href="/simulator" className="text-gray-400 hover:text-gray-700 text-sm font-bold">
              ← Exit
            </Link>
            <div>
              <h1 className="text-sm font-bold text-gray-900">
                Live Simulation: {application?.job_posting?.job_title || "GCC High-Stakes Interview"}
              </h1>
              <p className="text-[11px] text-gray-500">
                {application?.job_posting?.company_name || "Enterprise GCC Employer"} • Tough Industry Expert Roleplay
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Language Selector */}
            <div className="flex items-center gap-1.5 bg-gray-100 px-3 py-1.5 rounded-xl border border-gray-200 text-xs">
              <span className="text-gray-500 font-medium">Lang:</span>
              <select
                value={selectedLang}
                onChange={(e) => {
                  const newLang = e.target.value as "en-US" | "ar-SA";
                  setSelectedLang(newLang);
                  if (newLang === "ar-SA") setArabicBalanceChecked(true);
                  if (isListening) stopListening();
                }}
                className="bg-transparent text-gray-800 font-bold outline-none cursor-pointer"
              >
                <option value="en-US">English (Free)</option>
                <option value="ar-SA">Arabic (Token Quota)</option>
              </select>
            </div>

            <button
              onClick={handleEndSimulation}
              className="px-3.5 py-1.5 bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 rounded-xl text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
            >
              End Simulation
            </button>
          </div>
        </div>
      </header>

      {/* Main Conversation Container */}
      <main className="max-w-4xl w-full mx-auto p-4 flex-1 flex flex-col space-y-4">
        {errorMsg && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-xl text-xs flex justify-between items-center">
            <span>{errorMsg}</span>
            <button onClick={() => setErrorMsg("")} className="font-bold ml-2">✕</button>
          </div>
        )}

        {/* Live Typewriter Interviewer Card */}
        <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-md space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-bold uppercase tracking-wider text-blue-600 bg-blue-50 px-2.5 py-0.5 rounded-full border border-blue-100 flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-blue-600 animate-ping" />
              AI Tough Interviewer
            </span>
            {isTyping && (
              <span className="text-[11px] text-gray-400 italic">Typing question...</span>
            )}
          </div>

          <h2 className="text-base font-bold text-gray-900 leading-relaxed font-sans min-h-[50px]">
            &quot;{typedQuestion}&quot;
            {isTyping && <span className="inline-block w-1.5 h-4 bg-blue-600 ml-1 animate-pulse" />}
          </h2>
        </div>

        {/* Conversation Log */}
        <div
          ref={chatScrollRef}
          className="flex-1 bg-white/70 rounded-3xl p-6 border border-gray-100 overflow-y-auto max-h-[300px] space-y-3.5"
        >
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex flex-col ${m.role === "candidate" ? "items-end" : "items-start"}`}
            >
              <span className="text-[10px] font-bold uppercase text-gray-400 mb-1 px-1">
                {m.role === "candidate" ? "You (Candidate)" : "AI Interviewer"}
              </span>
              <div
                className={`max-w-[85%] p-3.5 rounded-2xl text-xs leading-relaxed ${
                  m.role === "candidate"
                    ? "bg-blue-600 text-white rounded-tr-xs"
                    : "bg-gray-100 text-gray-800 rounded-tl-xs"
                }`}
              >
                {m.content}
              </div>
            </div>
          ))}

          {evaluating && (
            <div className="flex flex-col items-start">
              <span className="text-[10px] font-bold uppercase text-blue-600 mb-1 px-1">
                AI Tough Interviewer
              </span>
              <div className="bg-blue-50 border border-blue-100 rounded-2xl p-3 text-xs text-blue-800 flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-blue-600 animate-ping" />
                <span>AI is evaluating answer & challenging your reasoning...</span>
              </div>
            </div>
          )}
        </div>

        {/* Live Voice-to-Text & Submit Controls */}
        <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-lg space-y-3">
          <div className="relative">
            <textarea
              rows={3}
              value={transcribedText}
              onChange={(e) => setTranscribedText(e.target.value)}
              placeholder={
                isListening
                  ? "🎙️ Listening... Speak your answer now. Words appear in real-time..."
                  : "Click the red microphone to speak your answer, or type directly here..."
              }
              className={`w-full p-4 pr-32 rounded-2xl border text-xs outline-none resize-none font-sans transition-all ${
                isListening
                  ? "border-red-400 ring-4 ring-red-100 bg-red-50/20"
                  : "border-gray-200 focus:ring-2 focus:ring-blue-600"
              }`}
            />

            {/* Pulsing Microphone Halo Button */}
            <div className="absolute right-3 top-3">
              <button
                type="button"
                onClick={toggleListening}
                className={`py-2 px-3.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 cursor-pointer hover:scale-105 active:scale-95 ${
                  isListening
                    ? "bg-red-600 text-white mic-pulse shadow-lg"
                    : "bg-red-50 hover:bg-red-100 text-red-600 border border-red-200"
                }`}
              >
                <span>{isListening ? "⏹️ Stop" : "🎤 Click to Speak"}</span>
              </button>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pt-1">
            <div className="text-[11px] text-gray-500">
              {isListening ? (
                <span className="text-red-600 font-bold flex items-center gap-1 animate-pulse">
                  <span className="w-2 h-2 rounded-full bg-red-600" />
                  Streaming speech transcription in {selectedLang === "en-US" ? "English" : "Arabic"}...
                </span>
              ) : (
                <span>Voice recognition works best in Chrome and Edge.</span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleSubmitAnswer}
                disabled={!transcribedText.trim() || evaluating}
                className="px-6 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white rounded-xl text-xs font-bold shadow-md hover:scale-105 active:scale-95 transition-all flex items-center gap-2 cursor-pointer"
              >
                {evaluating ? (
                  <>
                    <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>AI is evaluating...</span>
                  </>
                ) : (
                  <span>Submit Answer →</span>
                )}
              </button>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

