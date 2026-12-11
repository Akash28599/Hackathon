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
      <div className="rounded-full bg-white/95 border border-[#E9D5FF] px-3 py-1.5 flex items-center gap-1.5 sm:gap-2 shadow-[0_12px_36px_rgba(23,22,56,0.12)] backdrop-blur-xl">
        <button
          type="button"
          onClick={onToggleMic}
          title={micOn ? "Mute Mic" : "Start Mic"}
          className={`px-3 py-2 rounded-full text-xs font-semibold flex items-center gap-1.5 transition ${
            micOn
              ? "bg-[#702CF5] hover:bg-[#5E22D4] text-white shadow-md shadow-[#702CF5]/25"
              : "bg-[#F8F5FF] text-[#171638] hover:bg-[#E9D5FF]/60"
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
              ? "bg-[#702CF5] text-white"
              : "bg-[#F8F5FF] text-[#171638] hover:bg-[#E9D5FF]/60"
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
              ? "bg-[#E9D5FF]/60 text-[#702CF5] hover:bg-[#E9D5FF]"
              : "bg-[#F8F5FF] text-[#525072] hover:text-[#171638]"
          }`}
        >
          {voiceOn ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
        </button>

        {hasScreen && (
          <button
            type="button"
            onClick={onToggleViewMode}
            title={viewMode === "demo" ? "Switch to 2-Tile Video" : "Show Product Screen"}
            className={`px-2.5 py-2 rounded-full text-xs font-semibold flex items-center gap-1 transition ${
              viewMode === "demo"
                ? "bg-[#E9D5FF]/70 border border-[#702CF5]/35 text-[#702CF5]"
                : "bg-[#F8F5FF] text-[#171638] hover:bg-[#E9D5FF]/60"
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
              ? "bg-[#E9D5FF]/75 text-[#702CF5]"
              : "bg-[#F8F5FF] text-[#525072] hover:text-[#171638]"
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
              ? "bg-[#702CF5] text-white"
              : "bg-[#F8F5FF] text-[#171638] hover:bg-[#E9D5FF]/60"
          }`}
        >
          <MessageSquare className="h-4 w-4" />
        </button>

        <div className="relative">
          {humanMenuOpen && (
            <div className="absolute bottom-12 right-0 w-44 rounded-xl bg-white border border-[#E9D5FF] p-1.5 shadow-2xl z-30">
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
                  className="w-full text-left px-3 py-1.5 rounded-lg text-xs font-medium text-[#171638] hover:bg-[#E9D5FF]/55 hover:text-[#702CF5] transition"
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
            className="px-3 py-2 rounded-full bg-[#FFD21F]/40 hover:bg-[#FFD21F]/65 border border-[#FFD21F] text-[#171638] text-xs font-bold flex items-center gap-1.5 transition"
          >
            <UserPlus className="h-3.5 w-3.5" />
            <span className="hidden md:inline">Human</span>
            <ChevronUp className="h-3 w-3 opacity-80" />
          </button>
        </div>

        <button
          type="button"
          disabled={ending}
          onClick={onEndCall}
          data-testid="end-call-btn"
          className="px-4 py-2 rounded-full bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50 transition shadow-md shadow-rose-600/20"
        >
          <PhoneOff className="h-3.5 w-3.5" />
          <span>{ending ? "Ending..." : "End Call"}</span>
        </button>
      </div>
    </footer>
  );
}
