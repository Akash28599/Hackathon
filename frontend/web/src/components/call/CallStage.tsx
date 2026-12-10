"use client";

import { Send, Sparkles } from "lucide-react";
import {
  LiveKitRoomBridge,
  type LiveKitParticipantSummary,
} from "@/components/call/LiveKitRoomBridge";
import type { AgentPersona } from "@/components/orb/MetaMateOrb";
import type { RoiOverlay, TranscriptTurn } from "@/components/call/types";

const QUICK_PROMPTS = [
  "Show me Leads",
  "Add a new lead",
  "Open Deals pipeline",
  "Show pricing",
  "Calculate ROI for 14 reps",
];

interface CallStageProps {
  mode: "mock" | "livekit";
  lkToken: string;
  lkUrl: string;
  micOn: boolean;
  camOn: boolean;
  onLkConnected: () => void;
  onParticipants: (peers: LiveKitParticipantSummary[]) => void;
  onScreenAvailable: (available: boolean) => void;
  onAgentSwitch: (persona: AgentPersona) => void;
  screenB64: string | null;
  lkScreenActive: boolean;
  currentPage: string;
  onQuickPrompt: (prompt: string) => void;
  roiCard: RoiOverlay | null;
  onCloseRoi: () => void;
  showCaptions: boolean;
  latestCaption: TranscriptTurn | null;
  activeLangLabel: string;
  activeLangShort: string;
  inputText: string;
  onInputChange: (val: string) => void;
  interimSpeech: string;
  sending: boolean;
  onSubmitMessage: () => void;
}

export function CallStage({
  mode,
  lkToken,
  lkUrl,
  micOn,
  camOn,
  onLkConnected,
  onParticipants,
  onScreenAvailable,
  onAgentSwitch,
  screenB64,
  lkScreenActive,
  currentPage,
  onQuickPrompt,
  roiCard,
  onCloseRoi,
  showCaptions,
  latestCaption,
  activeLangLabel,
  activeLangShort,
  inputText,
  onInputChange,
  interimSpeech,
  sending,
  onSubmitMessage,
}: CallStageProps) {
  return (
    <section className="lg:col-span-8 flex flex-col gap-3 min-h-[420px]">
      <div className="relative flex-1 rounded-2xl bg-zinc-900 border border-zinc-800 overflow-hidden flex items-center justify-center">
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
        {screenB64 && !lkScreenActive ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={`data:image/jpeg;base64,${screenB64}`}
            alt="Live shared Orbit CRM product screen"
            className="w-full h-full object-contain bg-slate-950"
          />
        ) : (
          <div className="text-center p-8 space-y-3 max-w-md">
            <Sparkles className="h-8 w-8 text-violet-400 mx-auto animate-pulse" />
            <div className="text-sm font-medium text-zinc-200">
              Live Product Browser Ready ({currentPage})
            </div>
            <p className="text-xs text-zinc-400">
              Ask MetaMate to &ldquo;show leads&rdquo;, &ldquo;add a new lead&rdquo;,
              &ldquo;open deals pipeline&rdquo;, or &ldquo;show revenue reports&rdquo; to drive
              Orbit CRM live on screen.
            </p>
            <div className="flex flex-wrap justify-center gap-2 pt-2">
              {QUICK_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onQuickPrompt(prompt)}
                  className="text-xs px-3 py-1.5 rounded-full bg-zinc-800 hover:bg-violet-600/30 border border-zinc-700 text-zinc-200 transition"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* ROI Overlay Card */}
        {roiCard && (
          <div className="absolute top-4 right-4 w-72 rounded-2xl bg-zinc-950/95 border border-teal-500/40 p-4 shadow-2xl backdrop-blur">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-teal-300 uppercase tracking-wider">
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
            <div className="text-2xl font-bold text-white">
              ₦{roiCard.estimated_monthly_value_ngn.toLocaleString()}
              <span className="text-xs font-normal text-zinc-400"> / mo value</span>
            </div>
            <div className="text-xs text-zinc-300 mt-2 space-y-1">
              <div>Team size: {roiCard.team_size} reps</div>
              <div>Time recovered: {roiCard.total_weekly_hours_saved} hrs/week</div>
              <div>Growth plan est.: ₦{roiCard.estimated_plan_cost_ngn.toLocaleString()}/mo</div>
            </div>
            <p className="text-[10px] text-zinc-400 mt-2 border-t border-zinc-800 pt-2">
              {roiCard.note}
            </p>
          </div>
        )}

        {/* Live captions bar */}
        {showCaptions && latestCaption && (
          <div className="absolute bottom-4 left-4 right-4 rounded-xl bg-zinc-950/88 border border-zinc-800 px-4 py-3 backdrop-blur-md">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-[11px] font-semibold text-violet-300">
                {latestCaption.speaker}
              </span>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-300">
                {activeLangShort}
              </span>
            </div>
            <p className="text-sm text-zinc-100 leading-snug">{latestCaption.text}</p>
          </div>
        )}
      </div>

      {/* Quick prompts + message input (mock STT / fallback chat) */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmitMessage();
        }}
        className="flex items-center gap-2 bg-zinc-900 border border-zinc-800 rounded-xl p-2"
      >
        <input
          data-testid="call-chat-input"
          value={inputText}
          onChange={(e) => onInputChange(e.target.value)}
          placeholder={
            interimSpeech
              ? `Hearing: "${interimSpeech}"...`
              : `Speak or type in ${activeLangLabel}... (e.g. "Show me leads", "Go to reports", "Show pricing")`
          }
          className="flex-1 bg-transparent px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:outline-none"
        />
        {interimSpeech && (
          <span className="hidden sm:inline-block text-[11px] px-2 py-1 rounded bg-[#A66BFF]/20 text-[#A66BFF] truncate max-w-[200px]">
            Listening: &ldquo;{interimSpeech}&rdquo;
          </span>
        )}
        <button
          data-testid="call-chat-send"
          type="submit"
          className="rounded-lg bg-[#FFF21A] hover:bg-[#f2e400] px-4 py-2 text-xs font-bold text-[#171717] flex items-center gap-1.5"
        >
          <Send className="h-3.5 w-3.5" />
          {sending ? "Interrupt / Send" : "Send"}
        </button>
      </form>
    </section>
  );
}
