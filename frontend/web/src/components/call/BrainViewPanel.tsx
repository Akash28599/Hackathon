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
      <div className="flex-1 min-h-0 rounded-3xl bg-white border border-[#E9D5FF] p-4 shadow-sm flex flex-col">
        <div className="flex items-center justify-between mb-3 shrink-0">
          <div className="flex items-center gap-2 text-xs font-bold text-[#171638]">
            <Cpu className="h-4 w-4 text-[#702CF5]" />
            AI Telemetry
          </div>
          <span className="text-[10px] font-medium text-[#525072] truncate max-w-[140px]">
            {providerLabel}
          </span>
        </div>

        <div className="mb-3 flex items-center gap-3 rounded-2xl bg-[#FFFEFA] border border-[#E9D5FF] p-2.5 shrink-0">
          <MetaMateOrb state={orbState} persona={persona} className="h-14 w-14 shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="flex justify-between text-xs mb-1">
              <span className="text-[#525072] font-medium flex items-center gap-1">
                <Activity className="h-3 w-3 text-[#702CF5]" />
                Intent
              </span>
              <span className="font-bold text-[#171638]">{intentScore}/100</span>
            </div>
            <div className="h-1.5 rounded-full bg-[#E9D5FF]/60 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[#702CF5] to-[#FFD21F] transition-all duration-500"
                style={{ width: `${intentScore}%` }}
              />
            </div>
          </div>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-1">
          {brainTraces.length === 0 ? (
            <p className="text-xs text-[#525072]">
              AI planning steps, guardrails, and handoff events appear here when active.
            </p>
          ) : (
            brainTraces.map((item) => (
              <div
                key={item.id}
                className={`rounded-xl border px-3 py-2 text-xs ${
                  item.kind === "guardrail"
                    ? "bg-rose-50 border-rose-200 text-rose-800"
                    : item.kind === "handoff"
                      ? "bg-[#FFFBEB] border-[#FFD21F] text-[#171638]"
                      : item.kind === "interpreter"
                        ? "bg-[#F8F5FF] border-[#702CF5]/30 text-[#171638]"
                        : "bg-[#FFFEFA] border-[#E9D5FF] text-[#171638]"
                }`}
              >
                <div className="flex items-center justify-between font-semibold">
                  <span className="flex items-center gap-1.5">
                    {item.kind === "guardrail" && <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />}
                    {item.kind === "interpreter" && <Languages className="h-3.5 w-3.5 text-[#702CF5]" />}
                    {item.label}
                  </span>
                  <span className="text-[10px] text-[#525072]">{item.ts}</span>
                </div>
                <div className="text-[11px] text-[#525072] mt-0.5">{item.detail}</div>
              </div>
            ))
          )}
        </div>
      </div>
    </aside>
  );
}
