"use client";

import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { Captions, Languages, MoreHorizontal, MousePointerClick, Send, Volume2 } from "lucide-react";
import {
  LiveKitRoomBridge,
  type LiveKitParticipantSummary,
} from "@/components/call/LiveKitRoomBridge";
import type { AgentPersona, OrbState } from "@/components/orb/MetaMateOrb";
import {
  formatInterpreterPairBadge,
  fullLangName,
  type InterpreterCaptionState,
  type RoiOverlay,
  type TranscriptTurn,
} from "@/components/call/types";

interface CallStageProps {
  mode: "mock" | "livekit";
  lkToken: string;
  lkUrl: string;
  micOn: boolean;
  camOn: boolean;
  camStream: MediaStream | null;
  userSpeaking: boolean;
  persona: AgentPersona;
  orbState: OrbState;
  prospectLabel: string;
  humanJoined: string | null;
  localRole?: "prospect" | "team";
  interpreterMode?: boolean;
  latestInterpreterCaption?: InterpreterCaptionState | null;
  ttsUnavailableLang?: string | null;
  onToggleInterpreter?: () => void;
  viewMode: "video" | "demo";
  onLkConnected: () => void;
  onParticipants: (peers: LiveKitParticipantSummary[]) => void;
  onScreenAvailable: (available: boolean) => void;
  onAgentSwitch: (persona: AgentPersona) => void;
  screenB64: string | null;
  lkScreenActive: boolean;
  roiCard: RoiOverlay | null;
  onCloseRoi: () => void;
  showCaptions: boolean;
  captions: TranscriptTurn[];
  callStartedAt: string | null;
  elapsedSeconds: number;
  onToggleCaptions: () => void;
  interactiveControl: boolean;
  onToggleInteractiveControl: () => void;
  onRemoteClick: (x: number, y: number) => void;
  showTextInput: boolean;
  inputText: string;
  onInputChange: (val: string) => void;
  interimSpeech: string;
  sending: boolean;
  onSubmitMessage: () => void;
}

function HumanVideoTile({
  camOn,
  camStream,
  prospectLabel,
  userSpeaking,
  compact = false,
  dense = false,
}: {
  camOn: boolean;
  camStream: MediaStream | null;
  prospectLabel: string;
  userSpeaking: boolean;
  compact?: boolean;
  dense?: boolean;
}) {
  const attachVideo = useCallback(
    (node: HTMLVideoElement | null) => {
      if (node && camStream && node.srcObject !== camStream) {
        node.srcObject = camStream;
      }
    },
    [camStream]
  );

  const sizeClass = !compact
    ? "h-full min-h-[240px]"
    : dense
      ? "h-24 sm:h-28 lg:h-[104px] xl:h-[132px] shrink-0"
      : "h-40 sm:h-44 lg:flex-1 lg:min-h-[140px]";

  return (
    <div
      className={`relative rounded-2xl overflow-hidden bg-gradient-to-br from-[#191724] via-[#12111B] to-[#0D0D15] border transition-all duration-300 ${
        userSpeaking
          ? "border-[#9147FF]/80 shadow-[0_0_32px_rgba(145,71,255,0.28)]"
          : "border-white/[0.1]"
      } ${sizeClass}`}
    >
      {camOn && camStream ? (
        <video
          ref={attachVideo}
          autoPlay
          muted
          playsInline
          className="w-full h-full object-cover scale-x-[-1]"
        />
      ) : (
        <div className="w-full h-full flex flex-col items-center justify-center">
          <div
            className={`${
              compact ? "h-16 w-16 text-lg" : "h-24 w-24 text-2xl"
            } rounded-full bg-gradient-to-br from-amber-500/20 via-[#9147FF]/20 to-zinc-800 border border-white/15 flex items-center justify-center font-semibold text-white shadow-inner`}
          >
            {prospectLabel.slice(0, 1).toUpperCase()}
          </div>
        </div>
      )}

      {userSpeaking && (
        <span className="absolute top-3.5 left-3.5 h-2.5 w-2.5 rounded-full bg-emerald-400 shadow-[0_0_10px_#34d399] animate-pulse" />
      )}

      <div className="absolute bottom-3 left-3 px-2.5 py-1 rounded-md bg-black/60 backdrop-blur-md border border-white/10 text-[11px] font-medium text-white">
        {prospectLabel} (Human)
      </div>
    </div>
  );
}

function AgentVideoTile({
  persona,
  orbState,
  humanJoined,
  compact = false,
  dense = false,
}: {
  persona: AgentPersona;
  orbState: OrbState;
  humanJoined: string | null;
  compact?: boolean;
  dense?: boolean;
}) {
  const isSpeaking = orbState === "speaking";
  const isThinking = orbState === "thinking";
  const isAva = persona === "ava";
  const isHuman = persona === "human";
  const badgeLabel = isHuman
    ? `${humanJoined || "Specialist"} (Teammate)`
    : isAva
      ? "Ava (AI Account Exec)"
      : "MetaMate (AI Video Agent)";

  const sizeClass = !compact
    ? "h-full min-h-[240px]"
    : dense
      ? "h-24 sm:h-28 lg:h-[120px] xl:h-[156px] shrink-0"
      : "h-40 sm:h-44 lg:flex-1 lg:min-h-[140px]";

  return (
    <div
      className={`relative rounded-2xl overflow-hidden bg-[#12121C] border transition-all duration-300 ${
        isSpeaking
          ? isAva
            ? "border-teal-400/80 shadow-[0_0_36px_rgba(20,184,166,0.3)]"
            : "border-[#9147FF]/85 shadow-[0_0_36px_rgba(145,71,255,0.32)]"
          : "border-white/[0.1]"
      } ${sizeClass}`}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/images/metamate-specialist.jpg"
        alt={badgeLabel}
        className={`w-full h-full object-cover object-top transition-transform duration-700 ${
          isSpeaking ? "scale-[1.02]" : "scale-100"
        }`}
      />
      <div
        className={`pointer-events-none absolute inset-0 ${
          isAva
            ? "bg-gradient-to-t from-black/60 via-transparent to-teal-500/10"
            : "bg-gradient-to-t from-black/60 via-transparent to-[#9147FF]/10"
        }`}
      />

      {isThinking && (
        <div className="absolute top-3 left-3 px-2.5 py-1 rounded-full bg-black/65 backdrop-blur-md border border-white/15 text-[10px] font-medium text-[#E9C8FF] flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full bg-[#C69AFF] animate-ping" />
          Thinking
        </div>
      )}

      {/* Subtle studio voice activity meter (bottom-right) */}
      <div className="absolute bottom-3 right-3 px-2 py-2 rounded-lg bg-black/55 backdrop-blur-md border border-white/10 flex flex-col items-center gap-1.5">
        <div className="flex items-end gap-0.5 h-5">
          <span
            className={`w-1 rounded-full transition-all duration-150 ${
              isSpeaking ? "h-4 bg-emerald-400 animate-pulse" : "h-1.5 bg-white/30"
            }`}
          />
          <span
            className={`w-1 rounded-full transition-all duration-200 ${
              isSpeaking ? "h-5 bg-emerald-300 animate-pulse" : "h-2 bg-white/30"
            }`}
          />
          <span
            className={`w-1 rounded-full transition-all duration-150 ${
              isSpeaking ? "h-3 bg-emerald-400 animate-pulse" : "h-1 bg-white/30"
            }`}
          />
        </div>
        <Volume2 className={`h-3 w-3 ${isSpeaking ? "text-emerald-300" : "text-white/60"}`} />
      </div>

      <div className="absolute bottom-3 left-3 px-2.5 py-1 rounded-md bg-black/60 backdrop-blur-md border border-white/10 text-[11px] font-medium text-white flex items-center gap-1.5">
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            isHuman ? "bg-emerald-400" : isAva ? "bg-teal-400" : "bg-[#C69AFF]"
          }`}
        />
        {badgeLabel}
      </div>
    </div>
  );
}

const SPEAKER_META: Record<
  string,
  { label?: string; pill: string; border: string }
> = {
  prospect: {
    label: "You",
    pill: "bg-emerald-500/20 border-emerald-400/35 text-emerald-200",
    border: "border-emerald-500/25",
  },
  ava: {
    label: "Ava",
    pill: "bg-teal-500/20 border-teal-400/35 text-teal-200",
    border: "border-teal-500/25",
  },
  team: {
    pill: "bg-sky-500/20 border-sky-400/35 text-sky-200",
    border: "border-sky-500/25",
  },
  interpreter: {
    label: "Interpreter",
    pill: "bg-indigo-500/20 border-indigo-400/40 text-indigo-200",
    border: "border-indigo-400/35",
  },
  metamate: {
    label: "MetaMate",
    pill: "bg-[#9147FF]/25 border-[#9147FF]/45 text-[#E9C8FF]",
    border: "border-[#9147FF]/30",
  },
};

function renderTurnSubBadge(turn: TranscriptTurn, humanJoined: string | null) {
  const showTranslatedFrom = Boolean(turn.source_lang && turn.audience === "prospect");
  const showLangPair = turn.role === "interpreter" && turn.audience === "team" && turn.source_lang;
  if (!showTranslatedFrom && !showLangPair && !turn.tts_unavailable) return null;
  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
      {showTranslatedFrom && (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-500/15 border border-indigo-400/35 text-[10px] font-medium text-indigo-200">
          <Languages className="h-2.5 w-2.5" />
          Translated from {fullLangName(turn.source_lang)} ·{" "}
          {turn.source_speaker || humanJoined || "Teammate"} ({turn.source_role || "Sales"})
        </span>
      )}
      {showLangPair && (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-500/15 border border-indigo-400/35 text-[10px] font-semibold text-indigo-200">
          {formatInterpreterPairBadge(turn.source_lang, turn.lang)}
        </span>
      )}
      {turn.tts_unavailable && (
        <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/35 text-[10px] font-medium text-amber-200">
          beta / captions only
        </span>
      )}
    </div>
  );
}

function getSpeakerMeta(role: string, speaker: string, localRole: "prospect" | "team" = "prospect") {
  const entry = SPEAKER_META[role] ?? SPEAKER_META.metamate;
  // "You" only on the prospect's own screen; a teammate sees the prospect's name.
  const label =
    role === "prospect" && localRole === "team" ? speaker || "Prospect" : entry.label;
  return {
    label: label ?? (speaker || "Specialist"),
    pill: entry.pill,
    border: entry.border,
  };
}

function formatDurationClock(totalSeconds: number): string {
  const clamped = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(clamped / 60);
  const secs = clamped % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function formatCaptionTimestamp(
  turnTs: string | undefined,
  callStartedAt: string | null,
  fallbackElapsed: number
): string {
  const turnMs = turnTs ? Date.parse(turnTs) : NaN;
  const startMs = callStartedAt ? Date.parse(callStartedAt) : NaN;
  if (!Number.isNaN(turnMs) && !Number.isNaN(startMs)) {
    return formatDurationClock((turnMs - startMs) / 1000);
  }
  return formatDurationClock(fallbackElapsed);
}

function RightCornerCaptionsPanel({
  captions,
  interimSpeech,
  callStartedAt,
  elapsedSeconds,
  humanJoined,
  onToggleCaptions,
  localRole = "prospect",
}: {
  captions: TranscriptTurn[];
  interimSpeech: string;
  callStartedAt: string | null;
  elapsedSeconds: number;
  humanJoined: string | null;
  onToggleCaptions: () => void;
  localRole?: "prospect" | "team";
}) {
  const endRef = useRef<HTMLDivElement | null>(null);
  const visibleTurns = captions.slice(-8);
  const lastTurn = visibleTurns[visibleTurns.length - 1];

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [visibleTurns.length, lastTurn?.text, interimSpeech]);

  return (
    <div
      data-testid="live-captions-panel"
      className="flex-1 min-h-[96px] rounded-2xl bg-[#11111B]/95 border border-[#9147FF]/35 shadow-[0_0_24px_rgba(145,71,255,0.14)] flex flex-col overflow-hidden"
    >
      <div className="px-3.5 py-2.5 border-b border-white/[0.07] flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <span className="h-6 w-6 rounded-md bg-white/[0.06] border border-white/10 flex items-center justify-center">
            <Captions className="h-3.5 w-3.5 text-[#C69AFF]" />
          </span>
          <span className="text-xs font-semibold text-white/95 tracking-tight">
            Live Captions
          </span>
        </div>
        <button
          type="button"
          onClick={onToggleCaptions}
          title="Hide Live Captions"
          aria-label="Hide Live Captions"
          className="p-1 rounded-md text-white/45 hover:text-white hover:bg-white/[0.06] transition"
        >
          <MoreHorizontal className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto p-2.5 space-y-2">
        {visibleTurns.length === 0 && !interimSpeech ? (
          <div className="h-full min-h-[68px] rounded-xl bg-[#171724]/70 border border-white/[0.06] p-3 flex items-center justify-center text-center">
            <p className="text-xs text-white/45">Live conversation captions will appear here.</p>
          </div>
        ) : (
          <>
            {visibleTurns.map((turn, idx) => {
              const isLatest = !interimSpeech && idx === visibleTurns.length - 1;
              const style = getSpeakerMeta(turn.role, turn.speaker, localRole);
              const clock = formatCaptionTimestamp(turn.ts, callStartedAt, elapsedSeconds);
              return (
                <div
                  key={`${turn.ts}-${idx}`}
                  className={`rounded-xl border p-3 transition-opacity ${
                    isLatest
                      ? `bg-[#191928] ${style.border} opacity-100`
                      : "bg-[#151522]/75 border-white/[0.06] opacity-65 hover:opacity-100"
                  }`}
                >
                  <div className="flex items-center gap-2 mb-1.5">
                    <span
                      className={`px-2 py-0.5 rounded-md border text-[11px] font-semibold leading-none ${style.pill}`}
                    >
                      {style.label}
                    </span>
                    <span className="text-[11px] font-mono text-white/45">{clock}</span>
                  </div>
                  <p className="text-xs sm:text-[13px] text-white/95 leading-relaxed break-words">
                    {turn.text}
                  </p>
                  {renderTurnSubBadge(turn, humanJoined)}
                </div>
              );
            })}

            {interimSpeech && (
              <div className="rounded-xl bg-[#191928] border border-emerald-500/35 p-3">
                <div className="flex items-center gap-2 mb-1.5">
                  <span className="px-2 py-0.5 rounded-md border border-emerald-400/35 bg-emerald-500/20 text-[11px] font-semibold text-emerald-200 leading-none inline-flex items-center gap-1.5">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    You
                  </span>
                  <span className="text-[11px] font-mono text-emerald-300/75">
                    {formatDurationClock(elapsedSeconds)}
                  </span>
                </div>
                <p className="text-xs sm:text-[13px] text-white/95 leading-relaxed break-words">
                  {interimSpeech}
                </p>
              </div>
            )}
          </>
        )}
        <div ref={endRef} />
      </div>
    </div>
  );
}

function CaptionBar({
  interimSpeech,
  latestCaption,
  humanJoined,
  localRole = "prospect",
}: {
  interimSpeech: string;
  latestCaption: TranscriptTurn | null;
  humanJoined: string | null;
  localRole?: "prospect" | "team";
}) {
  if (!interimSpeech && !latestCaption) return null;
  const isUserTurn = Boolean(interimSpeech) || latestCaption?.role === "prospect";
  const speakerLabel = interimSpeech
    ? "You"
    : latestCaption
      ? getSpeakerMeta(latestCaption.role, latestCaption.speaker, localRole).label
      : "MetaMate";

  return (
    <div className="pointer-events-none absolute bottom-4 left-1/2 -translate-x-1/2 w-[min(90%,640px)] z-10">
      <div className="rounded-xl bg-black/80 border border-white/[0.14] px-4 py-2 backdrop-blur-md shadow-xl text-center max-h-32 overflow-y-auto">
        {interimSpeech ? (
          <p className="text-xs sm:text-sm text-white/95 leading-snug">
            <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-400 mr-1.5 align-middle animate-pulse" />
            <span className="font-semibold text-emerald-300 mr-1.5">{speakerLabel}:</span>
            {interimSpeech}
          </p>
        ) : latestCaption ? (
          <div>
            <p className="text-xs sm:text-sm text-white/95 leading-snug">
              <span
                className={`font-semibold mr-1.5 ${
                  isUserTurn ? "text-emerald-300" : "text-[#C69AFF]"
                }`}
              >
                {speakerLabel}:
              </span>
              {latestCaption.text}
            </p>
            <div className="flex justify-center">
              {renderTurnSubBadge(latestCaption, humanJoined)}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function CallStage({
  mode,
  lkToken,
  lkUrl,
  micOn,
  camOn,
  camStream,
  userSpeaking,
  persona,
  orbState,
  prospectLabel,
  humanJoined,
  localRole = "prospect",
  interpreterMode = false,
  latestInterpreterCaption = null,
  ttsUnavailableLang = null,
  onToggleInterpreter,
  viewMode,
  onLkConnected,
  onParticipants,
  onScreenAvailable,
  onAgentSwitch,
  screenB64,
  lkScreenActive,
  roiCard,
  onCloseRoi,
  showCaptions,
  captions,
  callStartedAt,
  elapsedSeconds,
  onToggleCaptions,
  interactiveControl,
  onToggleInteractiveControl,
  onRemoteClick,
  showTextInput,
  inputText,
  onInputChange,
  interimSpeech,
  sending,
  onSubmitMessage,
}: CallStageProps) {
  const showProductStage = viewMode === "demo" && Boolean(screenB64 && !lkScreenActive);
  const latestCaption = captions.length ? captions[captions.length - 1] : null;
  const screenImgRef = useRef<HTMLImageElement | null>(null);
  const [clickRipple, setClickRipple] = useState<{ leftPct: number; topPct: number; id: number } | null>(
    null
  );

  const handleScreenClick = useCallback(
    (e: MouseEvent<HTMLImageElement>) => {
      if (!interactiveControl || !screenImgRef.current) return;
      const img = screenImgRef.current;
      const rect = img.getBoundingClientRect();
      if (!rect.width || !rect.height) return;

      const natW = img.naturalWidth || 1280;
      const natH = img.naturalHeight || 720;
      const scale = Math.min(rect.width / natW, rect.height / natH);
      const renderW = natW * scale;
      const renderH = natH * scale;
      const offX = (rect.width - renderW) / 2;
      const offY = (rect.height - renderH) / 2;

      const relX = e.clientX - rect.left - offX;
      const relY = e.clientY - rect.top - offY;
      if (relX < 0 || relX > renderW || relY < 0 || relY > renderH) return;

      const targetX = Math.round((relX / renderW) * 1280);
      const targetY = Math.round((relY / renderH) * 720);
      const rippleId = Date.now();
      setClickRipple({
        leftPct: ((e.clientX - rect.left) / rect.width) * 100,
        topPct: ((e.clientY - rect.top) / rect.height) * 100,
        id: rippleId,
      });
      setTimeout(() => {
        setClickRipple((curr) => (curr?.id === rippleId ? null : curr));
      }, 650);
      onRemoteClick(targetX, targetY);
    },
    [interactiveControl, onRemoteClick]
  );

  return (
    <section className="relative flex-1 min-h-0 flex flex-col gap-3">
      {mode === "livekit" && lkToken && lkUrl && (
        <LiveKitRoomBridge
          serverUrl={lkUrl}
          token={lkToken}
          audio={micOn}
          video={camOn}
          onConnected={onLkConnected}
          onParticipants={onParticipants}
          onScreenAvailable={onScreenAvailable}
          onDataEvent={(evt) => {
            if (evt.type === "agent.switched" && evt.data) {
              const d = evt.data as Record<string, unknown>;
              if (d.agent) onAgentSwitch(d.agent as AgentPersona);
            }
          }}
        />
      )}

      {/* Team Interpreter Caption Card (only for team view) */}
      {localRole === "team" &&
        (interpreterMode || latestInterpreterCaption || ttsUnavailableLang) && (
          <div
            data-testid="team-interpreter-card"
            className="rounded-2xl bg-[#11111B]/95 border border-indigo-400/40 px-4 py-3 shadow-[0_0_24px_rgba(99,102,241,0.16)] flex flex-col gap-1.5 shrink-0"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-200">
                  <Languages className="h-3.5 w-3.5 text-indigo-300" />
                  Interpreter
                </span>
                <span className="px-2 py-0.5 rounded-full bg-indigo-500/20 border border-indigo-400/40 text-[11px] font-semibold text-indigo-100">
                  {latestInterpreterCaption
                    ? formatInterpreterPairBadge(
                        latestInterpreterCaption.srcLang,
                        latestInterpreterCaption.tgtLang
                      )
                    : "Live → EN"}
                </span>
                {(ttsUnavailableLang || latestInterpreterCaption?.ttsUnavailable) && (
                  <span className="px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/35 text-[10px] font-medium text-amber-200">
                    beta / captions only
                  </span>
                )}
              </div>
              {onToggleInterpreter && (
                <button
                  type="button"
                  onClick={onToggleInterpreter}
                  className={`px-2.5 py-0.5 rounded-full border text-[10px] font-medium transition ${
                    interpreterMode
                      ? "bg-indigo-500/25 border-indigo-400/50 text-indigo-100"
                      : "bg-white/[0.05] border-white/10 text-zinc-400 hover:text-white"
                  }`}
                >
                  {interpreterMode ? "Interpreter: On" : "Interpreter: Off"}
                </button>
              )}
            </div>
            {latestInterpreterCaption ? (
              <div>
                <p className="text-base sm:text-lg font-semibold text-white leading-snug">
                  {latestInterpreterCaption.translated}
                </p>
                {latestInterpreterCaption.original && (
                  <p className="text-xs text-zinc-400 mt-0.5">
                    {latestInterpreterCaption.original}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-xs text-zinc-400">
                Listening to prospect — live English translation appears here while you reply in English.
              </p>
            )}
          </div>
        )}

      {/* Main Studio Frame */}
      <div className="relative flex-1 min-h-0 rounded-3xl bg-[#0D0D15] border border-white/[0.14] p-3.5 sm:p-4 shadow-[0_24px_80px_rgba(0,0,0,0.65)] overflow-hidden flex flex-col">
        {!showProductStage ? (
          /* State 1: Side-by-Side Face-to-Face Video Call (Human + AI Video Agent) */
          <div className="flex-1 min-h-0 grid grid-cols-1 md:grid-cols-2 gap-3.5 items-stretch">
            <HumanVideoTile
              camOn={camOn}
              camStream={camStream}
              prospectLabel={prospectLabel}
              userSpeaking={userSpeaking}
            />
            <AgentVideoTile persona={persona} orbState={orbState} humanJoined={humanJoined} />
          </div>
        ) : (
          /* State 2: Shared Live Product Walkthrough + Video Call Tiles */
          <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 gap-3.5">
            <div className="lg:col-span-9 relative rounded-2xl overflow-hidden bg-[#090910] border border-white/[0.1] flex items-center justify-center">
              <div className="absolute top-3 left-3 z-20 flex items-center gap-2">
                <button
                  type="button"
                  data-testid="toggle-interactive-control"
                  onClick={onToggleInteractiveControl}
                  title={
                    interactiveControl
                      ? "Hand control back to MetaMate"
                      : "Click directly on the live product yourself"
                  }
                  className={`px-3 py-1.5 rounded-full border backdrop-blur-md text-[11px] font-medium flex items-center gap-1.5 transition shadow-lg ${
                    interactiveControl
                      ? "bg-emerald-500/20 border-emerald-400/55 text-emerald-200 shadow-emerald-500/20"
                      : "bg-[#151524]/85 border-white/15 text-white/85 hover:border-[#9147FF]/60 hover:text-white"
                  }`}
                >
                  <MousePointerClick className="h-3.5 w-3.5" />
                  {interactiveControl ? "Interactive Mode · Click Screen" : "Try It Yourself"}
                </button>
              </div>

              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                ref={screenImgRef}
                src={`data:image/jpeg;base64,${screenB64}`}
                alt="Live shared product walkthrough"
                onClick={handleScreenClick}
                className={`w-full h-full object-contain ${
                  interactiveControl ? "cursor-crosshair" : ""
                }`}
              />

              {clickRipple && (
                <span
                  key={clickRipple.id}
                  style={{ left: `${clickRipple.leftPct}%`, top: `${clickRipple.topPct}%` }}
                  className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 h-8 w-8 rounded-full border-2 border-emerald-400 bg-emerald-400/25 animate-ping z-20"
                />
              )}

              {/* ROI Overlay Card */}
              {roiCard && (
                <div className="absolute top-3.5 right-3.5 w-76 rounded-2xl bg-zinc-950/95 border border-teal-500/40 p-4 shadow-2xl backdrop-blur">
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-[11px] font-semibold text-teal-300 uppercase tracking-wider">
                      Estimated Naira ROI
                    </span>
                    <button
                      type="button"
                      onClick={onCloseRoi}
                      className="text-[11px] text-zinc-400 hover:text-white"
                    >
                      Close
                    </button>
                  </div>
                  <div className="text-xl font-bold text-white">
                    ₦{roiCard.estimated_monthly_value_ngn.toLocaleString()}
                    <span className="text-xs font-normal text-zinc-400"> / mo total impact</span>
                  </div>
                  {roiCard.revenue_leaking_ngn != null && roiCard.revenue_leaking_ngn > 0 && (
                    <div className="mt-1 text-xs font-medium text-amber-300">
                      Revenue leaking recovered: ₦{roiCard.revenue_leaking_ngn.toLocaleString()}/mo
                    </div>
                  )}
                  <div className="text-[11px] text-zinc-300 mt-1.5 space-y-0.5">
                    <div>
                      {roiCard.team_size} reps · {roiCard.total_weekly_hours_saved} hrs/wk recovered
                    </div>
                    <div className="font-semibold text-emerald-300">
                      Net ROI: {roiCard.estimated_net_monthly_ngn >= 0 ? "+" : "-"}₦
                      {Math.abs(roiCard.estimated_net_monthly_ngn).toLocaleString()}/mo
                      {roiCard.payback_days ? ` (~${roiCard.payback_days}d payback)` : ""}
                    </div>
                  </div>
                  <p className="text-[10px] text-zinc-400 mt-2 border-t border-zinc-800 pt-1.5">
                    {roiCard.note}
                  </p>
                </div>
              )}
            </div>

            <div className="lg:col-span-3 flex flex-col gap-2.5 min-h-0">
              <div
                className={`grid grid-cols-2 lg:flex lg:flex-col gap-2.5 ${
                  showCaptions ? "shrink-0" : "lg:flex-1 min-h-0"
                }`}
              >
                <AgentVideoTile
                  persona={persona}
                  orbState={orbState}
                  humanJoined={humanJoined}
                  compact
                  dense={showCaptions}
                />
                <HumanVideoTile
                  camOn={camOn}
                  camStream={camStream}
                  prospectLabel={prospectLabel}
                  userSpeaking={userSpeaking}
                  compact
                  dense={showCaptions}
                />
              </div>

              {showCaptions && (
                <RightCornerCaptionsPanel
                  captions={captions}
                  interimSpeech={interimSpeech}
                  callStartedAt={callStartedAt}
                  elapsedSeconds={elapsedSeconds}
                  humanJoined={humanJoined}
                  onToggleCaptions={onToggleCaptions}
                  localRole={localRole}
                />
              )}
            </div>
          </div>
        )}

        {/* State 1 Two-Speaker Captions (User speaking + Agent replying) */}
        {showCaptions && !showProductStage && (
          <CaptionBar
            interimSpeech={interimSpeech}
            latestCaption={latestCaption}
            humanJoined={humanJoined}
            localRole={localRole}
          />
        )}
      </div>

      {/* Optional Minimal Text Input Popover (toggled from dock) */}
      {(showTextInput || sending) && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onSubmitMessage();
          }}
          className="mx-auto w-full max-w-xl shrink-0 flex items-center gap-2 bg-[#141420]/95 border border-white/[0.14] focus-within:border-[#9147FF]/70 rounded-full px-4 py-1.5 shadow-xl"
        >
          <input
            data-testid="call-chat-input"
            value={inputText}
            onChange={(e) => onInputChange(e.target.value)}
            placeholder="Type a question..."
            className="flex-1 bg-transparent py-1 text-sm text-white placeholder:text-white/40 focus:outline-none"
          />
          <button
            data-testid="call-chat-send"
            type="submit"
            disabled={!inputText.trim() && !sending}
            className="px-4 py-1.5 rounded-full bg-gradient-to-r from-[#9147FF] to-[#C69AFF] text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-40 transition"
          >
            <Send className="h-3 w-3" />
            {sending ? "Stop" : "Send"}
          </button>
        </form>
      )}
    </section>
  );
}
