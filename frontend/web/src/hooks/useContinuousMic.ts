"use client";

import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import type { OrbState } from "@/components/orb/MetaMateOrb";

interface SpeechRecResultItem {
  transcript: string;
}

interface SpeechRecResult extends ArrayLike<SpeechRecResultItem> {
  isFinal?: boolean;
}

interface SpeechRecEvent {
  resultIndex?: number;
  results: ArrayLike<SpeechRecResult>;
}

interface BrowserSpeechRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: SpeechRecEvent) => void) | null;
  onerror: ((e: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

function speechLangForCode(code: string): string {
  if (code === "hi") return "hi-IN";
  if (code === "yo") return "yo-NG";
  if (code === "ha") return "ha-NG";
  if (code === "ig") return "ig-NG";
  return "en-NG";
}

interface UseContinuousMicOptions {
  language: string;
  micActiveRef: MutableRefObject<boolean>;
  isAgentAudioPlaying: () => boolean;
  getLatestAgentText: () => string;
  onBargeIn: () => void;
  onFinalUtterance: (text: string) => void;
  onPermissionBlocked: () => void;
  setOrbState: (state: OrbState) => void;
}

export function useContinuousMic({
  language,
  micActiveRef,
  isAgentAudioPlaying,
  getLatestAgentText,
  onBargeIn,
  onFinalUtterance,
  onPermissionBlocked,
  setOrbState,
}: UseContinuousMicOptions) {
  const [micOn, setMicOn] = useState(false);
  const [interimSpeech, setInterimSpeech] = useState("");

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const restartTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const languageRef = useRef(language);

  const callbacksRef = useRef({
    isAgentAudioPlaying,
    getLatestAgentText,
    onBargeIn,
    onFinalUtterance,
    onPermissionBlocked,
    setOrbState,
  });

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  useEffect(() => {
    callbacksRef.current = {
      isAgentAudioPlaying,
      getLatestAgentText,
      onBargeIn,
      onFinalUtterance,
      onPermissionBlocked,
      setOrbState,
    };
  }, [
    isAgentAudioPlaying,
    getLatestAgentText,
    onBargeIn,
    onFinalUtterance,
    onPermissionBlocked,
    setOrbState,
  ]);

  const startRecognition = useCallback((langOverride?: string) => {
    const SpeechRec =
      (window as unknown as Record<string, unknown>).SpeechRecognition ||
      (window as unknown as Record<string, unknown>).webkitSpeechRecognition;
    if (!SpeechRec) return;

    try {
      recognitionRef.current?.stop();
    } catch {
      // ignore prior session cleanup
    }

    const rec = new (SpeechRec as new () => BrowserSpeechRecognition)();
    rec.lang = speechLangForCode(langOverride ?? languageRef.current);
    rec.continuous = true;
    rec.interimResults = true;
    recognitionRef.current = rec;

    rec.onresult = (event) => {
      let finalChunk = "";
      let interimChunk = "";
      const startIdx = event.resultIndex ?? 0;
      for (let i = startIdx; i < event.results.length; i++) {
        const res = event.results[i];
        const piece = res?.[0]?.transcript ?? "";
        if (res?.isFinal) {
          finalChunk += ` ${piece}`;
        } else {
          interimChunk += ` ${piece}`;
        }
      }

      const cb = callbacksRef.current;
      const candidate = (finalChunk || interimChunk).trim();
      const agentLower = cb.getLatestAgentText().toLowerCase();
      if (
        cb.isAgentAudioPlaying() &&
        candidate.length >= 12 &&
        agentLower.includes(candidate.toLowerCase())
      ) {
        // Ignore acoustic feedback of MetaMate's own voice from laptop speakers
        return;
      }

      if (candidate.length >= 2) {
        cb.onBargeIn();
        cb.setOrbState("listening");
      }

      setInterimSpeech(interimChunk.trim());
      if (finalChunk.trim()) {
        setInterimSpeech("");
        cb.onFinalUtterance(finalChunk.trim());
      }
    };

    rec.onerror = (evt) => {
      const code = evt?.error ?? "";
      if (code === "not-allowed" || code === "service-not-allowed") {
        micActiveRef.current = false;
        setMicOn(false);
        setInterimSpeech("");
        callbacksRef.current.setOrbState("idle");
        callbacksRef.current.onPermissionBlocked();
      }
    };

    rec.onend = () => {
      if (!micActiveRef.current) return;
      if (restartTimerRef.current) clearTimeout(restartTimerRef.current);
      restartTimerRef.current = setTimeout(() => {
        if (micActiveRef.current) {
          startRecognition();
        }
      }, 120);
    };

    try {
      rec.start();
    } catch {
      // Handle rapid restart race cleanly
    }
  }, []);

  const toggleMic = useCallback(() => {
    if (micActiveRef.current) {
      micActiveRef.current = false;
      setMicOn(false);
      setInterimSpeech("");
      if (restartTimerRef.current) clearTimeout(restartTimerRef.current);
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore stop failure
      }
      callbacksRef.current.setOrbState("idle");
      return;
    }

    micActiveRef.current = true;
    setMicOn(true);
    callbacksRef.current.setOrbState("listening");
    startRecognition();
  }, [startRecognition]);

  const restartForLanguage = useCallback(
    (newLanguage: string) => {
      languageRef.current = newLanguage;
      if (!micActiveRef.current) return;
      setTimeout(() => {
        if (micActiveRef.current) startRecognition(newLanguage);
      }, 150);
    },
    [startRecognition]
  );

  useEffect(() => {
    return () => {
      micActiveRef.current = false;
      if (restartTimerRef.current) clearTimeout(restartTimerRef.current);
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore cleanup error
      }
    };
  }, []);

  return {
    micOn,
    micActiveRef,
    interimSpeech,
    toggleMic,
    restartForLanguage,
  };
}
