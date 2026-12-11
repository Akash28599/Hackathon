"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { BarChart, Bar, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowUpRight, Clock, DollarSign, Moon, Target, Users, Zap } from "lucide-react";
import { AppNav } from "@/components/AppNav";
import { apiFetch } from "@/lib/api";

interface AnalyticsOverview {
  metrics: {
    total_demos: number;
    after_hours_demos: number;
    next_steps_secured: number;
    handoffs_count: number;
    avg_intent_score: number;
    avg_duration_minutes: number;
    avg_first_word_latency_ms: number;
    total_cost_usd: number;
    avg_cost_per_call_usd: number;
    rate_limit_hits: number;
    fallbacks_count: number;
    time_to_demo_seconds: number | null;
  };
  calls: Array<{
    id: string;
    prospect_name: string;
    prospect_company: string;
    language: string;
    status: string;
    intent_score: number;
    is_after_hours: boolean;
    next_step: Record<string, unknown> | null;
    features_shown: string[];
    started_at: string;
  }>;
}

export default function AnalyticsDashboardPage() {
  const [data, setData] = useState<AnalyticsOverview | null>(null);

  useEffect(() => {
    void apiFetch<AnalyticsOverview>("/api/analytics").then(setData);
  }, []);

  const m = data?.metrics;
  const chartData =
    data?.calls.slice(0, 8).map((c) => ({
      name: c.prospect_company.slice(0, 14),
      intent: c.intent_score,
    })) ?? [];

  return (
    <div className="min-h-screen bg-[#FFFEFA] text-[#171638]">
      <AppNav />

      <main className="max-w-7xl mx-auto px-6 py-8 space-y-8">
        <div>
          <h1 className="text-2xl font-bold text-[#171638]">Revenue Impact & Quality Analytics</h1>
          <p className="text-sm text-[#525072] mt-1">
            Measured demo outcomes, after-hours coverage, human handoffs, first-word latency, and LLM cost
          </p>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs">
            <div className="flex items-center justify-between text-xs font-medium text-[#525072]">
              Total Demos <Users className="h-4 w-4 text-[#702CF5]" />
            </div>
            <div className="text-2xl font-bold text-[#171638] mt-2">{m?.total_demos ?? 0}</div>
            <div className="text-xs font-semibold text-emerald-700 mt-1">
              <Moon className="h-3 w-3 inline mr-1" />
              {m?.after_hours_demos ?? 0} after-hours (WAT)
            </div>
          </div>

          <div className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs">
            <div className="flex items-center justify-between text-xs font-medium text-[#525072]">
              Next Steps Secured <Target className="h-4 w-4 text-[#702CF5]" />
            </div>
            <div className="text-2xl font-bold text-[#171638] mt-2">{m?.next_steps_secured ?? 0}</div>
            <div className="text-xs text-[#525072] mt-1">
              Avg intent: {m?.avg_intent_score ?? 0}/100
            </div>
          </div>

          <div className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs">
            <div className="flex items-center justify-between text-xs font-medium text-[#525072]">
              Measured Latency <Zap className="h-4 w-4 text-[#FFD21F] fill-[#FFD21F]" />
            </div>
            <div className="text-2xl font-bold text-[#171638] mt-2">
              {m?.avg_first_word_latency_ms ?? 0} ms
            </div>
            <div className="text-xs text-[#525072] mt-1">
              Time-to-demo:{" "}
              {m?.time_to_demo_seconds != null ? `~${m.time_to_demo_seconds}s` : "Not yet measured"}
            </div>
          </div>

          <div className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs">
            <div className="flex items-center justify-between text-xs font-medium text-[#525072]">
              Measured Cost / Call <DollarSign className="h-4 w-4 text-emerald-600" />
            </div>
            <div className="text-2xl font-bold text-[#171638] mt-2">
              ${(m?.avg_cost_per_call_usd ?? 0).toFixed(4)}
            </div>
            <div className="text-xs text-[#525072] mt-1">
              Fallbacks: {m?.fallbacks_count ?? 0} · 429s: {m?.rate_limit_hits ?? 0}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs">
            <h2 className="text-sm font-bold text-[#171638] mb-4">Intent Score by Demo Call</h2>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <XAxis dataKey="name" stroke="#525072" fontSize={11} />
                  <YAxis stroke="#525072" fontSize={11} domain={[0, 100]} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#E9D5FF",
                      borderRadius: "12px",
                      fontSize: "12px",
                      color: "#171638",
                    }}
                  />
                  <Bar dataKey="intent" fill="#702CF5" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="lg:col-span-7 rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs">
            <h2 className="text-sm font-bold text-[#171638] mb-4 flex items-center gap-2">
              <Clock className="h-4 w-4 text-[#702CF5]" />
              Recent Demo Calls
            </h2>
            <div className="space-y-2.5">
              {data?.calls.map((c) => (
                <Link
                  key={c.id}
                  href={`/analytics/${c.id}`}
                  className="flex items-center justify-between rounded-xl bg-[#FFFEFA] hover:bg-[#F8F5FF] border border-[#171638]/10 hover:border-[#702CF5]/40 px-4 py-3 transition"
                >
                  <div>
                    <div className="font-semibold text-sm text-[#171638] flex items-center gap-2">
                      {c.prospect_company}
                      <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-[#E9D5FF]/60 text-[#702CF5]">
                        {c.language}
                      </span>
                      {c.is_after_hours && (
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#FFD21F]/35 text-[#171638]">
                          After-hours
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-[#525072] mt-0.5">
                      {c.prospect_name} · Features: {c.features_shown.join(", ") || "Discovery"}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-bold text-[#702CF5]">{c.intent_score}/100</span>
                    <ArrowUpRight className="h-4 w-4 text-[#525072]" />
                  </div>
                </Link>
              ))}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
