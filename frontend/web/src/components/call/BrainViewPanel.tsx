"use client";

import type { RefObject } from "react";
import { Activity, Cpu, ShieldAlert } from "lucide-react";
import { MetaMateOrb, type AgentPersona, type OrbState } from "@/components/orb/MetaMateOrb";
import type { BrainTraceItem } from "@/components/call/types";

interface BrainViewPanelProps {
  orbState: OrbState;
  persona: AgentPersona;
  camOn: boolean;
  videoRef: RefObject<HTMLVideoElement | null>;
  participantRole: "team" | "prospect";
  memberName: string;
  humanJoined: string | null;
  showBrain: boolean;
  providerLabel: string;
  intentScore: number;
  brainTraces: BrainTraceItem[];
}

export function BrainViewPanel({
  orbState,
  persona,
  camOn,
  videoRef,
  participantRole,
  memberName,
  humanJoined,
  showBrain,
  providerLabel,
  intentScore,
  brainTraces,
}: BrainViewPanelProps) {
  return (
    <aside className="lg:col-span-4 flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-3 flex flex-col items-center">
          <MetaMateOrb state={orbState} persona={persona} className="h-28 w-28" />
          <div className="text-xs font-medium text-zinc-200 mt-1">
            {persona === "ava" ? "Ava (AE)" : "MetaMate"}
          </div>
          <div className="text-[10px] text-zinc-400 capitalize">{orbState.replace("_", " ")}</div>
        </div>

        <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-3 flex flex-col items-center justify-center relative overflow-hidden">
          {camOn ? (
            <video
              ref={videoRef}
              autoPlay
              muted
              playsInline
              className="w-full h-28 object-cover rounded-xl"
            />
          ) : (
            <div className="h-20 w-20 rounded-full bg-zinc-800 flex items-center justify-center text-lg font-semibold text-zinc-300">
              {participantRole === "team" ? memberName[0] : "You"}
            </div>
          )}
          <div className="text-xs font-medium text-zinc-200 mt-2">
            {participantRole === "team" ? `${memberName} (Team)` : "Prospect"}
          </div>
          {humanJoined && participantRole !== "team" && (
            <span className="mt-1 text-[10px] px-2 py-0.5 rounded-full bg-teal-500/20 text-teal-300">
              + {humanJoined}
            </span>
          )}
        </div>
      </div>

      {showBrain && (
        <div className="flex-1 rounded-2xl bg-zinc-900 border border-zinc-800 p-4 flex flex-col min-h-[260px]">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
              <Cpu className="h-4 w-4 text-violet-400" />
              Live Brain View
            </div>
            <span className="text-[11px] text-zinc-400">{providerLabel}</span>
          </div>

          <div className="mb-3 rounded-xl bg-zinc-950 border border-zinc-800 p-3">
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-zinc-400 flex items-center gap-1">
                <Activity className="h-3.5 w-3.5 text-teal-400" />
                Buying Intent Gauge
              </span>
              <span className="font-semibold text-white">{intentScore}/100</span>
            </div>
            <div className="h-2 rounded-full bg-zinc-800 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[#A66BFF] to-[#FFF21A] transition-all duration-500"
                style={{ width: `${intentScore}%` }}
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto space-y-2 max-h-60 pr-1">
            {brainTraces.length === 0 ? (
              <p className="text-xs text-zinc-500">
                Tool steps, guardrail blocks, handoffs, and Coach triggers appear here in real time.
              </p>
            ) : (
              brainTraces.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-lg border px-3 py-2 text-xs ${
                    item.kind === "guardrail"
                      ? "bg-rose-500/10 border-rose-500/30 text-rose-200"
                      : item.kind === "handoff"
                        ? "bg-teal-500/10 border-teal-500/30 text-teal-200"
                        : "bg-zinc-950 border-zinc-800 text-zinc-300"
                  }`}
                >
                  <div className="flex items-center justify-between font-medium">
                    <span className="flex items-center gap-1.5">
                      {item.kind === "guardrail" && <ShieldAlert className="h-3.5 w-3.5" />}
                      {item.label}
                    </span>
                    <span className="text-[10px] opacity-60">{item.ts}</span>
                  </div>
                  <div className="text-[11px] opacity-80 mt-0.5">{item.detail}</div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </aside>
  );
}
