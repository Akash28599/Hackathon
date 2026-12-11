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
import type { BrainTraceItem, RoiOverlay, TranscriptTurn } from "@/components/call/types";
import { useCallVoice } from "@/hooks/useCallVoice";
import { useContinuousMic } from "@/hooks/useContinuousMic";
import { apiFetch, LANGUAGES, wsUrl } from "@/lib/api";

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

  const appendTranscriptTurn = useCallback((turn: TranscriptTurn) => {
    setTranscript((prev) =>
      prev.some((t) => t.ts === turn.ts && t.text === turn.text) ? prev : [...prev, turn]
    );
  }, []);

  const {
    voiceOn,
    setVoiceOn,
    audioBlocked,
    audioRef,
    latestVoiceRef,
    stopPlaybackOnly,
    playVoice,
    playChunk,
    stopAgentSpeech,
    replayPendingVoice,
  } = useCallVoice({
    language,
    micActiveRef,
    abortControllerRef,
    setOrbState,
    onRevealCaption: appendTranscriptTurn,
  });

  const sendProspectMessage = useCallback(
    async (textToSend?: string) => {
      const clean = (textToSend ?? inputText).trim();
      if (!clean) return;
      const mySeq = ++turnSeqRef.current;
      stopAgentSpeech(abortControllerRef.current !== null);
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "turn.cancel" }));
      }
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
            speaker_name: humanJoined || participantRole === "team" ? memberName : undefined,
            speaker_role: humanJoined ? "team" : "prospect",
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

  const { micOn, userSpeaking, interimSpeech, toggleMic, restartForLanguage } = useContinuousMic({
    language,
    micActiveRef,
    isAgentAudioPlaying: () => Boolean(audioRef.current && !audioRef.current.paused),
    getLatestAgentText: () => latestVoiceRef.current?.text ?? "",
    onBargeIn: stopPlaybackOnly,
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
    }>(`/api/calls/${callId}`)
      .then((data) => {
        if (!active) return;
        const callRec = data.call as {
          mode: "mock" | "livekit";
          language: string;
          active_agent: AgentPersona;
          intent_score: number;
          current_page: string;
          prospect_name?: string;
          started_at?: string;
        };
        setMode(callRec.mode);
        setLanguage(callRec.language || "en-IN");
        setPersona(callRec.active_agent || "metamate");
        setIntentScore(callRec.intent_score ?? 35);
        setCurrentPage(callRec.current_page || "/dashboard");
        if (callRec.prospect_name) setProspectName(callRec.prospect_name);
        if (callRec.started_at) setCallStartedAt(callRec.started_at);
        const list = data.transcript ?? [];
        setTranscript(list);
        if (data.latest_frame_b64) setScreenB64(data.latest_frame_b64);
        const lastAgent = [...list]
          .reverse()
          .find((t) => t.role === "metamate" || t.role === "ava");
        if (lastAgent) {
          const turnKey = `${lastAgent.ts || ""}:${lastAgent.text}`;
          playVoice(data.latest_audio_b64, data.latest_audio_mime, lastAgent.text, turnKey);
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
    const ws = new WebSocket(wsUrl(`/ws/call/${callId}`));
    wsRef.current = ws;

    ws.onmessage = (evt) => {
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
          if (Array.isArray(st.transcript)) {
            const list = st.transcript as TranscriptTurn[];
            setTranscript(list);
            const lastAgent = [...list]
              .reverse()
              .find((t) => t.role === "metamate" || t.role === "ava");
            if (lastAgent) {
              const turnKey = `${lastAgent.ts || ""}:${lastAgent.text}`;
              playVoice(
                typeof data.latest_audio_b64 === "string" ? data.latest_audio_b64 : undefined,
                typeof data.latest_audio_mime === "string" ? data.latest_audio_mime : undefined,
                lastAgent.text,
                turnKey
              );
            }
          }
          if (typeof st.language === "string") setLanguage(st.language);
          if (typeof st.started_at === "string") setCallStartedAt(st.started_at);
          if (typeof st.intent_score === "number") setIntentScore(st.intent_score);
          if (typeof st.active_agent === "string") setPersona(st.active_agent as AgentPersona);
          if (typeof data.latest_frame_b64 === "string") setScreenB64(data.latest_frame_b64);
        } else if (msg.type === "transcript.turn") {
          const turn = data as unknown as TranscriptTurn;
          if (typeof turn.latency_ms === "number") setLastLatencyMs(turn.latency_ms);
          if (turn.role === "metamate" || turn.role === "ava") {
            const turnKey = `${turn.ts || ""}:${turn.text}`;
            // Queue audio and caption together so step-by-step captions appear only as voice speaks them.
            playVoice(
              turn.audio_b64,
              turn.audio_mime,
              turn.text,
              turnKey,
              Boolean(turn.step_sync),
              turn
            );
          } else {
            appendTranscriptTurn(turn);
          }
        } else if (msg.type === "voice.chunk") {
          playChunk(
            String(data.turn_key ?? ""),
            typeof data.audio_b64 === "string" ? data.audio_b64 : null,
            typeof data.audio_mime === "string" ? data.audio_mime : undefined,
            typeof data.text === "string" ? data.text : ""
          );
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
          if (data.auto_detected && sttBucket(prev) !== sttBucket(code)) {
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
        } else if (msg.type === "call.ending") {
          void endDemoCall();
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

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [appendTranscriptTurn, callId, playChunk, playVoice, pushTrace]);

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
    restartForLanguage(code);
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

  async function endDemoCall() {
    if (ending) return;
    setEnding(true);
    try {
      stopAgentSpeech();
      if (micOn) toggleMic();
      await apiFetch(`/api/calls/${callId}/end`, { method: "POST" });
      router.push(`/analytics/${callId}`);
    } catch {
      setEnding(false);
    }
  }

  return (
    <div className="h-screen overflow-hidden bg-[#090910] bg-[radial-gradient(ellipse_at_top_left,_rgba(145,71,255,0.14),_transparent_55%),radial-gradient(ellipse_at_bottom_right,_rgba(198,154,255,0.12),_transparent_55%)] text-white flex flex-col">
      <CallHeader
        persona={persona}
        humanJoined={humanJoined}
        elapsedSeconds={elapsedSeconds}
        audioBlocked={audioBlocked}
        voiceOn={voiceOn}
        onEnableAudio={replayPendingVoice}
        language={language}
        onSwitchLanguage={switchLanguage}
        showBrain={showBrain}
        onToggleBrain={() => setShowBrain((v) => !v)}
      />

      {handoffToast && (
        <div className="mx-5 mt-1 rounded-xl bg-teal-500/15 border border-teal-500/40 px-4 py-2 text-xs text-teal-200 flex items-center justify-between">
          <span className="flex items-center gap-2 font-medium">
            <UserPlus className="h-4 w-4 text-teal-300" />
            {handoffToast}
          </span>
          <button
            type="button"
            onClick={() => setHandoffToast(null)}
            className="text-teal-300 hover:text-white"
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
          prospectLabel={participantRole === "team" ? memberName : prospectName || "You"}
          humanJoined={humanJoined}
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
