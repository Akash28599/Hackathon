"use client";

import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import type { OrbState } from "@/components/orb/MetaMateOrb";
import { API_URL, wsUrl } from "@/lib/api";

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
  if (code === "en-NG" || code === "pcm") return "en-NG";
  if (code === "hi") return "hi-IN";
  if (code === "yo") return "yo-NG";
  if (code === "ha") return "ha-NG";
  if (code === "ig") return "ig-NG";
  return "en-IN";
}

function pickSupportedAudioMime(): string | undefined {
  if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) return undefined;
  for (const candidate of ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"]) {
    if (MediaRecorder.isTypeSupported(candidate)) return candidate;
  }
  return undefined;
}

const NOISE_FILLERS = new Set(["uh", "um", "er", "ah", "hm", "hmm", "just", "mm", "oh"]);

function downsampleFloatToInt16(input: Float32Array, inRate: number, outRate: number = 16000): Int16Array {
  if (inRate === outRate) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i++) {
      const s = Math.max(-1, Math.min(1, input[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }
  const ratio = inRate / outRate;
  const outLen = Math.max(1, Math.floor(input.length / ratio));
  const out = new Int16Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const pos = i * ratio;
    const idx = Math.floor(pos);
    const frac = pos - idx;
    const s0 = input[idx] ?? 0;
    const s1 = input[Math.min(input.length - 1, idx + 1)] ?? s0;
    const sample = Math.max(-1, Math.min(1, s0 + (s1 - s0) * frac));
    out[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
  }
  return out;
}

/**
 * The mic picked up the agent's own voice: the words appear in the agent's line in the same
 * order. Sharing common words ("can you show the leads" vs a long agent line) is not an echo,
 * so a prospect talking over the agent is never thrown away.
 */
function isLikelyAgentEcho(candidate: string, agentText: string): boolean {
  const cand = normalizeForEcho(candidate);
  const agent = normalizeForEcho(agentText);
  if (!cand || !agent) return false;
  if (cand.length >= 8 && agent.includes(cand)) return true;
  const words = cand.split(" ");
  if (words.length < 3) return false;
  let hits = 0;
  for (let i = 0; i + 2 < words.length; i++) {
    if (agent.includes(`${words[i]} ${words[i + 1]} ${words[i + 2]}`)) hits++;
  }
  return hits / (words.length - 2) >= 0.6;
}

function normalizeForEcho(text: string): string {
  return text
    .toLowerCase()
    .replace(/[.,!?;:"'()[\]\-–—…]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/** Word for word part of what the agent just said: its echo, finalized after the audio stopped. */
function isVerbatimAgentEcho(candidate: string, agentText: string): boolean {
  const cand = normalizeForEcho(candidate);
  if (cand.length < 12 || cand.split(" ").length < 3) return false;
  return normalizeForEcho(agentText).includes(cand);
}

interface UseContinuousMicOptions {
  language: string;
  micActiveRef: MutableRefObject<boolean>;
  isAgentAudioPlaying: () => boolean;
  /** Agent audio is playing or stopped only a moment ago. */
  isAgentAudioRecent?: () => boolean;
  getLatestAgentText: () => string;
  onBargeIn: () => void;
  /** The prospect started a new utterance (sent so the agent holds its guided tour). */
  onUserSpeechStart?: () => void;
  onFinalUtterance: (text: string) => void;
  onPermissionBlocked: () => void;
  setOrbState: (state: OrbState) => void;
}

export function useContinuousMic({
  language,
  micActiveRef,
  isAgentAudioPlaying,
  isAgentAudioRecent,
  getLatestAgentText,
  onBargeIn,
  onUserSpeechStart,
  onFinalUtterance,
  onPermissionBlocked,
  setOrbState,
}: UseContinuousMicOptions) {
  const [micOn, setMicOn] = useState(false);
  const [userSpeaking, setUserSpeaking] = useState(false);
  const [interimSpeech, setInterimSpeech] = useState("");

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const sttWsRef = useRef<WebSocket | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const pcmCleanupRef = useRef<(() => void) | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const utterancePartsRef = useRef<string[]>([]);
  const latestInterimRef = useRef<string>("");
  const flushTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const interimStuckTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const restartTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const manualCloseRef = useRef(false);
  // Liveness: when audio last reached the speech stream, and which pipeline is running.
  const lastAudioSentRef = useRef(0);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const modeRef = useRef<"idle" | "starting" | "connecting" | "streaming" | "webspeech" | "chunked">(
    "idle"
  );
  const watchdogRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // Spitch (Yoruba / Hausa / Igbo speech input) answered "unavailable": use streaming instead.
  const spitchUnavailableRef = useRef(false);
  const startStreamingRef = useRef<(lang?: string) => Promise<void>>(async () => {});
  const languageRef = useRef(language);

  const callbacksRef = useRef({
    isAgentAudioPlaying,
    isAgentAudioRecent,
    getLatestAgentText,
    onBargeIn,
    onUserSpeechStart,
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
      isAgentAudioRecent,
      getLatestAgentText,
      onBargeIn,
      onUserSpeechStart,
      onFinalUtterance,
      onPermissionBlocked,
      setOrbState,
    };
  }, [
    isAgentAudioPlaying,
    isAgentAudioRecent,
    getLatestAgentText,
    onBargeIn,
    onUserSpeechStart,
    onFinalUtterance,
    onPermissionBlocked,
    setOrbState,
  ]);

  const flushUtteranceBuffer = useCallback(() => {
    if (flushTimerRef.current) {
      clearTimeout(flushTimerRef.current);
      flushTimerRef.current = null;
    }
    if (interimStuckTimerRef.current) {
      clearTimeout(interimStuckTimerRef.current);
      interimStuckTimerRef.current = null;
    }
    const parts = [...utterancePartsRef.current];
    const leftoverInterim = latestInterimRef.current.trim();
    if (parts.length === 0 && leftoverInterim.length >= 3) {
      parts.push(leftoverInterim);
    }
    const joined = parts.join(" ").trim();
    utterancePartsRef.current = [];
    latestInterimRef.current = "";
    setInterimSpeech("");
    if (!joined || NOISE_FILLERS.has(joined.toLowerCase())) {
      callbacksRef.current.setOrbState(micActiveRef.current ? "listening" : "idle");
      return;
    }
    callbacksRef.current.onFinalUtterance(joined);
  }, [micActiveRef]);

  const cleanupResources = useCallback(() => {
    if (flushTimerRef.current) {
      clearTimeout(flushTimerRef.current);
      flushTimerRef.current = null;
    }
    if (interimStuckTimerRef.current) {
      clearTimeout(interimStuckTimerRef.current);
      interimStuckTimerRef.current = null;
    }
    if (restartTimerRef.current) {
      clearTimeout(restartTimerRef.current);
      restartTimerRef.current = null;
    }
    utterancePartsRef.current = [];
    latestInterimRef.current = "";
    setUserSpeaking(false);
    modeRef.current = "idle";
    audioCtxRef.current = null;
    if (pcmCleanupRef.current) {
      try {
        pcmCleanupRef.current();
      } catch {
        // ignore audio context cleanup
      }
      pcmCleanupRef.current = null;
    }
    if (recorderRef.current) {
      try {
        if (recorderRef.current.state !== "inactive") recorderRef.current.stop();
      } catch {
        // ignore recorder cleanup
      }
      recorderRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    if (sttWsRef.current) {
      manualCloseRef.current = true;
      try {
        sttWsRef.current.close();
      } catch {
        // ignore ws cleanup
      }
      sttWsRef.current = null;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore prior recognition cleanup
      }
      recognitionRef.current = null;
    }
  }, []);

  const startWebSpeechFallback = useCallback((langOverride?: string) => {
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
    modeRef.current = "webspeech";
    lastAudioSentRef.current = Date.now();
    rec.lang = speechLangForCode(langOverride ?? languageRef.current);
    rec.continuous = true;
    rec.interimResults = true;
    recognitionRef.current = rec;

    rec.onresult = (event) => {
      if (!micActiveRef.current || recognitionRef.current !== rec) return;
      lastAudioSentRef.current = Date.now();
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
      const lowerCand = candidate.toLowerCase();
      const agentLower = cb.getLatestAgentText().toLowerCase();
      if (
        cb.isAgentAudioPlaying() &&
        candidate.length >= 10 &&
        agentLower.includes(lowerCand)
      ) {
        return;
      }

      // Background noise comes out as single stray words: only real speech cuts the agent off.
      const candWords = candidate.split(/\s+/).filter(Boolean).length;
      if (candidate.length >= 3 && (candWords >= 2 || !cb.isAgentAudioPlaying())) {
        if (cb.isAgentAudioPlaying()) cb.onBargeIn();
        cb.setOrbState("listening");
      }

      setInterimSpeech(interimChunk.trim());
      const cleanFinal = finalChunk.trim();
      const loneWordOverAgent = cb.isAgentAudioPlaying() && candWords < 2;
      if (cleanFinal && !loneWordOverAgent && !NOISE_FILLERS.has(cleanFinal.toLowerCase())) {
        setInterimSpeech("");
        cb.onFinalUtterance(cleanFinal);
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
        if (micActiveRef.current && recognitionRef.current === rec) {
          startWebSpeechFallback();
        }
      }, 140);
    };

    try {
      rec.start();
    } catch {
      // A restart raced the previous session's end: try again shortly.
      if (restartTimerRef.current) clearTimeout(restartTimerRef.current);
      restartTimerRef.current = setTimeout(() => {
        if (micActiveRef.current && recognitionRef.current === rec) startWebSpeechFallback();
      }, 600);
    }
  }, [micActiveRef]);

  const startSpitchChunkedMic = useCallback(
    async (targetLang: string) => {
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
      } catch {
        micActiveRef.current = false;
        setMicOn(false);
        setInterimSpeech("");
        callbacksRef.current.setOrbState("idle");
        callbacksRef.current.onPermissionBlocked();
        return;
      }

      if (!micActiveRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      mediaStreamRef.current = stream;
      modeRef.current = "chunked";

      const mimeType = pickSupportedAudioMime();
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser);
      const bins = new Uint8Array(analyser.fftSize);

      let chunks: Blob[] = [];
      let speechDetected = false;
      let lastVoiceAt = Date.now();
      let startedAt = Date.now();

      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (evt) => {
        if (evt.data.size > 0) chunks.push(evt.data);
      };

      recorder.onstop = () => {
        const blobParts = chunks;
        chunks = [];
        const hadSpeech = speechDetected;
        speechDetected = false;
        if (hadSpeech && blobParts.length > 0 && micActiveRef.current) {
          const blob = new Blob(blobParts, { type: mimeType || "audio/webm" });
          // Captured now: the clip may hold the agent's own voice if it was speaking.
          const agentWasAudible = callbacksRef.current.isAgentAudioRecent?.() ?? false;
          setInterimSpeech("Transcribing...");
          void fetch(`${API_URL}/api/stt/transcribe?lang=${encodeURIComponent(targetLang)}`, {
            method: "POST",
            headers: { "Content-Type": mimeType || "audio/webm" },
            body: blob,
          })
            .then((r) => (r.ok ? (r.json() as Promise<{ text?: string; engine?: string }>) : null))
            .then((res) => {
              setInterimSpeech("");
              if (!micActiveRef.current) return;
              if (res?.engine === "unavailable") {
                // No Yoruba/Hausa/Igbo recognizer configured: say so instead of going silent,
                // and keep listening with the English/Pidgin recognizer.
                spitchUnavailableRef.current = true;
                setInterimSpeech(
                  `${targetLang.toUpperCase()} voice input isn't set up yet: speak English or Pidgin, or type`
                );
                setTimeout(() => setInterimSpeech(""), 5000);
                cleanupResources();
                if (micActiveRef.current) void startStreamingRef.current(targetLang);
                return;
              }
              const text = (res?.text || "").trim();
              if (
                agentWasAudible &&
                isVerbatimAgentEcho(text, callbacksRef.current.getLatestAgentText())
              ) {
                return;
              }
              if (text && !NOISE_FILLERS.has(text.toLowerCase())) {
                callbacksRef.current.onFinalUtterance(text);
              }
            })
            .catch(() => setInterimSpeech(""));
        }
        if (micActiveRef.current && recorder.state === "inactive") {
          startedAt = Date.now();
          try {
            recorder.start();
          } catch {
            // ignore stop race
          }
        } else {
          void ctx.close().catch(() => {});
        }
      };

      recorder.start();

      const poll = () => {
        if (!micActiveRef.current) {
          void ctx.close().catch(() => {});
          return;
        }
        analyser.getByteTimeDomainData(bins);
        let peak = 0;
        for (let i = 0; i < bins.length; i++) {
          const dev = Math.abs(bins[i] - 128);
          if (dev > peak) peak = dev;
        }
        const now = Date.now();
        // While the agent speaks, its own voice leaks into the mic: only a louder,
        // close-to-the-mic voice counts as the prospect talking over it.
        const speechPeak = callbacksRef.current.isAgentAudioPlaying() ? 32 : 10;
        if (peak >= speechPeak) {
          if (!speechDetected) {
            speechDetected = true;
            callbacksRef.current.onBargeIn();
            callbacksRef.current.setOrbState("listening");
            setInterimSpeech(`Listening (${targetLang.toUpperCase()})...`);
          }
          lastVoiceAt = now;
        }
        const elapsed = now - startedAt;
        if ((speechDetected && now - lastVoiceAt > 1100) || elapsed > 5500) {
          if (recorder.state === "recording") {
            recorder.stop();
          }
        }
        restartTimerRef.current = setTimeout(poll, 160);
      };
      restartTimerRef.current = setTimeout(poll, 160);
    },
    [micActiveRef]
  );

  const startStreamingMic = useCallback(
    async (langOverride?: string) => {
      cleanupResources();
      manualCloseRef.current = false;
      // Waiting for the mic (a permission prompt can take a while): not a stall.
      modeRef.current = "starting";
      lastAudioSentRef.current = Date.now();
      const targetLang = langOverride ?? languageRef.current;
      // Yoruba / Hausa / Igbo route through Spitch STT instead of unsupported Chrome SpeechRecognition
      if (targetLang in { yo: true, ha: true, ig: true } && !spitchUnavailableRef.current) {
        if (typeof MediaRecorder !== "undefined") {
          await startSpitchChunkedMic(targetLang);
        } else {
          startWebSpeechFallback(targetLang);
        }
        return;
      }
      if (typeof MediaRecorder === "undefined") {
        startWebSpeechFallback(targetLang);
        return;
      }

      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
      } catch {
        micActiveRef.current = false;
        setMicOn(false);
        setInterimSpeech("");
        callbacksRef.current.setOrbState("idle");
        callbacksRef.current.onPermissionBlocked();
        return;
      }

      if (!micActiveRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      mediaStreamRef.current = stream;

      const useLinearPcm =
        typeof window !== "undefined" &&
        Boolean(window.AudioContext || (window as unknown as { webkitAudioContext: unknown }).webkitAudioContext);
      const encoding = useLinearPcm ? "linear16" : "webm";
      const ws = new WebSocket(
        wsUrl(`/ws/stt?lang=${encodeURIComponent(targetLang)}&encoding=${encoding}&sample_rate=16000`)
      );
      sttWsRef.current = ws;
      modeRef.current = "connecting";
      lastAudioSentRef.current = Date.now();
      let streamingReady = false;

      ws.onmessage = (evt) => {
        if (!micActiveRef.current || sttWsRef.current !== ws) return;
        try {
          const msg = JSON.parse(evt.data as string) as {
            type: string;
            text?: string;
            confidence?: number;
            is_final?: boolean;
            speech_final?: boolean;
          };
          if (msg.type === "unavailable") {
            const wasStreaming = streamingReady;
            cleanupResources();
            if (!micActiveRef.current) return;
            if (wasStreaming) {
              // A stream that worked dropped (network blip): reconnect instead of downgrading.
              restartTimerRef.current = setTimeout(() => {
                if (micActiveRef.current) void startStreamingMic(targetLang);
              }, 400);
            } else {
              startWebSpeechFallback(targetLang);
            }
            return;
          }
          if (msg.type === "ready") {
            streamingReady = true;
            modeRef.current = "streaming";
            lastAudioSentRef.current = Date.now();
            if (useLinearPcm) {
              const AudioCtx =
                window.AudioContext ||
                (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
              const audioCtx = new AudioCtx();
              audioCtxRef.current = audioCtx;
              if (audioCtx.state === "suspended") {
                void audioCtx.resume().catch(() => {});
              }
              const source = audioCtx.createMediaStreamSource(stream);
              const processor = audioCtx.createScriptProcessor(2048, 1, 1);
              const zeroGain = audioCtx.createGain();
              zeroGain.gain.value = 0;

              processor.onaudioprocess = (audioEvt) => {
                if (!micActiveRef.current || ws.readyState !== WebSocket.OPEN) return;
                const channel = audioEvt.inputBuffer.getChannelData(0);
                let energy = 0;
                for (let i = 0; i < channel.length; i += 4) {
                  energy = Math.max(energy, Math.abs(channel[i]));
                }
                if (energy > 0.028) {
                  setUserSpeaking(true);
                } else {
                  setUserSpeaking(false);
                }
                const pcm16 = downsampleFloatToInt16(channel, audioCtx.sampleRate, 16000);
                ws.send(pcm16.buffer);
                lastAudioSentRef.current = Date.now();
              };

              source.connect(processor);
              processor.connect(zeroGain);
              zeroGain.connect(audioCtx.destination);
              pcmCleanupRef.current = () => {
                processor.disconnect();
                source.disconnect();
                zeroGain.disconnect();
                void audioCtx.close().catch(() => {});
              };
            } else {
              const mimeType = pickSupportedAudioMime();
              const recorder = mimeType
                ? new MediaRecorder(stream, { mimeType })
                : new MediaRecorder(stream);
              recorderRef.current = recorder;
              recorder.ondataavailable = (chunkEvt) => {
                if (chunkEvt.data.size > 0 && ws.readyState === WebSocket.OPEN) {
                  ws.send(chunkEvt.data);
                  lastAudioSentRef.current = Date.now();
                }
              };
              recorder.start(180);
            }
            return;
          }
          if (msg.type === "utterance_end") {
            const hasPending =
              utterancePartsRef.current.length > 0 || latestInterimRef.current.trim().length >= 3;
            if (hasPending) {
              flushUtteranceBuffer();
            } else {
              setInterimSpeech("");
            }
            return;
          }
          if (msg.type === "transcript" && msg.text) {
            const cb = callbacksRef.current;
            const piece = msg.text.trim();
            if (!piece) return;
            const conf = Number(msg.confidence ?? 1.0);
            const agentLower = cb.getLatestAgentText().toLowerCase();
            if (cb.isAgentAudioPlaying() && isLikelyAgentEcho(piece, agentLower)) {
              return;
            }
            // The echo of the agent's last words can be finalized just after its audio stopped.
            if (cb.isAgentAudioRecent?.() && isVerbatimAgentEcho(piece, agentLower)) {
              return;
            }
            const words = piece.split(/\s+/).filter(Boolean);
            const strayNoise =
              words.length === 1 &&
              (NOISE_FILLERS.has(words[0].toLowerCase().replace(/[^a-z]/g, "")) || conf < 0.75);
            if (strayNoise) return;
            if (cb.isAgentAudioPlaying()) {
              // Require clear multi-word barge-in while agent speaks so brief echoes/noise never cut agent off.
              const intentionalBargeIn =
                (Boolean(msg.is_final) && words.length >= 2 && conf >= 0.56) ||
                (words.length >= 3 && conf >= 0.68);
              if (!intentionalBargeIn) return;
              cb.onBargeIn();
              cb.setOrbState("listening");
            } else {
              cb.setOrbState("listening");
            }
            if (utterancePartsRef.current.length === 0 && !latestInterimRef.current) {
              cb.onUserSpeechStart?.();
            }

            if (msg.is_final) {
              latestInterimRef.current = "";
              if (interimStuckTimerRef.current) {
                clearTimeout(interimStuckTimerRef.current);
                interimStuckTimerRef.current = null;
              }
              utterancePartsRef.current.push(piece);
              const buffered = utterancePartsRef.current.join(" ");
              setInterimSpeech(buffered);
              if (flushTimerRef.current) clearTimeout(flushTimerRef.current);
              const wordCount = buffered.split(/\s+/).filter(Boolean).length;
              // Allow natural mid-sentence breath pauses without chopping into fragments.
              const delayMs = msg.speech_final && wordCount >= 2 ? 380 : 1200;
              flushTimerRef.current = setTimeout(flushUtteranceBuffer, delayMs);
            } else {
              latestInterimRef.current = piece;
              const preview = [...utterancePartsRef.current, piece].join(" ");
              setInterimSpeech(preview);
              if (interimStuckTimerRef.current) clearTimeout(interimStuckTimerRef.current);
              interimStuckTimerRef.current = setTimeout(() => {
                if (utterancePartsRef.current.length > 0 || latestInterimRef.current.trim().length >= 3) {
                  flushUtteranceBuffer();
                } else {
                  setInterimSpeech("");
                }
              }, 2100);
            }
          }
        } catch {
          // Ignore malformed STT payloads
        }
      };

      ws.onerror = () => {
        if (sttWsRef.current !== ws) return;
        if (!streamingReady && micActiveRef.current && !manualCloseRef.current) {
          cleanupResources();
          startWebSpeechFallback(targetLang);
        }
      };

      ws.onclose = () => {
        if (sttWsRef.current !== ws) return;
        if (manualCloseRef.current || !micActiveRef.current) return;
        cleanupResources();
        if (!streamingReady) {
          startWebSpeechFallback(targetLang);
        } else {
          // Stream dropped mid-call (e.g. Deepgram idle/network blip) — reconnect cleanly while Mic stays On.
          restartTimerRef.current = setTimeout(() => {
            if (micActiveRef.current) {
              void startStreamingMic(targetLang);
            }
          }, 220);
        }
      };
    },
    [cleanupResources, flushUtteranceBuffer, micActiveRef, startSpitchChunkedMic, startWebSpeechFallback]
  );

  useEffect(() => {
    startStreamingRef.current = startStreamingMic;
  }, [startStreamingMic]);

  // Watchdog: while the mic is on, make sure audio is still reaching the recognizer, and
  // restart listening if it stalled (dropped socket, suspended audio, ended recognition).
  useEffect(() => {
    if (!micOn) return;
    watchdogRef.current = setInterval(() => {
      if (!micActiveRef.current) return;
      const ctx = audioCtxRef.current;
      if (ctx && ctx.state === "suspended") void ctx.resume().catch(() => {});
      const quietFor = Date.now() - lastAudioSentRef.current;
      const ws = sttWsRef.current;
      const mode = modeRef.current;
      let stalled = false;
      if (mode === "streaming") {
        stalled = !ws || ws.readyState !== WebSocket.OPEN || quietFor > 4000;
      } else if (mode === "connecting") {
        stalled = quietFor > 12000;
      } else if (mode === "starting") {
        stalled = quietFor > 20000;
      } else if (mode === "webspeech") {
        stalled = !recognitionRef.current && !restartTimerRef.current;
      } else if (mode === "idle") {
        stalled = !restartTimerRef.current;
      }
      if (stalled) {
        lastAudioSentRef.current = Date.now();
        void startStreamingRef.current(languageRef.current);
      }
    }, 3000);
    return () => {
      if (watchdogRef.current) clearInterval(watchdogRef.current);
      watchdogRef.current = null;
    };
  }, [micOn, micActiveRef]);

  const toggleMic = useCallback(() => {
    if (micActiveRef.current) {
      micActiveRef.current = false;
      setMicOn(false);
      setInterimSpeech("");
      cleanupResources();
      callbacksRef.current.setOrbState("idle");
      return;
    }

    micActiveRef.current = true;
    setMicOn(true);
    callbacksRef.current.setOrbState("listening");
    void startStreamingMic();
  }, [cleanupResources, micActiveRef, startStreamingMic]);

  const restartForLanguage = useCallback(
    (newLanguage: string) => {
      languageRef.current = newLanguage;
      if (!micActiveRef.current) return;
      setTimeout(() => {
        if (micActiveRef.current) void startStreamingMic(newLanguage);
      }, 150);
    },
    [micActiveRef, startStreamingMic]
  );

  useEffect(() => {
    return () => {
      micActiveRef.current = false;
      cleanupResources();
    };
  }, [cleanupResources, micActiveRef]);

  return {
    micOn,
    userSpeaking,
    micActiveRef,
    interimSpeech,
    toggleMic,
    restartForLanguage,
  };
}
