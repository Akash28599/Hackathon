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
  const audioQueueRef = useRef<PendingVoice[]>([]);
  const voiceOnRef = useRef(true);
  const staleAudioSkipsRef = useRef(0);
  const lastSpokenKeyRef = useRef("");
  const latestVoiceRef = useRef<PendingVoice | null>(null);
  // The turn whose remaining sentence clips (voice.chunk events) may still be queued, and the
  // clips received for it, so an autoplay-blocked reply can be replayed in full.
  const activeTurnKeyRef = useRef("");
  const latestChunksRef = useRef<PendingVoice[]>([]);
  const languageRef = useRef(language);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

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

  const startClip = useCallback(
    (item: PendingVoice) => {
      if (!voiceOnRef.current) return;
      setOrbState("speaking");

      if (item.b64 && item.mime) {
        const audio = new Audio(`data:${item.mime};base64,${item.b64}`);
        audioRef.current = audio;
        audio.onended = () => {
          if (audioRef.current === audio) audioRef.current = null;
          finishOrAdvance();
        };
        audio
          .play()
          .then(() => {
            setAudioBlocked(false);
          })
          .catch(() => {
            if (audioRef.current === audio) audioRef.current = null;
            setAudioBlocked(true);
            setOrbState(micActiveRef.current ? "listening" : "idle");
          });
        return;
      }

      if (item.text && typeof window !== "undefined" && "speechSynthesis" in window) {
        try {
          const utt = new SpeechSynthesisUtterance(item.text);
          const code = languageRef.current;
          utt.lang =
            code === "hi" ? "hi-IN" : code === "en-NG" || code === "pcm" ? "en-NG" : "en-IN";
          utt.onend = () => finishOrAdvance();
          utt.onerror = () => finishOrAdvance();
          window.speechSynthesis.speak(utt);
          setAudioBlocked(false);
          return;
        } catch {
          // Ignore SpeechSynthesis unavailability
        }
      }

      setTimeout(() => {
        finishOrAdvance();
      }, 1400);
    },
    [finishOrAdvance, micActiveRef, setOrbState]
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
      queueStep: boolean = false
    ) => {
      const cleanText = (text ?? "").trim();
      const item: PendingVoice = {
        b64: audioB64,
        mime: audioMime,
        text: cleanText,
        key: turnKey,
      };
      latestVoiceRef.current = item;
      if (!voiceOnRef.current) return;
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
      if (!queueStep) {
        activeTurnKeyRef.current = turnKey ?? "";
        latestChunksRef.current = [];
      }
      startClip(item);
    },
    [startClip, stopPlaybackOnly]
  );

  /** Play a later sentence of the current reply after the clips before it. */
  const playChunk = useCallback(
    (turnKey: string, audioB64?: string | null, audioMime?: string, text?: string) => {
      if (!turnKey || activeTurnKeyRef.current !== turnKey) return;
      const item: PendingVoice = { b64: audioB64, mime: audioMime, text: (text ?? "").trim() };
      latestChunksRef.current.push(item);
      if (!voiceOnRef.current) return;
      const isPlaying =
        Boolean(audioRef.current && !audioRef.current.paused) ||
        (typeof window !== "undefined" &&
          "speechSynthesis" in window &&
          window.speechSynthesis.speaking);
      if (isPlaying || audioQueueRef.current.length > 0) {
        audioQueueRef.current.push(item);
        return;
      }
      startClip(item);
    },
    [startClip]
  );

  const stopAgentSpeech = useCallback(
    (abortInFlight: boolean = true) => {
      stopPlaybackOnly();
      activeTurnKeyRef.current = "";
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
      const chunks = [...latestChunksRef.current];
      playVoice(pending.b64, pending.mime, pending.text, pending.key);
      latestChunksRef.current = chunks;
      audioQueueRef.current.push(...chunks);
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
    playChunk,
    stopAgentSpeech,
    replayPendingVoice,
  };
}
