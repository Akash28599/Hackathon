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
    <header className="h-12 shrink-0 px-5 flex items-center justify-between bg-transparent">
      <div className="flex items-center gap-2.5">
        <span
          className={`h-2 w-2 rounded-full ${
            persona === "ava"
              ? "bg-teal-400"
              : persona === "human"
                ? "bg-emerald-400"
                : "bg-[#9147FF]"
          } animate-pulse`}
        />
        <span className="font-medium text-xs sm:text-sm text-white/90 tracking-tight">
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
            className="px-3 py-1 rounded-full bg-gradient-to-r from-[#9147FF] to-[#C69AFF] text-white text-xs font-semibold flex items-center gap-1.5 shadow-lg shadow-[#9147FF]/30 animate-pulse"
          >
            <Volume2 className="h-3.5 w-3.5" />
            Enable Audio
          </button>
        )}

        <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-[11px] font-mono text-white/75">
          <span className="h-1.5 w-1.5 rounded-full bg-rose-500 animate-pulse" />
          <span>REC {formatTimer(elapsedSeconds)}</span>
        </div>

        <div className="flex items-center gap-1.5 bg-white/[0.04] border border-white/[0.08] rounded-full px-2.5 py-1">
          <Globe className="h-3 w-3 text-[#C69AFF]" />
          <select
            value={language}
            onChange={(e) => onSwitchLanguage(e.target.value)}
            aria-label="Select demo language"
            className="bg-transparent text-[11px] text-white/90 focus:outline-none"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code} className="bg-[#11111B]">
                {l.label}
              </option>
            ))}
          </select>
        </div>

        {onSwitchVoice && (
          <div className="hidden md:flex items-center gap-1.5 bg-white/[0.04] border border-white/[0.08] rounded-full px-2.5 py-1">
            <Volume2 className="h-3 w-3 text-[#C69AFF]" />
            <select
              value={voiceGender}
              onChange={(e) => onSwitchVoice(e.target.value === "male" ? "male" : "female")}
              aria-label="Select AI voice gender"
              data-testid="call-voice-select"
              className="bg-transparent text-[11px] text-white/90 focus:outline-none"
            >
              <option value="female" className="bg-[#11111B]">
                Female Voice
              </option>
              <option value="male" className="bg-[#11111B]">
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
            className={`px-2.5 py-1 rounded-full border text-[11px] font-medium flex items-center gap-1.5 transition ${
              interpreterMode
                ? "bg-indigo-500/25 border-indigo-400/55 text-indigo-100"
                : "bg-white/[0.04] border-white/[0.08] text-white/65 hover:text-white"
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
              ? "bg-[#9147FF]/25 border-[#9147FF]/60 text-[#E9C8FF]"
              : "bg-white/[0.04] border-white/[0.08] text-white/55 hover:text-white"
          }`}
        >
          <Brain className="h-3.5 w-3.5" />
        </button>
      </div>
    </header>
  );
}
