"use client";

import { Brain, Globe, Volume2 } from "lucide-react";
import type { AgentPersona } from "@/components/orb/MetaMateOrb";
import { LANGUAGES } from "@/lib/api";

interface CallHeaderProps {
  persona: AgentPersona;
  humanJoined: string | null;
  mode: "mock" | "livekit";
  lkConnected: boolean;
  remotePeersCount: number;
  currentPage: string;
  audioBlocked: boolean;
  voiceOn: boolean;
  onEnableAudio: () => void;
  lastLatencyMs: number | null;
  language: string;
  onSwitchLanguage: (code: string) => void;
  showBrain: boolean;
  onToggleBrain: () => void;
}

export function CallHeader({
  persona,
  humanJoined,
  mode,
  lkConnected,
  remotePeersCount,
  currentPage,
  audioBlocked,
  voiceOn,
  onEnableAudio,
  lastLatencyMs,
  language,
  onSwitchLanguage,
  showBrain,
  onToggleBrain,
}: CallHeaderProps) {
  return (
    <header className="h-14 border-b border-white/10 px-5 flex items-center justify-between bg-[#171717]/95 backdrop-blur">
      <div className="flex items-center gap-3">
        <span
          className={`h-2.5 w-2.5 rounded-full ${
            persona === "ava" ? "bg-teal-400" : "bg-violet-400"
          } animate-pulse`}
        />
        <span className="font-semibold text-sm text-white">
          {persona === "ava"
            ? "Ava · Account Executive"
            : persona === "human"
              ? `${humanJoined || "Specialist"} · Human Team`
              : "MetaMate · AI Demo Lead"}
        </span>
        <span className="text-xs px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-300 border border-zinc-700">
          {mode === "livekit"
            ? lkConnected
              ? `LiveKit Connected (${remotePeersCount + 1})`
              : "LiveKit Connecting..."
            : "Interactive Live Bridge"}
        </span>
        <span className="hidden md:inline-block text-xs text-zinc-400">
          Screen: <code className="text-zinc-200">{currentPage}</code>
        </span>
      </div>

      <div className="flex items-center gap-2.5">
        {audioBlocked && voiceOn && (
          <button
            type="button"
            onClick={onEnableAudio}
            className="px-3 py-1.5 rounded-lg bg-[#FFF21A] hover:bg-[#f2e400] text-[#171717] text-xs font-bold flex items-center gap-1.5 animate-pulse"
          >
            <Volume2 className="h-3.5 w-3.5" />
            Enable Agent Voice
          </button>
        )}
        {lastLatencyMs !== null && (
          <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-300">
            {Math.round(lastLatencyMs)} ms
          </span>
        )}
        <div className="flex items-center gap-1.5 bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1">
          <Globe className="h-3.5 w-3.5 text-violet-400" />
          <select
            value={language}
            onChange={(e) => onSwitchLanguage(e.target.value)}
            aria-label="Select demo language"
            className="bg-transparent text-xs text-zinc-200 focus:outline-none"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code} className="bg-zinc-900">
                {l.label}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={onToggleBrain}
          className={`px-3 py-1.5 rounded-lg text-xs font-medium border flex items-center gap-1.5 transition ${
            showBrain
              ? "bg-violet-600/20 border-violet-500 text-violet-200"
              : "bg-zinc-900 border-zinc-800 text-zinc-400"
          }`}
        >
          <Brain className="h-3.5 w-3.5" />
          Brain View
        </button>
      </div>
    </header>
  );
}
