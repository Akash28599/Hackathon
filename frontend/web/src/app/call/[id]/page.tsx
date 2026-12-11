"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { UserPlus } from "lucide-react";
import type { AgentPersona, OrbState } from "@/components/orb/MetaMateOrb";
import type { LiveKitParticipantSummary } from "@/components/call/LiveKitRoomBridge";
import { CallHeader } from "@/components/call/CallHeader";
import { CallStage } from "@/components/call/CallStage";
import { BrainViewPanel } from "@/components/call/BrainViewPanel";
import { CallControlsBar } from "@/components/call/CallControlsBar";
import {
  shortLangCode,
  type BrainTraceItem,
  type InterpreterCaptionState,
  type RoiOverlay,
  type TranscriptTurn,
} from "@/components/call/types";
import { isAudienceAllowed, useCallVoice } from "@/hooks/useCallVoice";
import { useContinuousMic } from "@/hooks/useContinuousMic";
import { apiFetch, LANGUAGES, wsUrl } from "@/lib/api";
import { getAdminToken } from "@/lib/auth";

export default function CallRoomPage() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();
  const callId = params.id;

  const participantRole = searchParams.get("role") === "team" ? "team" : "prospect";
  const memberName = searchParams.get("member") || "Amaka Okafor";
  const inviteCode = searchParams.get("code") || "";

  const [mode, setMode] = useState<"mock" | "livekit">("mock");
  const [language, setLanguage] = useState("en-IN");
  const [voiceGender, setVoiceGender] = useState<"female" | "male">("female");
  const [teamLanguage, setTeamLanguage] = useState("en-NG");
  const [interpreterMode, setInterpreterMode] = useState(false);
  const [ttsUnavailableLang, setTtsUnavailableLang] = useState<string | null>(null);
  const [latestInterpreterCaption, setLatestInterpreterCaption] =
    useState<InterpreterCaptionState | null>(null);
  const [persona, setPersona] = useState<AgentPersona>("metamate");
  const [orbState, setOrbState] = useState<OrbState>("idle");
  const [intentScore, setIntentScore] = useState(35);
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);
  const [providerLabel, setProviderLabel] = useState("mock-llm");
  const [currentPage, setCurrentPage] = useState("/dashboard");
  const [screenB64, setScreenB64] = useState<string | null>(null);
  const [transcript, setTranscript] = useState<TranscriptTurn[]>([]);
  const [brainTraces, setBrainTraces] = useState<BrainTraceItem[]>([]);
  const [roiCard, setRoiCard] = useState<RoiOverlay | null>(null);
  const [handoffToast, setHandoffToast] = useState<string | null>(null);
  const [offeredSlots, setOfferedSlots] = useState<Array<{ id: string; label: string }>>([]);
  const [handoffMeetUrl, setHandoffMeetUrl] = useState<string | null>(null);
  const [humanJoined, setHumanJoined] = useState<string | null>(null);
  const [showCaptions, setShowCaptions] = useState(true);
  const [showBrain, setShowBrain] = useState(false);
  const [showTextInput, setShowTextInput] = useState(false);
  const [interactiveControl, setInteractiveControl] = useState(false);
  const [viewMode, setViewMode] = useState<"video" | "demo">("demo");
  const [camOn, setCamOn] = useState(false);
  const [camStream, setCamStream] = useState<MediaStream | null>(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [callStartedAt, setCallStartedAt] = useState<string | null>(null);
  const [prospectName, setProspectName] = useState("You");
  const [inputText, setInputText] = useState("");
  const [sending, setSending] = useState(false);
  const [ending, setEnding] = useState(false);
  const [lkToken, setLkToken] = useState<string>("");
  const [lkUrl, setLkUrl] = useState<string>(process.env.NEXT_PUBLIC_LIVEKIT_URL || "");
  const [, setLkConnected] = useState(false);
  const [lkScreenActive, setLkScreenActive] = useState(false);
  const [, setRemotePeers] = useState<LiveKitParticipantSummary[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const micActiveRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const turnSeqRef = useRef(0);
  const languageRef = useRef(language);
  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  const pushTrace = useCallback(
    (kind: BrainTraceItem["kind"], label: string, detail: string) => {
      setBrainTraces((prev) => {
        if (prev[0]?.label === label && prev[0]?.detail === detail) {
          return prev;
        }
        return [
          {
            id: `${Date.now()}-${Math.random()}`,
            kind,
            label,
            detail,
            ts: new Date().toLocaleTimeString(),
          },
          ...prev.slice(0, 24),
        ];
      });
    },
    []
  );

  const appendTranscriptTurn = useCallback(
    (turn: TranscriptTurn) => {
      if (!isAudienceAllowed(participantRole, turn.audience)) return;
      setTranscript((prev) =>
        prev.some((t) => t.ts === turn.ts && t.text === turn.text) ? prev : [...prev, turn]
      );
    },
    [participantRole]
  );

  const reportTurnDelivered = useCallback((turnId: string) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "voice.played", turn_id: turnId }));
    }
  }, []);

  const {
    voiceOn,
    setVoiceOn,
    syncVoiceGender,
    audioBlocked,
    audioRef,
    latestVoiceRef,
    playVoice,
    playChunk,
    stopAgentSpeech,
    replayPendingVoice,
    isAgentAudioRecent,
  } = useCallVoice({
    language,
    localRole: participantRole,
    voiceGender,
    micActiveRef,
    abortControllerRef,
    setOrbState,
    onRevealCaption: appendTranscriptTurn,
    onTurnDelivered: reportTurnDelivered,
  });

  const sendProspectMessage = useCallback(
    async (textToSend?: string) => {
      const clean = (textToSend ?? inputText).trim();
      if (!clean) return;
      const mySeq = ++turnSeqRef.current;
      // No separate turn.cancel here: the new turn itself supersedes the running one on the
      // server, and a cancel arriving after this message would cancel the new turn instead.
      stopAgentSpeech(abortControllerRef.current !== null);
      const controller = new AbortController();
      abortControllerRef.current = controller;

      setSending(true);
      if (!textToSend) setInputText("");
      setOrbState("thinking");
      try {
        await apiFetch(`/api/calls/${callId}/message`, {
          method: "POST",
          signal: controller.signal,
          body: JSON.stringify({
            text: clean,
            speaker_name: participantRole === "team" ? memberName : undefined,
            speaker_role: participantRole,
          }),
        });
      } catch {
        // Ignore transient/aborted turns when prospect interrupts
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
        if (mySeq === turnSeqRef.current) {
          setSending(false);
        }
      }
    },
    [callId, inputText, memberName, participantRole, stopAgentSpeech]
  );

  const sendMessageRef = useRef(sendProspectMessage);
  useEffect(() => {
    sendMessageRef.current = sendProspectMessage;
  }, [sendProspectMessage]);

  // The prospect talks over the agent: silence it (including clips of this reply still on
  // their way) and stop the walkthrough it is clicking through.
  const handleBargeIn = useCallback(() => {
    const wasSpeaking = Boolean(audioRef.current && !audioRef.current.paused);
    stopAgentSpeech(false);
    if (wasSpeaking && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "turn.cancel" }));
    }
  }, [audioRef, stopAgentSpeech]);

  const lastSpeakingPingRef = useRef(0);
  const notifyUserSpeaking = useCallback(() => {
    const now = Date.now();
    if (now - lastSpeakingPingRef.current < 1000) return;
    lastSpeakingPingRef.current = now;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "prospect.speaking" }));
    }
  }, []);

  const { micOn, userSpeaking, interimSpeech, toggleMic, restartForLanguage } = useContinuousMic({
    language: participantRole === "team" ? teamLanguage : language,
    micActiveRef,
    isAgentAudioPlaying: () => Boolean(audioRef.current && !audioRef.current.paused),
    isAgentAudioRecent: () => isAgentAudioRecent(),
    getLatestAgentText: () => latestVoiceRef.current?.text ?? "",
    onBargeIn: handleBargeIn,
    onUserSpeechStart: notifyUserSpeaking,
    onFinalUtterance: (spoken) => void sendMessageRef.current(spoken),
    onPermissionBlocked: () =>
      pushTrace("coach", "Microphone Blocked", "Allow microphone access in your browser."),
    setOrbState,
  });

  const restartForLanguageRef = useRef(restartForLanguage);
  useEffect(() => {
    restartForLanguageRef.current = restartForLanguage;
  }, [restartForLanguage]);

  // Initial load + team-join notification if arriving as human specialist
  useEffect(() => {
    let active = true;
    void apiFetch<{
      call: {
        mode: "mock" | "livekit";
        language: string;
        active_agent: AgentPersona;
        intent_score: number;
        current_page: string;
      };
      transcript: TranscriptTurn[];
      latest_frame_b64: string | null;
      latest_audio_b64?: string | null;
      latest_audio_mime?: string;
      greeting_audio_pending?: boolean;
    }>(`/api/calls/${callId}`)
      .then((data) => {
        if (!active) return;
        const callRec = data.call as {
          mode: "mock" | "livekit";
          language: string;
          voice_gender?: "female" | "male";
          team_language?: string;
          interpreter_mode?: boolean;
          active_agent: AgentPersona;
          intent_score: number;
          current_page: string;
          prospect_name?: string;
          started_at?: string;
        };
        setMode(callRec.mode);
        setLanguage(callRec.language || "en-IN");
        if (callRec.voice_gender === "male" || callRec.voice_gender === "female") {
          syncVoiceGender(callRec.voice_gender);
          setVoiceGender(callRec.voice_gender);
        }
        if (callRec.team_language) setTeamLanguage(callRec.team_language);
        if (typeof callRec.interpreter_mode === "boolean") {
          setInterpreterMode(callRec.interpreter_mode);
        }
        setPersona(callRec.active_agent || "metamate");
        setIntentScore(callRec.intent_score ?? 35);
        setCurrentPage(callRec.current_page || "/dashboard");
        if (callRec.prospect_name) setProspectName(callRec.prospect_name);
        if (callRec.started_at) setCallStartedAt(callRec.started_at);
        const list = (data.transcript ?? []).filter((t) =>
          isAudienceAllowed(participantRole, t.audience)
        );
        setTranscript(list);
        if (participantRole === "team") {
          const lastTeamInterp = [...list]
            .reverse()
            .find((t) => t.role === "interpreter" && t.audience === "team");
          if (lastTeamInterp) {
            setLatestInterpreterCaption({
              translated: lastTeamInterp.text,
              original: lastTeamInterp.original_text || "",
              srcLang: lastTeamInterp.source_lang || callRec.language || "hi",
              tgtLang: lastTeamInterp.lang || callRec.team_language || "en-NG",
              speaker: lastTeamInterp.source_speaker || "Prospect",
              ts: lastTeamInterp.ts,
              ttsUnavailable: Boolean(lastTeamInterp.tts_unavailable),
            });
          }
        }
        if (data.latest_frame_b64) setScreenB64(data.latest_frame_b64);
        const latestAudioAud =
          typeof (data as { latest_audio_audience?: unknown }).latest_audio_audience === "string"
            ? ((data as { latest_audio_audience?: string }).latest_audio_audience as string)
            : undefined;
        const lastAgent = [...list]
          .reverse()
          .find((t) => t.role === "metamate" || t.role === "ava" || t.role === "interpreter");
        if (
          lastAgent &&
          isAudienceAllowed(participantRole, latestAudioAud ?? lastAgent.audience) &&
          (Boolean(data.latest_audio_b64) || !data.greeting_audio_pending)
        ) {
          const turnKey = `${lastAgent.ts || ""}:${lastAgent.text}`;
          playVoice(
            data.latest_audio_b64,
            data.latest_audio_mime,
            lastAgent.text,
            turnKey,
            false,
            lastAgent,
            latestAudioAud ?? lastAgent.audience,
            Boolean(lastAgent.tts_unavailable)
          );
        }
      })
      .catch(() => {});

    if (participantRole === "team") {
      void apiFetch<{ token?: string; livekit_url?: string }>(`/api/calls/${callId}/join`, {
        method: "POST",
        body: JSON.stringify({
          name: memberName,
          role: "team",
          persona_role: "specialist",
          invite_code: inviteCode,
        }),
      })
        .then((res) => {
          if (!active) return;
          setHumanJoined(memberName);
          if (res.token && res.livekit_url) {
            setLkToken(res.token);
            setLkUrl(res.livekit_url);
          }
        })
        .catch(() => {
          if (active) setHumanJoined(null);
        });
    } else {
      const saved = sessionStorage.getItem(`metamate_lk_${callId}`);
      if (saved) {
        try {
          const parsed = JSON.parse(saved) as { token?: string; url?: string };
          if (parsed.token && parsed.url) {
            setLkToken(parsed.token);
            setLkUrl(parsed.url);
          }
        } catch {
          // ignore invalid session payload
        }
      } else {
        void apiFetch<{ token?: string; livekit_url?: string; mode?: string }>(
          `/api/calls/${callId}/join`,
          {
            method: "POST",
            body: JSON.stringify({
              name: "Prospect Guest",
              role: "prospect",
              persona_role: "committee",
            }),
          }
        )
          .then((res) => {
            if (active && res.mode === "livekit" && res.token && res.livekit_url) {
              setLkToken(res.token);
              setLkUrl(res.livekit_url);
            }
          })
          .catch(() => {});
      }
    }
    return () => {
      active = false;
    };
  }, [callId, inviteCode, memberName, participantRole, playVoice]);

  // Real-time WebSocket call room connection
  useEffect(() => {
    let disposed = false;
    let retries = 0;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;

    const handleMessage = (evt: MessageEvent) => {
      try {
        const msg = JSON.parse(evt.data as string) as {
          type: string;
          jpeg_b64?: string;
          data?: Record<string, unknown>;
        };
        if (msg.type === "screen.frame" && msg.jpeg_b64) {
          setScreenB64(msg.jpeg_b64);
          return;
        }
        const data = msg.data ?? {};
        if (msg.type === "state.snapshot") {
          const st = (data.state as Record<string, unknown>) ?? {};
          if (typeof st.language === "string") setLanguage(st.language);
          if (st.voice_gender === "male" || st.voice_gender === "female") {
            syncVoiceGender(st.voice_gender);
            setVoiceGender(st.voice_gender);
          }
          if (typeof st.team_language === "string") setTeamLanguage(st.team_language);
          if (typeof st.interpreter_mode === "boolean") setInterpreterMode(st.interpreter_mode);
          if (Array.isArray(st.transcript)) {
            const list = (st.transcript as TranscriptTurn[]).filter((t) =>
              isAudienceAllowed(participantRole, t.audience)
            );
            setTranscript(list);
            if (participantRole === "team") {
              const lastTeamInterp = [...list]
                .reverse()
                .find((t) => t.role === "interpreter" && t.audience === "team");
              if (lastTeamInterp) {
                setLatestInterpreterCaption({
                  translated: lastTeamInterp.text,
                  original: lastTeamInterp.original_text || "",
                  srcLang:
                    lastTeamInterp.source_lang ||
                    (typeof st.language === "string" ? st.language : "hi"),
                  tgtLang: lastTeamInterp.lang || "en-NG",
                  speaker: lastTeamInterp.source_speaker || "Prospect",
                  ts: lastTeamInterp.ts,
                  ttsUnavailable: Boolean(lastTeamInterp.tts_unavailable),
                });
              }
            }
            const latestAudioAud =
              typeof data.latest_audio_audience === "string"
                ? data.latest_audio_audience
                : undefined;
            const lastAgent = [...list]
              .reverse()
              .find((t) => t.role === "metamate" || t.role === "ava" || t.role === "interpreter");
            if (
              lastAgent &&
              isAudienceAllowed(participantRole, latestAudioAud ?? lastAgent.audience) &&
              (typeof data.latest_audio_b64 === "string" || !data.greeting_audio_pending)
            ) {
              const turnKey = `${lastAgent.ts || ""}:${lastAgent.text}`;
              playVoice(
                typeof data.latest_audio_b64 === "string" ? data.latest_audio_b64 : undefined,
                typeof data.latest_audio_mime === "string" ? data.latest_audio_mime : undefined,
                lastAgent.text,
                turnKey,
                false,
                lastAgent,
                latestAudioAud ?? lastAgent.audience,
                Boolean(lastAgent.tts_unavailable)
              );
            }
          }
          if (typeof st.started_at === "string") setCallStartedAt(st.started_at);
          if (typeof st.intent_score === "number") setIntentScore(st.intent_score);
          if (typeof st.active_agent === "string") setPersona(st.active_agent as AgentPersona);
          if (typeof data.latest_frame_b64 === "string") setScreenB64(data.latest_frame_b64);
        } else if (msg.type === "transcript.turn") {
          const turn = data as unknown as TranscriptTurn;
          if (!isAudienceAllowed(participantRole, turn.audience)) {
            return;
          }
          if (typeof turn.latency_ms === "number" && turn.role !== "interpreter") {
            setLastLatencyMs(turn.latency_ms);
          }
          if (participantRole === "team" && turn.role === "interpreter" && turn.audience === "team") {
            setLatestInterpreterCaption({
              translated: turn.text,
              original: turn.original_text || "",
              srcLang: turn.source_lang || languageRef.current,
              tgtLang: turn.lang || "en-NG",
              speaker: turn.source_speaker || "Prospect",
              ts: turn.ts,
              ttsUnavailable: Boolean(turn.tts_unavailable),
            });
          }
          if (turn.role === "metamate" || turn.role === "ava" || turn.role === "interpreter") {
            const turnKey = `${turn.ts || ""}:${turn.text}`;
            // Queue audio and caption together so step-by-step captions appear only as voice speaks them.
            playVoice(
              turn.audio_b64,
              turn.audio_mime,
              turn.text,
              turnKey,
              Boolean(turn.step_sync),
              turn,
              turn.audience,
              Boolean(turn.tts_unavailable)
            );
          } else {
            appendTranscriptTurn(turn);
          }
        } else if (msg.type === "voice.chunk") {
          const chunkAud = typeof data.audience === "string" ? data.audience : "all";
          if (!isAudienceAllowed(participantRole, chunkAud)) return;
          playChunk(
            String(data.turn_key ?? ""),
            typeof data.audio_b64 === "string" ? data.audio_b64 : null,
            typeof data.audio_mime === "string" ? data.audio_mime : undefined,
            typeof data.text === "string" ? data.text : "",
            chunkAud
          );
        } else if (msg.type === "voice.switched") {
          const g = String(data.gender || "female").toLowerCase() === "male" ? "male" : "female";
          syncVoiceGender(g);
          setVoiceGender(g);
          pushTrace("switch", "Voice Switch", `Active voice: ${String(data.label || g)}`);
        } else if (msg.type === "interpreter.started") {
          setInterpreterMode(true);
          if (typeof data.team_lang === "string") setTeamLanguage(data.team_lang);
          const pair = `${shortLangCode(String(data.prospect_lang || languageRef.current))}→${shortLangCode(String(data.team_lang || "en"))}`;
          pushTrace("interpreter", `Interpreter ${pair}`, "Two-way live translation enabled");
        } else if (msg.type === "interpreter.toggled") {
          const enabled = Boolean(data.enabled);
          setInterpreterMode(enabled);
          pushTrace(
            "interpreter",
            enabled ? "Interpreter On" : "Interpreter Off",
            enabled ? "Translating prospect & teammate turns" : "Direct quiet mode active"
          );
        } else if (msg.type === "interpreter.tts_unavailable") {
          const langLabel = String(data.label || data.language || "Language");
          setTtsUnavailableLang(langLabel);
          pushTrace("interpreter", "Interpreter Captions Only", `${langLabel} · beta / captions only`);
        } else if (msg.type === "interpreter.turn") {
          const srcCode = shortLangCode(String(data.src || ""));
          const tgtCode = shortLangCode(String(data.tgt || ""));
          const secs =
            typeof data.latency_ms === "number" ? ` ${(data.latency_ms / 1000).toFixed(1)}s` : "";
          pushTrace(
            "interpreter",
            `Interpreter ${srcCode}→${tgtCode}${secs}`,
            `${String(data.speaker || "")}: ${String(data.translated || "").slice(0, 80)}`
          );
          if (participantRole === "team" && data.to === "team") {
            setLatestInterpreterCaption({
              translated: String(data.translated || ""),
              original: String(data.original || ""),
              srcLang: String(data.src || languageRef.current),
              tgtLang: String(data.tgt || "en-NG"),
              speaker: String(data.speaker || "Prospect"),
              ts: new Date().toISOString(),
              ttsUnavailable: Boolean(data.tts_unavailable),
            });
          }
        } else if (msg.type === "orb.state") {
          setOrbState((data.state as OrbState) || "idle");
          if (data.agent) setPersona(data.agent as AgentPersona);
        } else if (msg.type === "agent.switched") {
          const agent = (data.agent as AgentPersona) || "metamate";
          setPersona(agent);
          setOrbState("handing_off");
          setTimeout(() => setOrbState("idle"), 1500);
          pushTrace("switch", "Agent Handoff", `Switched active speaker to ${agent}`);
        } else if (msg.type === "language.switched") {
          const code = String(data.code || "en-IN");
          const prev = languageRef.current;
          setLanguage(code);
          const autoLabel = data.auto_detected ? "Auto-switched language" : "Language Switch";
          pushTrace("switch", autoLabel, `Active language: ${String(data.label || code)}`);
          const sttBucket = (c: string) =>
            c === "yo" || c === "ha" || c === "ig" ? "spitch" : c === "hi" ? "hi" : c === "en-IN" ? "en-IN" : "multi";
          // The prospect's speech recognizer follows their language (asked for or detected);
          // a teammate keeps listening in their own language.
          if (participantRole !== "team" && sttBucket(prev) !== sttBucket(code)) {
            restartForLanguageRef.current(code);
          }
        } else if (msg.type === "skill.repaired") {
          const label = String(data.element_text || "live control");
          pushTrace(
            "switch",
            `Self-Healed: ${String(data.name || data.feature_id || "Skill")}`,
            `${String(data.caption || "Step")} -> recovered "${label}"`
          );
        } else if (msg.type === "roi.overlay") {
          setViewMode("demo");
          setRoiCard(data as unknown as RoiOverlay);
          pushTrace(
            "tool",
            "ROI Overlay",
            `₦${Number(data.estimated_monthly_value_ngn || 0).toLocaleString()}/mo estimate`
          );
        } else if (msg.type === "guardrail.blocked") {
          pushTrace("guardrail", "Guardrail Blocked", String(data.reason || "Restricted action"));
        } else if (msg.type === "skill.step") {
          setViewMode("demo");
          const stepTitle =
            data.action === "plan" || data.step === "Think & Plan"
              ? String(data.step || "Think & Plan")
              : `Step ${String(data.step)}/${String(data.total)}`;
          pushTrace("tool", stepTitle, String(data.caption || data.action));
        } else if (msg.type === "skill.executed") {
          setViewMode("demo");
          setCurrentPage(String(data.page || "/dashboard"));
          pushTrace(
            "tool",
            `Demoed ${String(data.name || data.feature_id)}`,
            `Verified on ${String(data.page)}`
          );
        } else if (msg.type === "handoff.requested") {
          const person = String(data.person || "Specialist");
          const slot = data.calendar_slot as string | undefined;
          const status = String(data.status || "");
          const msgSummary = typeof data.message === "string" ? data.message : "";
          setHandoffMeetUrl(
            typeof data.meet_url === "string" && data.meet_url.startsWith("https://meet.google.com/")
              ? data.meet_url
              : null
          );
          setHandoffToast(
            msgSummary ||
              (slot
                ? `Teammate busy — booked for ${slot}, calendar invite sent`
                : status === "calendar_unavailable"
                  ? `${person} notified on Slack (calendar availability unverified)`
                  : `${person} (${String(data.role || "sales")}) notified & ringing (~1 min)`)
          );
          setOrbState("handing_off");
          pushTrace("handoff", `Handoff -> ${person}`, String(data.reason || ""));
        } else if (msg.type === "availability.offered") {
          const slots = Array.isArray(data.slots)
            ? (data.slots as Array<{ id: string; label: string }>)
            : [];
          setOfferedSlots(slots.slice(0, 3));
          pushTrace("tool", "Availability", `${slots.length} open ${String(data.role || "sales")} slots`);
        } else if (msg.type === "meeting.scheduled") {
          setOfferedSlots([]);
          setHandoffMeetUrl(null);
          setHandoffToast(`Meeting booked with ${String(data.person)} on ${String(data.label)}`);
          pushTrace("handoff", `Meeting -> ${String(data.person)}`, String(data.label || ""));
        } else if (msg.type === "call.ending") {
          // The agent wrapped up: the prospect's tab ends the call once, for everyone.
          if (participantRole !== "team") void endDemoCall();
        } else if (msg.type === "call.ended") {
          // Ended here or on another tab: stop the mic and leave instead of a dead room.
          leaveEndedCall();
        } else if (msg.type === "participant.joined" && data.role === "team") {
          setHumanJoined(String(data.name));
          setHandoffToast(`${String(data.name)} joined the live call`);
          pushTrace("handoff", "Teammate Joined", `${String(data.name)} is now on the call`);
        } else if (msg.type === "brain.trace") {
          if (typeof data.intent_score === "number") setIntentScore(data.intent_score);
          if (typeof data.latency_ms === "number") setLastLatencyMs(data.latency_ms);
          if (typeof data.model === "string") {
            const fb = data.fallback_from ? ` (fallback from ${String(data.fallback_from)})` : "";
            setProviderLabel(`${String(data.provider)}/${String(data.model)}${fb}`);
          }
          if (typeof data.current_page === "string") setCurrentPage(data.current_page);
        } else if (msg.type === "coach.confusion") {
          pushTrace("coach", "Coach Alert: Confusion", String(data.reason || ""));
        }
      } catch {
        // Ignore malformed socket frames
      }
    };

    const connect = () => {
      const ws = new WebSocket(wsUrl(`/ws/call/${callId}`));
      wsRef.current = ws;
      ws.onopen = () => {
        retries = 0;
      };
      ws.onmessage = handleMessage;
      ws.onclose = () => {
        if (wsRef.current === ws) wsRef.current = null;
        if (disposed) return;
        // A network blip or API restart must not leave the call silent: reconnect. The
        // server's state.snapshot then restores captions, the screen and the latest reply.
        retryTimer = setTimeout(connect, Math.min(4000, 400 * 2 ** retries));
        retries += 1;
      };
    };
    connect();

    return () => {
      disposed = true;
      if (retryTimer) clearTimeout(retryTimer);
      const ws = wsRef.current;
      wsRef.current = null;
      ws?.close();
    };
  }, [appendTranscriptTurn, callId, participantRole, playChunk, playVoice, pushTrace, syncVoiceGender]);

  // Live recording elapsed timer (00:00)
  useEffect(() => {
    const timer = setInterval(() => {
      setElapsedSeconds((s) => s + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  // Optional local webcam preview when user toggles Camera
  useEffect(() => {
    if (!camOn) {
      setCamStream((prev) => {
        prev?.getTracks().forEach((t) => t.stop());
        return null;
      });
      return;
    }
    let cancelled = false;
    let activeStream: MediaStream | null = null;
    navigator.mediaDevices
      ?.getUserMedia({ video: true, audio: false })
      .then((stream) => {
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        activeStream = stream;
        setCamStream(stream);
      })
      .catch(() => {
        if (!cancelled) setCamOn(false);
      });

    return () => {
      cancelled = true;
      activeStream?.getTracks().forEach((t) => t.stop());
    };
  }, [camOn]);

  useEffect(() => {
    const controllerRef = abortControllerRef;
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  function switchLanguage(code: string) {
    setLanguage(code);
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "language.set", code }));
    }
    if (participantRole !== "team") {
      restartForLanguage(code);
    }
  }

  function switchVoice(gender: "female" | "male") {
    syncVoiceGender(gender);
    setVoiceGender(gender);
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "voice.set", gender }));
    }
  }

  function toggleInterpreter() {
    const next = !interpreterMode;
    setInterpreterMode(next);
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "interpreter.toggle", enabled: next }));
    }
  }

  async function sendRemoteClick(x: number, y: number) {
    stopAgentSpeech(false);
    pushTrace("tool", "Interactive Click", `Buyer clicked (${x}, ${y}) on shared product`);
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "remote.click", x, y }));
      return;
    }
    try {
      await apiFetch(`/api/calls/${callId}/click`, {
        method: "POST",
        body: JSON.stringify({ x, y }),
      });
    } catch {
      // Ignore transient click errors
    }
  }

  async function requestHumanNow(role = "sales") {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: "human.request",
          role,
          reason: `Prospect requested human assistant (${role})`,
        })
      );
    } else {
      await sendProspectMessage(`Can I talk to a human assistant in ${role}?`);
    }
  }

  // Refs, not state: the socket handler that calls these was created on the first render.
  const endingRef = useRef(false);
  const leftRef = useRef(false);

  function leaveEndedCall() {
    if (leftRef.current) return;
    leftRef.current = true;
    stopAgentSpeech();
    if (micActiveRef.current) toggleMic();
    // Analytics is admin-only; prospects and teammates land on the prospect-facing proposal
    router.push(getAdminToken() ? `/analytics/${callId}` : `/proposal/${callId}`);
  }

  async function endDemoCall() {
    if (endingRef.current || leftRef.current) return;
    endingRef.current = true;
    setEnding(true);
    try {
      stopAgentSpeech();
      if (micActiveRef.current) toggleMic();
      await apiFetch(`/api/calls/${callId}/end`, { method: "POST" });
      leaveEndedCall();
    } catch {
      endingRef.current = false;
      setEnding(false);
    }
  }

  const prospectLabel = participantRole === "team" ? memberName : prospectName || "You";

  return (
    <div className="h-screen overflow-hidden bg-[#FFFEFA] bg-[radial-gradient(ellipse_at_top_left,_rgba(255,210,31,0.16),_transparent_52%),radial-gradient(ellipse_at_bottom_right,_rgba(233,213,255,0.55),_transparent_55%)] text-[#171638] flex flex-col">
      <CallHeader
        persona={persona}
        participantRole={participantRole}
        humanJoined={humanJoined}
        elapsedSeconds={elapsedSeconds}
        audioBlocked={audioBlocked}
        voiceOn={voiceOn}
        onEnableAudio={replayPendingVoice}
        language={language}
        onSwitchLanguage={switchLanguage}
        voiceGender={voiceGender}
        onSwitchVoice={switchVoice}
        interpreterMode={interpreterMode}
        onToggleInterpreter={toggleInterpreter}
        showBrain={showBrain}
        onToggleBrain={() => setShowBrain((v) => !v)}
      />

      {handoffToast && (
        <div className="mx-5 mt-1 rounded-xl bg-[#FFFBEB] border border-[#FFD21F] px-4 py-2 text-xs text-[#171638] flex items-center justify-between shadow-xs">
          <span className="flex items-center gap-2 font-semibold">
            <UserPlus className="h-4 w-4 text-[#702CF5]" />
            {handoffToast}
          </span>
          <span className="flex items-center gap-3 shrink-0">
            {handoffMeetUrl && (
              <a
                href={handoffMeetUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="px-2.5 py-1 rounded-md bg-[#702CF5] text-white hover:bg-[#5E22D4] font-semibold transition"
              >
                Open Google Meet
              </a>
            )}
            <button
              type="button"
              onClick={() => {
                setHandoffToast(null);
                setHandoffMeetUrl(null);
              }}
              className="text-[#525072] hover:text-[#171638] font-medium"
            >
              Dismiss
            </button>
          </span>
        </div>
      )}

      {offeredSlots.length > 0 && (
        <div
          data-testid="meeting-slots"
          className="mx-5 mt-1 rounded-xl bg-[#F8F5FF] border border-[#E9D5FF] px-4 py-2 text-xs text-[#171638] flex flex-wrap items-center gap-2"
        >
          <span className="font-semibold">Pick a meeting time:</span>
          {offeredSlots.map((slot, i) => (
            <button
              key={slot.id}
              type="button"
              onClick={() => void sendProspectMessage(`Book option ${i + 1}`)}
              className="px-2.5 py-1 rounded-md bg-white border border-[#702CF5]/40 hover:bg-[#702CF5] hover:text-white font-semibold transition"
            >
              {slot.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setOfferedSlots([])}
            className="ml-auto text-[#525072] hover:text-[#171638] font-medium"
          >
            Dismiss
          </button>
        </div>
      )}

      <main className="flex-1 flex flex-col lg:flex-row gap-3.5 px-4 pb-2 min-h-0 overflow-hidden max-w-7xl w-full mx-auto">
        <CallStage
          mode={mode}
          lkToken={lkToken}
          lkUrl={lkUrl}
          micOn={micOn}
          camOn={camOn}
          camStream={camStream}
          userSpeaking={userSpeaking}
          persona={persona}
          orbState={orbState}
          prospectLabel={prospectLabel}
          humanJoined={humanJoined}
          localRole={participantRole}
          interpreterMode={interpreterMode}
          latestInterpreterCaption={latestInterpreterCaption}
          ttsUnavailableLang={ttsUnavailableLang}
          onToggleInterpreter={toggleInterpreter}
          viewMode={viewMode}
          onLkConnected={() => setLkConnected(true)}
          onParticipants={setRemotePeers}
          onScreenAvailable={setLkScreenActive}
          onAgentSwitch={setPersona}
          screenB64={screenB64}
          lkScreenActive={lkScreenActive}
          roiCard={roiCard}
          onCloseRoi={() => setRoiCard(null)}
          showCaptions={showCaptions}
          captions={transcript}
          callStartedAt={callStartedAt}
          elapsedSeconds={elapsedSeconds}
          onToggleCaptions={() => setShowCaptions((v) => !v)}
          interactiveControl={interactiveControl}
          onToggleInteractiveControl={() => setInteractiveControl((v) => !v)}
          onRemoteClick={(x, y) => void sendRemoteClick(x, y)}
          showTextInput={showTextInput}
          inputText={inputText}
          onInputChange={setInputText}
          interimSpeech={interimSpeech}
          sending={sending}
          onSubmitMessage={() => void sendProspectMessage()}
        />

        <BrainViewPanel
          orbState={orbState}
          persona={persona}
          showBrain={showBrain}
          providerLabel={providerLabel}
          intentScore={intentScore}
          brainTraces={brainTraces}
        />
      </main>

      <CallControlsBar
        micOn={micOn}
        onToggleMic={toggleMic}
        camOn={camOn}
        onToggleCam={() => setCamOn((v) => !v)}
        voiceOn={voiceOn}
        onToggleVoice={() => setVoiceOn((v) => !v)}
        showCaptions={showCaptions}
        onToggleCaptions={() => setShowCaptions((v) => !v)}
        viewMode={viewMode}
        hasScreen={Boolean(screenB64 && !lkScreenActive)}
        onToggleViewMode={() => setViewMode((m) => (m === "video" ? "demo" : "video"))}
        showTextInput={showTextInput}
        onToggleTextInput={() => setShowTextInput((v) => !v)}
        onRequestHuman={(role) => void requestHumanNow(role)}
        ending={ending}
        onEndCall={() => void endDemoCall()}
      />
    </div>
  );
}
