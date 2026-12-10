"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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

  const [mode, setMode] = useState<"mock" | "livekit">("mock");
  const [language, setLanguage] = useState("en-NG");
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
  const [showBrain, setShowBrain] = useState(true);
  const [camOn, setCamOn] = useState(false);
  const [inputText, setInputText] = useState("");
  const [sending, setSending] = useState(false);
  const [ending, setEnding] = useState(false);
  const [lkToken, setLkToken] = useState<string>("");
  const [lkUrl, setLkUrl] = useState<string>(process.env.NEXT_PUBLIC_LIVEKIT_URL || "");
  const [lkConnected, setLkConnected] = useState(false);
  const [lkScreenActive, setLkScreenActive] = useState(false);
  const [remotePeers, setRemotePeers] = useState<LiveKitParticipantSummary[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const camStreamRef = useRef<MediaStream | null>(null);
  const micActiveRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const turnSeqRef = useRef(0);

  const pushTrace = useCallback(
    (kind: BrainTraceItem["kind"], label: string, detail: string) => {
      setBrainTraces((prev) => [
        {
          id: `${Date.now()}-${Math.random()}`,
          kind,
          label,
          detail,
          ts: new Date().toLocaleTimeString(),
        },
        ...prev.slice(0, 24),
      ]);
    },
    []
  );

  const {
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
  } = useCallVoice({
    language,
    micActiveRef,
    abortControllerRef,
    setOrbState,
  });

  const sendProspectMessage = useCallback(
    async (textToSend?: string) => {
      const clean = (textToSend ?? inputText).trim();
      if (!clean) return;
      const mySeq = ++turnSeqRef.current;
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

  const { micOn, interimSpeech, toggleMic, restartForLanguage } = useContinuousMic({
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
        setMode(data.call.mode);
        setLanguage(data.call.language || "en-NG");
        setPersona(data.call.active_agent || "metamate");
        setIntentScore(data.call.intent_score ?? 35);
        setCurrentPage(data.call.current_page || "/dashboard");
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
        body: JSON.stringify({ name: memberName, role: "team", persona_role: "specialist" }),
      })
        .then((res) => {
          if (!active) return;
          setHumanJoined(memberName);
          if (res.token && res.livekit_url) {
            setLkToken(res.token);
            setLkUrl(res.livekit_url);
          }
        })
        .catch(() => {});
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
  }, [callId, memberName, participantRole, playVoice]);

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
          if (typeof st.intent_score === "number") setIntentScore(st.intent_score);
          if (typeof st.active_agent === "string") setPersona(st.active_agent as AgentPersona);
          if (typeof data.latest_frame_b64 === "string") setScreenB64(data.latest_frame_b64);
        } else if (msg.type === "transcript.turn") {
          const turn = data as unknown as TranscriptTurn;
          setTranscript((prev) => [...prev, turn]);
          if (typeof turn.latency_ms === "number") setLastLatencyMs(turn.latency_ms);
          if (turn.role === "metamate" || turn.role === "ava") {
            if (staleAudioSkipsRef.current > 0) {
              staleAudioSkipsRef.current -= 1;
            } else {
              const turnKey = `${turn.ts || ""}:${turn.text}`;
              playVoice(turn.audio_b64, turn.audio_mime, turn.text, turnKey);
            }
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
          const code = String(data.code || "en-NG");
          setLanguage(code);
          pushTrace("switch", "Language Switch", `Active language: ${String(data.label || code)}`);
        } else if (msg.type === "roi.overlay") {
          setRoiCard(data as unknown as RoiOverlay);
          pushTrace(
            "tool",
            "ROI Overlay",
            `₦${Number(data.estimated_monthly_value_ngn || 0).toLocaleString()}/mo estimate`
          );
        } else if (msg.type === "guardrail.blocked") {
          pushTrace("guardrail", "Guardrail Blocked", String(data.reason || "Restricted action"));
        } else if (msg.type === "skill.step") {
          pushTrace(
            "tool",
            `Step ${String(data.step)}/${String(data.total)}`,
            String(data.caption || data.action)
          );
        } else if (msg.type === "skill.executed") {
          setCurrentPage(String(data.page || "/dashboard"));
          pushTrace(
            "tool",
            `Demoed ${String(data.name || data.feature_id)}`,
            `Verified on ${String(data.page)}`
          );
        } else if (msg.type === "handoff.requested") {
          const person = String(data.person || "Sales Specialist");
          const slot = data.calendar_slot as string | undefined;
          setHandoffToast(
            slot
              ? `Teammate busy — booked for ${slot}, calendar invite sent`
              : `${person} (${String(data.role || "sales")}) notified on Slack & joining (~1 min)`
          );
          setOrbState("handing_off");
          pushTrace("handoff", `Handoff -> ${person}`, String(data.reason || ""));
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
  }, [callId, playVoice, pushTrace, staleAudioSkipsRef]);

  // Optional local webcam preview when user toggles Camera
  useEffect(() => {
    if (!camOn) {
      camStreamRef.current?.getTracks().forEach((t) => t.stop());
      camStreamRef.current = null;
      return;
    }
    navigator.mediaDevices
      ?.getUserMedia({ video: true, audio: false })
      .then((stream) => {
        camStreamRef.current = stream;
        if (videoRef.current) videoRef.current.srcObject = stream;
      })
      .catch(() => setCamOn(false));

    return () => {
      camStreamRef.current?.getTracks().forEach((t) => t.stop());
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

  async function requestHumanNow() {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: "human.request",
          role: "sales",
          reason: "Prospect clicked Talk to a human",
        })
      );
    } else {
      await sendProspectMessage("Can I talk to a human from sales?");
    }
  }

  async function endDemoCall() {
    setEnding(true);
    try {
      await apiFetch(`/api/calls/${callId}/end`, { method: "POST" });
      router.push(`/analytics/${callId}`);
    } catch {
      setEnding(false);
    }
  }

  const latestCaption = useMemo(
    () => (transcript.length ? transcript[transcript.length - 1] : null),
    [transcript]
  );
  const activeLangObj = LANGUAGES.find((l) => l.code === language) ?? LANGUAGES[0];

  return (
    <div className="min-h-screen bg-[#171717] text-zinc-100 flex flex-col">
      <CallHeader
        persona={persona}
        humanJoined={humanJoined}
        mode={mode}
        lkConnected={lkConnected}
        remotePeersCount={remotePeers.length}
        currentPage={currentPage}
        audioBlocked={audioBlocked}
        voiceOn={voiceOn}
        onEnableAudio={replayPendingVoice}
        lastLatencyMs={lastLatencyMs}
        language={language}
        onSwitchLanguage={switchLanguage}
        showBrain={showBrain}
        onToggleBrain={() => setShowBrain((v) => !v)}
      />

      {handoffToast && (
        <div className="mx-5 mt-3 rounded-xl bg-teal-500/15 border border-teal-500/40 px-4 py-2.5 text-xs text-teal-200 flex items-center justify-between">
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

      <main className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4 p-4 min-h-0">
        <CallStage
          mode={mode}
          lkToken={lkToken}
          lkUrl={lkUrl}
          micOn={micOn}
          camOn={camOn}
          onLkConnected={() => setLkConnected(true)}
          onParticipants={setRemotePeers}
          onScreenAvailable={setLkScreenActive}
          onAgentSwitch={setPersona}
          screenB64={screenB64}
          lkScreenActive={lkScreenActive}
          currentPage={currentPage}
          onQuickPrompt={(prompt) => void sendProspectMessage(prompt)}
          roiCard={roiCard}
          onCloseRoi={() => setRoiCard(null)}
          showCaptions={showCaptions}
          latestCaption={latestCaption}
          activeLangLabel={activeLangObj.label}
          activeLangShort={activeLangObj.short}
          inputText={inputText}
          onInputChange={setInputText}
          interimSpeech={interimSpeech}
          sending={sending}
          onSubmitMessage={() => void sendProspectMessage()}
        />

        <BrainViewPanel
          orbState={orbState}
          persona={persona}
          camOn={camOn}
          videoRef={videoRef}
          participantRole={participantRole}
          memberName={memberName}
          humanJoined={humanJoined}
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
        onRequestHuman={() => void requestHumanNow()}
        ending={ending}
        onEndCall={() => void endDemoCall()}
      />
    </div>
  );
}
