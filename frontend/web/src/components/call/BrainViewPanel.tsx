"use client";

import { Activity, Cpu, Languages, ShieldAlert } from "lucide-react";
import { MetaMateOrb, type AgentPersona, type OrbState } from "@/components/orb/MetaMateOrb";
import type { BrainTraceItem } from "@/components/call/types";

interface BrainViewPanelProps {
  orbState: OrbState;
  persona: AgentPersona;
  showBrain: boolean;
  providerLabel: string;
  intentScore: number;
  brainTraces: BrainTraceItem[];
}

export function BrainViewPanel({
  orbState,
  persona,
  showBrain,
  providerLabel,
  intentScore,
  brainTraces,
}: BrainViewPanelProps) {
  if (!showBrain) return null;

  return (
    <aside className="w-full lg:w-80 shrink-0 flex flex-col gap-3 min-h-0">
      <div className="flex-1 min-h-0 rounded-3xl bg-[#0D0D15] border border-white/[0.12] p-4 flex flex-col">
        <div className="flex items-center justify-between mb-3 shrink-0">
          <div className="flex items-center gap-2 text-xs font-semibold text-white">
            <Cpu className="h-4 w-4 text-[#C69AFF]" />
            AI Telemetry
          </div>
          <span className="text-[10px] text-[#A5A2B5] truncate max-w-[140px]">
            {providerLabel}
          </span>
        </div>

        <div className="mb-3 flex items-center gap-3 rounded-2xl bg-[#13131E] border border-white/[0.06] p-2.5 shrink-0">
          <MetaMateOrb state={orbState} persona={persona} className="h-14 w-14 shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="flex justify-between text-xs mb-1">
              <span className="text-[#A5A2B5] flex items-center gap-1">
                <Activity className="h-3 w-3 text-[#C69AFF]" />
                Intent
              </span>
              <span className="font-semibold text-white">{intentScore}/100</span>
            </div>
            <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[#9147FF] to-[#E9C8FF] transition-all duration-500"
                style={{ width: `${intentScore}%` }}
              />
            </div>
          </div>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-1">
          {brainTraces.length === 0 ? (
            <p className="text-xs text-zinc-500">
              AI planning steps, guardrails, and handoff events appear here when active.
            </p>
          ) : (
            brainTraces.map((item) => (
              <div
                key={item.id}
                className={`rounded-xl border px-3 py-2 text-xs ${
                  item.kind === "guardrail"
                    ? "bg-rose-500/10 border-rose-500/30 text-rose-200"
                    : item.kind === "handoff"
                      ? "bg-teal-500/10 border-teal-500/30 text-teal-200"
                      : item.kind === "interpreter"
                        ? "bg-indigo-500/10 border-indigo-400/35 text-indigo-200"
                        : "bg-[#171722] border-white/[0.08] text-[#E9C8FF]"
                }`}
              >
                <div className="flex items-center justify-between font-medium">
                  <span className="flex items-center gap-1.5">
                    {item.kind === "guardrail" && <ShieldAlert className="h-3.5 w-3.5" />}
                    {item.kind === "interpreter" && <Languages className="h-3.5 w-3.5 text-indigo-300" />}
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
    </aside>
  );
}
