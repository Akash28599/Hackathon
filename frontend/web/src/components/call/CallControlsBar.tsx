"use client";

import { useState } from "react";
import {
  Captions,
  ChevronUp,
  MessageSquare,
  Mic,
  MicOff,
  Monitor,
  PhoneOff,
  UserPlus,
  Users,
  Video,
  VideoOff,
  Volume2,
  VolumeX,
} from "lucide-react";

interface CallControlsBarProps {
  micOn: boolean;
  onToggleMic: () => void;
  camOn: boolean;
  onToggleCam: () => void;
  voiceOn: boolean;
  onToggleVoice: () => void;
  showCaptions: boolean;
  onToggleCaptions: () => void;
  viewMode: "video" | "demo";
  hasScreen: boolean;
  onToggleViewMode: () => void;
  showTextInput: boolean;
  onToggleTextInput: () => void;
  onRequestHuman: (role?: string) => void;
  ending: boolean;
  onEndCall: () => void;
}

export function CallControlsBar({
  micOn,
  onToggleMic,
  camOn,
  onToggleCam,
  voiceOn,
  onToggleVoice,
  showCaptions,
  onToggleCaptions,
  viewMode,
  hasScreen,
  onToggleViewMode,
  showTextInput,
  onToggleTextInput,
  onRequestHuman,
  ending,
  onEndCall,
}: CallControlsBarProps) {
  const [humanMenuOpen, setHumanMenuOpen] = useState(false);

  return (
    <footer className="h-14 shrink-0 px-4 flex items-center justify-center bg-transparent">
      <div className="rounded-full bg-[#151520]/95 border border-white/[0.14] px-3 py-1.5 flex items-center gap-1.5 sm:gap-2 shadow-[0_14px_40px_rgba(0,0,0,0.65)] backdrop-blur-xl">
        <button
          type="button"
          onClick={onToggleMic}
          title={micOn ? "Mute Mic" : "Start Mic"}
          className={`px-3 py-2 rounded-full text-xs font-medium flex items-center gap-1.5 transition ${
            micOn
              ? "bg-gradient-to-r from-[#9147FF] to-[#C69AFF] text-white shadow-md shadow-[#9147FF]/30"
              : "bg-white/[0.06] text-white/75 hover:bg-white/[0.12] hover:text-white"
          }`}
        >
          {micOn ? <Mic className="h-4 w-4" /> : <MicOff className="h-4 w-4" />}
          <span className="hidden sm:inline">{micOn ? "Mic On" : "Mic"}</span>
        </button>

        <button
          type="button"
          onClick={onToggleCam}
          title={camOn ? "Turn Camera Off" : "Turn Camera On"}
          className={`p-2 rounded-full transition ${
            camOn
              ? "bg-white/[0.18] text-white"
              : "bg-white/[0.06] text-white/70 hover:bg-white/[0.12] hover:text-white"
          }`}
        >
          {camOn ? <Video className="h-4 w-4" /> : <VideoOff className="h-4 w-4" />}
        </button>

        <button
          type="button"
          onClick={onToggleVoice}
          title={voiceOn ? "Mute AI Voice" : "Unmute AI Voice"}
          className={`p-2 rounded-full transition ${
            voiceOn
              ? "bg-white/[0.08] text-[#C69AFF] hover:bg-white/[0.14]"
              : "bg-white/[0.04] text-white/45 hover:text-white"
          }`}
        >
          {voiceOn ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
        </button>

        {hasScreen && (
          <button
            type="button"
            onClick={onToggleViewMode}
            title={viewMode === "demo" ? "Switch to 2-Tile Video" : "Show Product Screen"}
            className={`px-2.5 py-2 rounded-full text-xs font-medium flex items-center gap-1 transition ${
              viewMode === "demo"
                ? "bg-[#9147FF]/25 border border-[#9147FF]/50 text-[#E9C8FF]"
                : "bg-white/[0.06] text-white/75 hover:bg-white/[0.12] hover:text-white"
            }`}
          >
            {viewMode === "demo" ? (
              <>
                <Users className="h-3.5 w-3.5" />
                <span className="hidden md:inline">Video View</span>
              </>
            ) : (
              <>
                <Monitor className="h-3.5 w-3.5" />
                <span className="hidden md:inline">Product View</span>
              </>
            )}
          </button>
        )}

        <button
          type="button"
          onClick={onToggleCaptions}
          title={showCaptions ? "Hide Live Captions" : "Show Live Captions"}
          aria-pressed={showCaptions}
          className={`p-2 rounded-full transition ${
            showCaptions
              ? "bg-white/[0.16] text-white"
              : "bg-white/[0.06] text-white/60 hover:text-white"
          }`}
        >
          <Captions className="h-4 w-4" />
        </button>

        <button
          type="button"
          onClick={onToggleTextInput}
          title="Type a Message"
          className={`p-2 rounded-full transition ${
            showTextInput
              ? "bg-[#9147FF]/30 text-white"
              : "bg-white/[0.06] text-white/70 hover:bg-white/[0.12] hover:text-white"
          }`}
        >
          <MessageSquare className="h-4 w-4" />
        </button>

        <div className="relative">
          {humanMenuOpen && (
            <div className="absolute bottom-12 right-0 w-44 rounded-xl bg-[#151522] border border-white/[0.16] p-1.5 shadow-2xl z-30">
              {[
                { role: "sales", label: "Sales Team" },
                { role: "marketing", label: "Marketing Team" },
                { role: "ba", label: "BA / Solutions" },
              ].map((opt) => (
                <button
                  key={opt.role}
                  type="button"
                  onClick={() => {
                    setHumanMenuOpen(false);
                    onRequestHuman(opt.role);
                  }}
                  className="w-full text-left px-3 py-1.5 rounded-lg text-xs text-zinc-200 hover:bg-teal-500/20 hover:text-teal-200 transition"
                >
                  Check {opt.label}
                </button>
              ))}
            </div>
          )}
          <button
            type="button"
            onClick={() => setHumanMenuOpen((v) => !v)}
            data-testid="talk-to-human-btn"
            title="Check Team Calendar & Call Human Specialist"
            className="px-3 py-2 rounded-full bg-teal-500/15 hover:bg-teal-500/25 border border-teal-500/40 text-teal-200 text-xs font-medium flex items-center gap-1.5 transition"
          >
            <UserPlus className="h-3.5 w-3.5" />
            <span className="hidden md:inline">Human</span>
            <ChevronUp className="h-3 w-3 opacity-70" />
          </button>
        </div>

        <button
          type="button"
          disabled={ending}
          onClick={onEndCall}
          data-testid="end-call-btn"
          className="px-4 py-2 rounded-full bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50 transition shadow-lg shadow-rose-600/25"
        >
          <PhoneOff className="h-3.5 w-3.5" />
          <span>{ending ? "Ending..." : "End Call"}</span>
        </button>
      </div>
    </footer>
  );
}
