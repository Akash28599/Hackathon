"use client";

import {
  Captions,
  Mic,
  MicOff,
  PhoneOff,
  UserPlus,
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
  onRequestHuman: () => void;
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
  onRequestHuman,
  ending,
  onEndCall,
}: CallControlsBarProps) {
  return (
    <footer className="h-16 border-t border-zinc-800/80 px-5 flex items-center justify-between bg-zinc-950">
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onToggleMic}
          className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 border transition ${
            micOn
              ? "bg-violet-600 border-violet-500 text-white"
              : "bg-zinc-900 border-zinc-800 text-zinc-300 hover:bg-zinc-800"
          }`}
        >
          {micOn ? <Mic className="h-4 w-4" /> : <MicOff className="h-4 w-4" />}
          {micOn ? "Listening" : "Mic"}
        </button>

        <button
          type="button"
          onClick={onToggleCam}
          className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 border transition ${
            camOn
              ? "bg-zinc-800 border-zinc-700 text-white"
              : "bg-zinc-900 border-zinc-800 text-zinc-300 hover:bg-zinc-800"
          }`}
        >
          {camOn ? <Video className="h-4 w-4" /> : <VideoOff className="h-4 w-4" />}
          Cam
        </button>

        <button
          type="button"
          onClick={onToggleVoice}
          className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 border transition ${
            voiceOn
              ? "bg-zinc-800 border-zinc-700 text-white"
              : "bg-zinc-900 border-zinc-800 text-zinc-400"
          }`}
        >
          {voiceOn ? (
            <Volume2 className="h-4 w-4 text-[#FFF21A]" />
          ) : (
            <VolumeX className="h-4 w-4" />
          )}
          {voiceOn ? "Agent Voice" : "Muted"}
        </button>

        <button
          type="button"
          onClick={onToggleCaptions}
          className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 border transition ${
            showCaptions
              ? "bg-zinc-800 border-zinc-700 text-white"
              : "bg-zinc-900 border-zinc-800 text-zinc-400"
          }`}
        >
          <Captions className="h-4 w-4" />
          Captions
        </button>
      </div>

      <div className="flex items-center gap-2.5">
        <button
          type="button"
          onClick={onRequestHuman}
          data-testid="talk-to-human-btn"
          className="px-4 py-2 rounded-xl bg-teal-600/20 hover:bg-teal-600/30 border border-teal-500/40 text-teal-200 text-xs font-semibold flex items-center gap-1.5"
        >
          <UserPlus className="h-4 w-4" />
          Talk to a human
        </button>

        <button
          type="button"
          disabled={ending}
          onClick={onEndCall}
          data-testid="end-call-btn"
          className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
        >
          <PhoneOff className="h-4 w-4" />
          {ending ? "Generating report..." : "End call"}
        </button>
      </div>
    </footer>
  );
}
