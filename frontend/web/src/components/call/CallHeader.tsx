"use client";

import { Brain, Globe, Languages, Volume2 } from "lucide-react";
import type { AgentPersona } from "@/components/orb/MetaMateOrb";
import { LANGUAGES } from "@/lib/api";

interface CallHeaderProps {
  persona: AgentPersona;
  participantRole?: "prospect" | "team";
  humanJoined: string | null;
  elapsedSeconds: number;
  audioBlocked: boolean;
  voiceOn: boolean;
  onEnableAudio: () => void;
  language: string;
  onSwitchLanguage: (code: string) => void;
  voiceGender?: "female" | "male";
  onSwitchVoice?: (gender: "female" | "male") => void;
  interpreterMode?: boolean;
  onToggleInterpreter?: () => void;
  showBrain: boolean;
  onToggleBrain: () => void;
}

function formatTimer(sec: number): string {
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export function CallHeader({
  persona,
  participantRole = "prospect",
  humanJoined,
  elapsedSeconds,
  audioBlocked,
  voiceOn,
  onEnableAudio,
  language,
  onSwitchLanguage,
  voiceGender = "female",
  onSwitchVoice,
  interpreterMode = false,
  onToggleInterpreter,
  showBrain,
  onToggleBrain,
}: CallHeaderProps) {
  return (
    <header className="h-12 shrink-0 px-5 flex items-center justify-between bg-white/80 backdrop-blur-md border-b border-[#171638]/[0.07]">
      <div className="flex items-center gap-2.5">
        <span
          className={`h-2.5 w-2.5 rounded-full ${
            persona === "ava"
              ? "bg-teal-500"
              : persona === "human"
                ? "bg-emerald-500"
                : "bg-[#702CF5]"
          } animate-pulse`}
        />
        <span className="font-bold text-xs sm:text-sm text-[#171638] tracking-tight">
          {persona === "ava"
            ? "Ava · AI Account Executive"
            : persona === "human"
              ? `${humanJoined || "Specialist"} · Human Teammate`
              : "MetaMate · AI Video Agent"}
        </span>
      </div>

      <div className="flex items-center gap-2">
        {audioBlocked && voiceOn && (
          <button
            type="button"
            onClick={onEnableAudio}
            className="px-3 py-1 rounded-full bg-[#702CF5] hover:bg-[#5E22D4] text-white text-xs font-semibold flex items-center gap-1.5 shadow-md shadow-[#702CF5]/25 animate-pulse"
          >
            <Volume2 className="h-3.5 w-3.5" />
            Enable Audio
          </button>
        )}

        <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#FFFEFA] border border-[#171638]/12 text-[11px] font-mono font-semibold text-[#171638]">
          <span className="h-1.5 w-1.5 rounded-full bg-rose-500 animate-pulse" />
          <span>REC {formatTimer(elapsedSeconds)}</span>
        </div>

        <div className="flex items-center gap-1.5 bg-[#FFFEFA] border border-[#E9D5FF] rounded-full px-2.5 py-1">
          <Globe className="h-3 w-3 text-[#702CF5]" />
          <select
            value={language}
            onChange={(e) => onSwitchLanguage(e.target.value)}
            aria-label="Select demo language"
            className="bg-transparent text-[11px] font-medium text-[#171638] focus:outline-none"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code} className="bg-white text-[#171638]">
                {l.label}
              </option>
            ))}
          </select>
        </div>

        {onSwitchVoice && (
          <div className="hidden md:flex items-center gap-1.5 bg-[#FFFEFA] border border-[#E9D5FF] rounded-full px-2.5 py-1">
            <Volume2 className="h-3 w-3 text-[#702CF5]" />
            <select
              value={voiceGender}
              onChange={(e) => onSwitchVoice(e.target.value === "male" ? "male" : "female")}
              aria-label="Select AI voice gender"
              data-testid="call-voice-select"
              className="bg-transparent text-[11px] font-medium text-[#171638] focus:outline-none"
            >
              <option value="female" className="bg-white text-[#171638]">
                Female Voice
              </option>
              <option value="male" className="bg-white text-[#171638]">
                Male Voice
              </option>
            </select>
          </div>
        )}

        {participantRole === "team" && onToggleInterpreter && (
          <button
            type="button"
            data-testid="interpreter-toggle"
            onClick={onToggleInterpreter}
            title="Toggle live two-way interpreter"
            className={`px-2.5 py-1 rounded-full border text-[11px] font-semibold flex items-center gap-1.5 transition ${
              interpreterMode
                ? "bg-[#702CF5] border-[#702CF5] text-white"
                : "bg-white border-[#171638]/12 text-[#525072] hover:text-[#171638]"
            }`}
          >
            <Languages className="h-3 w-3" />
            <span>{interpreterMode ? "Interpreter On" : "Interpreter Off"}</span>
          </button>
        )}

        <button
          type="button"
          onClick={onToggleBrain}
          title="Toggle AI Brain Telemetry"
          className={`p-1.5 rounded-full border transition ${
            showBrain
              ? "bg-[#702CF5] border-[#702CF5] text-white shadow-xs"
              : "bg-white border-[#171638]/12 text-[#525072] hover:text-[#171638] hover:border-[#702CF5]/40"
          }`}
        >
          <Brain className="h-3.5 w-3.5" />
        </button>
      </div>
    </header>
  );
}
