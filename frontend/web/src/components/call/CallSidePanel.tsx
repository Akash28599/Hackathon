"use client";

import { useEffect, useRef, useState } from "react";
import { MessageSquareText, Users, X } from "lucide-react";
import type { AgentPersona, OrbState } from "@/components/orb/MetaMateOrb";
import type { LiveKitParticipantSummary } from "@/components/call/LiveKitRoomBridge";
import type { TranscriptTurn } from "@/components/call/types";

type SideTab = "transcript" | "people";

interface CallSidePanelProps {
  transcript: TranscriptTurn[];
  interimSpeech: string;
  prospectLabel: string;
  persona: AgentPersona;
  orbState: OrbState;
  humanJoined: string | null;
  userSpeaking: boolean;
  micOn: boolean;
  remotePeers: LiveKitParticipantSummary[];
  onClose: () => void;
}

function speakerFor(turn: TranscriptTurn): { label: string; tone: string } {
  if (turn.role === "prospect") return { label: "You", tone: "text-emerald-300" };
  if (turn.role === "ava") return { label: "Ava", tone: "text-teal-300" };
  if (turn.role === "team") return { label: turn.speaker || "Specialist", tone: "text-amber-300" };
  return { label: "MetaMate", tone: "text-[#C69AFF]" };
}

function formatTs(ts: string): string {
  const d = new Date(ts);
  return Number.isNaN(d.getTime())
    ? ""
    : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

interface PersonRow {
  key: string;
  name: string;
  detail: string;
  initial: string;
  dot: string;
  active: boolean;
}

export function CallSidePanel({
  transcript,
  interimSpeech,
  prospectLabel,
  persona,
  orbState,
  humanJoined,
  userSpeaking,
  micOn,
  remotePeers,
  onClose,
}: CallSidePanelProps) {
  const [tab, setTab] = useState<SideTab>("transcript");
  const scrollRef = useRef<HTMLDivElement | null>(null);

  // Keep the newest line in view as the conversation grows
  useEffect(() => {
    if (tab !== "transcript") return;
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [tab, transcript.length, interimSpeech]);

  const agentName = persona === "ava" ? "Ava" : "MetaMate";
  const people: PersonRow[] = [
    {
      key: "you",
      name: `${prospectLabel} (You)`,
      detail: userSpeaking ? "Speaking" : micOn ? "Mic on" : "Muted",
      initial: prospectLabel.slice(0, 1).toUpperCase() || "Y",
      dot: "bg-emerald-400",
      active: userSpeaking,
    },
    {
      key: "agent",
      name: agentName,
      detail:
        orbState === "speaking"
          ? "Speaking"
          : orbState === "thinking"
            ? "Thinking"
            : persona === "ava"
              ? "AI Account Exec"
              : "AI Video Agent",
      initial: agentName.slice(0, 1),
      dot: persona === "ava" ? "bg-teal-400" : "bg-[#C69AFF]",
      active: orbState === "speaking",
    },
  ];
  if (humanJoined) {
    people.push({
      key: "teammate",
      name: humanJoined,
      detail: "Teammate (Human)",
      initial: humanJoined.slice(0, 1).toUpperCase(),
      dot: "bg-amber-400",
      active: false,
    });
  }
  for (const peer of remotePeers) {
    const peerName = peer.name || peer.identity;
    const isAgent = peer.role === "agent" || peer.identity.startsWith("agent");
    if (isAgent || peerName === humanJoined) continue;
    people.push({
      key: `lk-${peer.identity}`,
      name: peerName,
      detail: peer.role === "team" ? "Teammate (Human)" : peer.role || "Guest",
      initial: peerName.slice(0, 1).toUpperCase(),
      dot: peer.role === "team" ? "bg-amber-400" : "bg-sky-400",
      active: false,
    });
  }

  const tabBtn = (id: SideTab, label: string, Icon: typeof Users, count?: number) => (
    <button
      type="button"
      onClick={() => setTab(id)}
      className={`flex-1 flex items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-medium transition ${
        tab === id ? "bg-white/[0.1] text-white" : "text-white/55 hover:text-white"
      }`}
    >
      <Icon className="h-3.5 w-3.5" />
      {label}
      {count != null && (
        <span className="ml-0.5 rounded-full bg-white/10 px-1.5 text-[10px]">{count}</span>
      )}
    </button>
  );

  return (
    <aside
      data-testid="call-side-panel"
      className="w-full lg:w-80 shrink-0 min-h-0 rounded-3xl bg-[#0D0D15] border border-white/[0.12] p-3 flex flex-col"
    >
      <div className="flex items-center gap-1.5 mb-3 shrink-0">
        <div className="flex-1 flex gap-1 rounded-xl bg-[#13131E] border border-white/[0.06] p-1">
          {tabBtn("transcript", "Transcript", MessageSquareText)}
          {tabBtn("people", "People", Users, people.length)}
        </div>
        <button
          type="button"
          onClick={onClose}
          title="Hide panel"
          className="h-8 w-8 shrink-0 rounded-lg text-white/50 hover:text-white hover:bg-white/[0.06] flex items-center justify-center"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {tab === "transcript" ? (
        <div ref={scrollRef} className="flex-1 min-h-0 overflow-y-auto pr-1 space-y-3">
          {transcript.length === 0 && !interimSpeech && (
            <p className="text-xs text-white/40 text-center mt-8">
              The conversation will appear here.
            </p>
          )}
          {transcript.map((turn, i) => {
            const { label, tone } = speakerFor(turn);
            return (
              <div key={`${turn.ts}-${i}`} className="text-[13px] leading-snug">
                <div className="flex items-baseline gap-2 mb-0.5">
                  <span className={`font-semibold text-xs ${tone}`}>{label}</span>
                  <span className="text-[10px] text-white/35">{formatTs(turn.ts)}</span>
                </div>
                <p className="text-white/90 whitespace-pre-wrap">{turn.text}</p>
              </div>
            );
          })}
          {interimSpeech && (
            <div className="text-[13px] leading-snug">
              <div className="flex items-center gap-1.5 mb-0.5">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                <span className="font-semibold text-xs text-emerald-300">You</span>
              </div>
              <p className="text-white/60 italic">{interimSpeech}</p>
            </div>
          )}
        </div>
      ) : (
        <ul className="flex-1 min-h-0 overflow-y-auto space-y-1.5">
          {people.map((p) => (
            <li
              key={p.key}
              className="flex items-center gap-3 rounded-xl bg-[#13131E] border border-white/[0.06] px-3 py-2"
            >
              <div
                className={`relative h-9 w-9 shrink-0 rounded-full bg-white/[0.08] border flex items-center justify-center text-sm font-semibold ${
                  p.active ? "border-emerald-400/80" : "border-white/10"
                }`}
              >
                {p.initial}
                <span
                  className={`absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-[#13131E] ${p.dot}`}
                />
              </div>
              <div className="min-w-0">
                <div className="text-sm text-white truncate">{p.name}</div>
                <div className="text-[11px] text-white/50">{p.detail}</div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
