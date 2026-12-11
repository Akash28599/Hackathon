"use client";

import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import type { OrbState } from "@/components/orb/MetaMateOrb";
import type { TranscriptTurn } from "@/components/call/types";

interface PendingVoice {
  b64?: string | null;
  mime?: string;
  text: string;
  key?: string;
  captionTurn?: TranscriptTurn;
}

interface UseCallVoiceOptions {
  language: string;
  micActiveRef: MutableRefObject<boolean>;
  abortControllerRef: MutableRefObject<AbortController | null>;
  setOrbState: (state: OrbState) => void;
  onRevealCaption?: (turn: TranscriptTurn) => void;
  /** Called with an agent turn's id once it has been fully delivered (played or shown with voice off). */
  onTurnDelivered?: (turnId: string) => void;
}

export function useCallVoice({
  language,
  micActiveRef,
  abortControllerRef,
  setOrbState,
  onRevealCaption,
  onTurnDelivered,
}: UseCallVoiceOptions) {
  const [voiceOn, setVoiceOn] = useState(true);
  const [audioBlocked, setAudioBlocked] = useState(false);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioQueueRef = useRef<PendingVoice[]>([]);
  const voiceOnRef = useRef(true);
  const lastSpokenKeyRef = useRef("");
  const latestVoiceRef = useRef<PendingVoice | null>(null);
  const languageRef = useRef(language);
  const revealCaptionRef = useRef(onRevealCaption);
  const turnDeliveredRef = useRef(onTurnDelivered);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  useEffect(() => {
    revealCaptionRef.current = onRevealCaption;
  }, [onRevealCaption]);

  useEffect(() => {
    turnDeliveredRef.current = onTurnDelivered;
  }, [onTurnDelivered]);

  // Tell the server a line was heard. Clips that are stopped, fail or never play are not
  // reported, which is how the server knows where an interrupted walkthrough was cut off.
  const reportDelivered = useCallback((item: PendingVoice) => {
    const id = item.captionTurn?.id;
    if (id) turnDeliveredRef.current?.(id);
  }, []);

  const stopPlaybackOnly = useCallback(() => {
    audioQueueRef.current = [];
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  const startClipRef = useRef<(item: PendingVoice) => void>(() => {});

  const finishOrAdvance = useCallback(() => {
    const next = audioQueueRef.current.shift();
    if (next && voiceOnRef.current) {
      startClipRef.current(next);
      return;
    }
    setOrbState(micActiveRef.current ? "listening" : "idle");
  }, [micActiveRef, setOrbState]);

  const speakWithBrowserFallback = useCallback(
    (text: string, item?: PendingVoice): boolean => {
      if (!text || typeof window === "undefined" || !("speechSynthesis" in window)) {
        return false;
      }
      try {
        const utt = new SpeechSynthesisUtterance(text);
        utt.lang = languageRef.current === "hi" ? "hi-IN" : "en-NG";
        utt.onend = () => {
          if (item) reportDelivered(item);
          finishOrAdvance();
        };
        utt.onerror = () => finishOrAdvance();
        window.speechSynthesis.speak(utt);
        setAudioBlocked(false);
        return true;
      } catch {
        return false;
      }
    },
    [finishOrAdvance, reportDelivered]
  );

  const startClip = useCallback(
    (item: PendingVoice) => {
      if (item.captionTurn) {
        revealCaptionRef.current?.(item.captionTurn);
      }
      if (!voiceOnRef.current) {
        reportDelivered(item);
        return;
      }
      setOrbState("speaking");

      if (item.b64 && item.mime) {
        const audio = new Audio(`data:${item.mime};base64,${item.b64}`);
        audioRef.current = audio;
        audio.onended = () => {
          if (audioRef.current === audio) audioRef.current = null;
          reportDelivered(item);
          finishOrAdvance();
        };
        audio
          .play()
          .then(() => {
            setAudioBlocked(false);
          })
          .catch((err: unknown) => {
            if (audioRef.current === audio) audioRef.current = null;
            const errName = err instanceof Error ? err.name : "";
            if (errName === "NotAllowedError") {
              setAudioBlocked(true);
              setOrbState(micActiveRef.current ? "listening" : "idle");
              return;
            }
            if (!speakWithBrowserFallback(item.text, item)) {
              finishOrAdvance();
            }
          });
        return;
      }

      if (speakWithBrowserFallback(item.text, item)) {
        return;
      }

      setTimeout(() => {
        reportDelivered(item);
        finishOrAdvance();
      }, 1400);
    },
    [finishOrAdvance, micActiveRef, reportDelivered, setOrbState, speakWithBrowserFallback]
  );

  useEffect(() => {
    startClipRef.current = startClip;
  }, [startClip]);

  const playVoice = useCallback(
    (
      audioB64?: string | null,
      audioMime?: string,
      text?: string,
      turnKey?: string,
      queueStep: boolean = false,
      captionTurn?: TranscriptTurn
    ) => {
      const cleanText = (text ?? "").trim();
      const item: PendingVoice = {
        b64: audioB64,
        mime: audioMime,
        text: cleanText,
        key: turnKey,
        captionTurn,
      };
      latestVoiceRef.current = item;
      if (!voiceOnRef.current) {
        if (captionTurn) revealCaptionRef.current?.(captionTurn);
        reportDelivered(item);
        return;
      }
      if (turnKey && lastSpokenKeyRef.current === turnKey) return;
      if (turnKey) lastSpokenKeyRef.current = turnKey;

      const isPlaying =
        Boolean(audioRef.current && !audioRef.current.paused) ||
        (typeof window !== "undefined" &&
          "speechSynthesis" in window &&
          window.speechSynthesis.speaking);

      if (queueStep && isPlaying) {
        audioQueueRef.current.push(item);
        return;
      }

      stopPlaybackOnly();
      startClip(item);
    },
    [reportDelivered, startClip, stopPlaybackOnly]
  );

  const stopAgentSpeech = useCallback(
    (abortInFlight: boolean = true) => {
      stopPlaybackOnly();
      if (abortInFlight && abortControllerRef.current) {
        abortControllerRef.current.abort();
        abortControllerRef.current = null;
      }
      setOrbState(micActiveRef.current ? "listening" : "idle");
    },
    [abortControllerRef, micActiveRef, setOrbState, stopPlaybackOnly]
  );

  const replayPendingVoice = useCallback(() => {
    const pending = latestVoiceRef.current;
    lastSpokenKeyRef.current = "";
    if (pending) {
      playVoice(pending.b64, pending.mime, pending.text, pending.key, false, pending.captionTurn);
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
    stopPlaybackOnly,
    playVoice,
    stopAgentSpeech,
    replayPendingVoice,
  };
}
