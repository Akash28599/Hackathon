"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type MutableRefObject,
} from "react";
import type { OrbState } from "@/components/orb/MetaMateOrb";
import type { TranscriptTurn } from "@/components/call/types";

export function isAudienceAllowed(
  localRole: "prospect" | "team",
  audience?: string,
): boolean {
  const target = audience || "all";
  if (target === "all") return true;
  return localRole === "team" ? target === "team" : target === "prospect";
}

interface PendingVoice {
  b64?: string | null;
  mime?: string;
  text: string;
  key?: string;
  captionTurn?: TranscriptTurn;
  captionsOnly?: boolean;
}

interface UseCallVoiceOptions {
  language: string;
  localRole?: "prospect" | "team";
  voiceGender?: "female" | "male";
  micActiveRef: MutableRefObject<boolean>;
  abortControllerRef: MutableRefObject<AbortController | null>;
  setOrbState: (state: OrbState) => void;
  onRevealCaption?: (turn: TranscriptTurn) => void;
  /** Called with an agent turn's id once it has been fully delivered (played or shown with voice off). */
  onTurnDelivered?: (turnId: string) => void;
}

export function useCallVoice({
  language,
  localRole = "prospect",
  voiceGender = "female",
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
  // The turn whose remaining sentence clips (voice.chunk events) may still be queued, and the
  // clips received for it, so an autoplay-blocked reply can be replayed in full.
  const activeTurnKeyRef = useRef("");
  const latestChunksRef = useRef<PendingVoice[]>([]);
  // When the agent's audio last stopped: room echo of its last words can still reach the mic.
  const lastAudioEndRef = useRef(0);
  const languageRef = useRef(language);
  const localRoleRef = useRef(localRole);
  const voiceGenderRef = useRef(voiceGender);
  const voicesRef = useRef<SpeechSynthesisVoice[]>([]);
  const activeTurnUsedServerAudioRef = useRef(false);
  // Once the agent's real (server) voice has played in this call, the computer's built-in voice
  // is never used again: it sounds like a different person cutting in.
  const serverVoiceHeardRef = useRef(false);
  const revealCaptionRef = useRef(onRevealCaption);
  const turnDeliveredRef = useRef(onTurnDelivered);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  useEffect(() => {
    localRoleRef.current = localRole;
  }, [localRole]);

  useEffect(() => {
    voiceGenderRef.current = voiceGender;
  }, [voiceGender]);

  const syncVoiceGender = useCallback((gender: "female" | "male") => {
    voiceGenderRef.current = gender;
  }, []);

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const synth = window.speechSynthesis;
    const loadVoices = () => {
      if (typeof synth.getVoices === "function") {
        const list = synth.getVoices();
        if (list.length > 0) voicesRef.current = list;
      }
    };
    loadVoices();
    synth.addEventListener?.("voiceschanged", loadVoices);
    return () => synth.removeEventListener?.("voiceschanged", loadVoices);
  }, []);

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
      if (!audioRef.current.paused) lastAudioEndRef.current = Date.now();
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
    lastAudioEndRef.current = Date.now();
    const next = audioQueueRef.current.shift();
    if (next && voiceOnRef.current) {
      startClipRef.current(next);
      return;
    }
    setOrbState(micActiveRef.current ? "listening" : "idle");
  }, [micActiveRef, setOrbState]);

  const speakWithBrowserFallback = useCallback(
    (text: string, item?: PendingVoice): boolean => {
      if (
        !text ||
        typeof window === "undefined" ||
        !("speechSynthesis" in window)
      ) {
        return false;
      }
      try {
        const utt = new SpeechSynthesisUtterance(text);
        const code = languageRef.current;
        utt.lang =
          code === "hi"
            ? "hi-IN"
            : code === "en-NG" || code === "pcm"
              ? "en-NG"
              : "en-IN";
        if (typeof window.speechSynthesis.getVoices === "function") {
          const liveVoices = window.speechSynthesis.getVoices();
          const voices = liveVoices.length > 0 ? liveVoices : voicesRef.current;
          const wantMale = voiceGenderRef.current === "male";
          const femaleHints = [
            "female",
            "zira",
            "hazel",
            "samantha",
            "aria",
            "jenny",
            "heera",
            "kalpana",
            "google uk english female",
            "google हिन्दी",
          ];
          const maleHints = [
            "male",
            "david",
            "mark",
            "george",
            "ryan",
            "daniel",
            "guy",
            "rishi",
            "prabhat",
            "ravi",
            "google uk english male",
          ];
          const matchLang = voices.filter((v) =>
            v.lang.toLowerCase().startsWith(utt.lang.slice(0, 2).toLowerCase()),
          );
          const pool = matchLang.length > 0 ? matchLang : voices;
          const wantHints = wantMale ? maleHints : femaleHints;
          const avoidHints = wantMale ? femaleHints : maleHints;
          const picked =
            pool.find((v) => {
              const n = v.name.toLowerCase();
              return (
                wantHints.some((h) => n.includes(h)) &&
                !avoidHints.some((h) => n.includes(h))
              );
            }) ||
            pool.find(
              (v) => !avoidHints.some((h) => v.name.toLowerCase().includes(h)),
            );
          if (picked) utt.voice = picked;
        }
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
    [finishOrAdvance, reportDelivered],
  );

  const startClip = useCallback(
    (item: PendingVoice) => {
      if (item.captionTurn) {
        revealCaptionRef.current?.(item.captionTurn);
      }
      if (!voiceOnRef.current || item.captionsOnly) {
        reportDelivered(item);
        if (audioQueueRef.current.length > 0) {
          finishOrAdvance();
        } else {
          setOrbState(micActiveRef.current ? "listening" : "idle");
        }
        return;
      }
      setOrbState("speaking");

      if (item.b64 && item.mime) {
        activeTurnUsedServerAudioRef.current = true;
        serverVoiceHeardRef.current = true;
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
            if (
              activeTurnUsedServerAudioRef.current ||
              serverVoiceHeardRef.current ||
              !speakWithBrowserFallback(item.text)
            ) {
              finishOrAdvance();
            }
          });
        return;
      }

      // If this turn already spoke via server neural TTS, never fall back to OS browser speech
      // for a missing chunk — switching voices mid-sentence sounds like a second person cut in.
      if (
        !activeTurnUsedServerAudioRef.current &&
        !serverVoiceHeardRef.current &&
        speakWithBrowserFallback(item.text)
      ) {
        return;
      }

      // No clip for this sentence: show it as a caption and move straight on, rather than a
      // long silent gap in the middle of the reply.
      setTimeout(() => {
        reportDelivered(item);
        finishOrAdvance();
      }, 250);
    },
    [
      finishOrAdvance,
      micActiveRef,
      reportDelivered,
      setOrbState,
      speakWithBrowserFallback,
    ],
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
      captionTurn?: TranscriptTurn,
      audience?: string,
      captionsOnly: boolean = false,
    ) => {
      const resolvedAudience = audience ?? captionTurn?.audience ?? "all";
      if (!isAudienceAllowed(localRoleRef.current, resolvedAudience)) {
        return;
      }
      const cleanText = (text ?? "").trim();
      // Browsers have no Yoruba, Hausa or Igbo voice: an English one would read the text out.
      const noBrowserVoice = ["yo", "ha", "ig"].includes(
        captionTurn?.lang ?? "",
      );
      const effectiveCaptionsOnly =
        captionsOnly ||
        Boolean(captionTurn?.tts_unavailable) ||
        (!audioB64 &&
          (resolvedAudience === "team" ||
            captionTurn?.role === "interpreter" ||
            noBrowserVoice));
      const item: PendingVoice = {
        b64: effectiveCaptionsOnly ? null : audioB64,
        mime: audioMime,
        text: cleanText,
        key: turnKey,
        captionTurn,
        captionsOnly: effectiveCaptionsOnly,
      };
      if (!effectiveCaptionsOnly) {
        latestVoiceRef.current = item;
      }
      if (!voiceOnRef.current || effectiveCaptionsOnly) {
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
      if (!queueStep) {
        activeTurnKeyRef.current = turnKey ?? "";
        activeTurnUsedServerAudioRef.current = Boolean(audioB64);
        latestChunksRef.current = [];
      }
      startClip(item);
    },
    [reportDelivered, startClip, stopPlaybackOnly],
  );

  /** Play a later sentence of the current reply after the clips before it. */
  const playChunk = useCallback(
    (
      turnKey: string,
      audioB64?: string | null,
      audioMime?: string,
      text?: string,
      audience?: string,
    ) => {
      if (!isAudienceAllowed(localRoleRef.current, audience)) return;
      if (!turnKey || activeTurnKeyRef.current !== turnKey) return;
      const item: PendingVoice = {
        b64: audioB64,
        mime: audioMime,
        text: (text ?? "").trim(),
      };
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
    [startClip],
  );

  /** True while agent audio plays and for a short tail after it stops. */
  const isAgentAudioRecent = useCallback((tailMs: number = 1200): boolean => {
    const playing = Boolean(audioRef.current && !audioRef.current.paused);
    return playing || Date.now() - lastAudioEndRef.current < tailMs;
  }, []);

  const stopAgentSpeech = useCallback(
    (abortInFlight: boolean = true) => {
      stopPlaybackOnly();
      activeTurnKeyRef.current = "";
      if (abortInFlight && abortControllerRef.current) {
        abortControllerRef.current.abort();
        abortControllerRef.current = null;
      }
      setOrbState(micActiveRef.current ? "listening" : "idle");
    },
    [abortControllerRef, micActiveRef, setOrbState, stopPlaybackOnly],
  );

  const replayPendingVoice = useCallback(() => {
    const pending = latestVoiceRef.current;
    lastSpokenKeyRef.current = "";
    if (pending) {
      const chunks = [...latestChunksRef.current];
      playVoice(
        pending.b64,
        pending.mime,
        pending.text,
        pending.key,
        false,
        pending.captionTurn,
      );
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

  useEffect(() => {
    const unlock = () => {
      if (!audioBlocked || !latestVoiceRef.current || !voiceOnRef.current)
        return;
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
    syncVoiceGender,
    audioBlocked,
    audioRef,
    latestVoiceRef,
    stopPlaybackOnly,
    playVoice,
    playChunk,
    stopAgentSpeech,
    replayPendingVoice,
    isAgentAudioRecent,
  };
}
