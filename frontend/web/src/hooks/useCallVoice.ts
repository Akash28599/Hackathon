"use client";

import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import type { OrbState } from "@/components/orb/MetaMateOrb";

interface PendingVoice {
  b64?: string | null;
  mime?: string;
  text: string;
  key?: string;
}

interface UseCallVoiceOptions {
  language: string;
  micActiveRef: MutableRefObject<boolean>;
  abortControllerRef: MutableRefObject<AbortController | null>;
  setOrbState: (state: OrbState) => void;
}

export function useCallVoice({
  language,
  micActiveRef,
  abortControllerRef,
  setOrbState,
}: UseCallVoiceOptions) {
  const [voiceOn, setVoiceOn] = useState(true);
  const [audioBlocked, setAudioBlocked] = useState(false);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const voiceOnRef = useRef(true);
  const staleAudioSkipsRef = useRef(0);
  const lastSpokenKeyRef = useRef("");
  const latestVoiceRef = useRef<PendingVoice | null>(null);
  const languageRef = useRef(language);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  const stopPlaybackOnly = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  const playVoice = useCallback(
    (audioB64?: string | null, audioMime?: string, text?: string, turnKey?: string) => {
      const cleanText = (text ?? "").trim();
      latestVoiceRef.current = { b64: audioB64, mime: audioMime, text: cleanText, key: turnKey };
      if (!voiceOnRef.current) return;
      if (turnKey && lastSpokenKeyRef.current === turnKey) return;
      if (turnKey) lastSpokenKeyRef.current = turnKey;

      stopPlaybackOnly();
      setOrbState("speaking");

      if (audioB64 && audioMime) {
        const audio = new Audio(`data:${audioMime};base64,${audioB64}`);
        audioRef.current = audio;
        audio.onended = () => {
          if (audioRef.current === audio) audioRef.current = null;
          setOrbState(micActiveRef.current ? "listening" : "idle");
        };
        audio
          .play()
          .then(() => {
            setAudioBlocked(false);
          })
          .catch(() => {
            setAudioBlocked(true);
            setOrbState(micActiveRef.current ? "listening" : "idle");
          });
        return;
      }

      if (cleanText && typeof window !== "undefined" && "speechSynthesis" in window) {
        try {
          const utt = new SpeechSynthesisUtterance(cleanText);
          utt.lang = languageRef.current === "hi" ? "hi-IN" : "en-NG";
          utt.onend = () => setOrbState(micActiveRef.current ? "listening" : "idle");
          utt.onerror = () => setOrbState(micActiveRef.current ? "listening" : "idle");
          window.speechSynthesis.speak(utt);
          setAudioBlocked(false);
          return;
        } catch {
          // Ignore SpeechSynthesis unavailability
        }
      }

      setTimeout(() => {
        setOrbState(micActiveRef.current ? "listening" : "idle");
      }, 1400);
    },
    [micActiveRef, setOrbState, stopPlaybackOnly]
  );

  const stopAgentSpeech = useCallback(
    (abortInFlight: boolean = true) => {
      stopPlaybackOnly();
      if (abortInFlight && abortControllerRef.current) {
        abortControllerRef.current.abort();
        abortControllerRef.current = null;
        staleAudioSkipsRef.current += 1;
      }
      setOrbState(micActiveRef.current ? "listening" : "idle");
    },
    [abortControllerRef, micActiveRef, setOrbState, stopPlaybackOnly]
  );

  const replayPendingVoice = useCallback(() => {
    const pending = latestVoiceRef.current;
    lastSpokenKeyRef.current = "";
    if (pending) {
      playVoice(pending.b64, pending.mime, pending.text, pending.key);
    } else {
      setAudioBlocked(false);
    }
  }, [playVoice]);

  useEffect(() => {
    voiceOnRef.current = voiceOn;
    if (!voiceOn) {
      stopPlaybackOnly();
    }
  }, [voiceOn, stopPlaybackOnly]);

  // Unlock initial browser audio playback cleanly on first user interaction
  useEffect(() => {
    const unlock = () => {
      if (!audioBlocked || !latestVoiceRef.current || !voiceOnRef.current) return;
      replayPendingVoice();
    };
    window.addEventListener("pointerdown", unlock, { passive: true });
    return () => window.removeEventListener("pointerdown", unlock);
  }, [audioBlocked, replayPendingVoice]);

  useEffect(() => {
    return () => {
      stopPlaybackOnly();
    };
  }, [stopPlaybackOnly]);

  return {
    voiceOn,
    setVoiceOn,
    audioBlocked,
    audioRef,
    latestVoiceRef,
    staleAudioSkipsRef,
    stopPlaybackOnly,
    playVoice,
    stopAgentSpeech,
    replayPendingVoice,
  };
}
