"use client";

import { motion } from "framer-motion";
import { Activity, BarChart2, Bot, Globe2, MessageSquare, Settings, Users } from "lucide-react";

const STEPS = [
  {
    num: "01",
    title: "Engage",
    description:
      "Prospects launch an instant video demo straight from your website, with zero scheduling friction.",
  },
  {
    num: "02",
    title: "Demonstrate",
    description:
      "MetaMate guides them live inside the real product, answers approved FAQs, and quantifies ROI.",
  },
  {
    num: "03",
    title: "Convert",
    description:
      "Capture BANT qualification, log the next step in your CRM, or bring a human specialist in seamlessly.",
  },
];

const LANG_STATS = [
  { label: "Nigerian English", pct: 48, color: "#702CF5" },
  { label: "Pidgin", pct: 21, color: "#8B5CF6" },
  { label: "Yorùbá", pct: 13, color: "#FFD21F" },
  { label: "Hausa & Igbo", pct: 12, color: "#14B8A6" },
  { label: "Hindi", pct: 6, color: "#64748B" },
];

const RECENT_SESSIONS = [
  { company: "Eko Logistics", lang: "Pidgin", score: "88/100", outcome: "Trial Booked" },
  { company: "Abuja FinServe", lang: "EN-NG", score: "92/100", outcome: "Human Handoff" },
  { company: "PrimeBank Demo", lang: "Yorùbá", score: "79/100", outcome: "Proposal Sent" },
];

export function HowItWorksAndDashboard() {
  return (
    <section id="how-it-works" className="py-20 lg:py-24 bg-[#F8F5FF]/70 border-y border-[#E9D5FF]">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
        {/* Left: Connected 3-Step Workflow */}
        <div className="lg:col-span-5 space-y-8">
          <div>
            <div className="inline-flex items-center rounded-full bg-[#FFD21F]/25 border border-[#FFD21F] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.16em] text-[#171638] mb-3">
              HOW IT WORKS
            </div>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-[#171638] leading-tight">
              From visitor to qualified lead in{" "}
              <span className="text-[#702CF5]">
                3 simple steps
              </span>
            </h2>
          </div>

          <div className="relative space-y-6 before:content-[''] before:absolute before:left-[18px] before:top-4 before:bottom-4 before:w-px before:bg-gradient-to-b before:from-[#702CF5] before:via-[#FFD21F] before:to-transparent">
            {STEPS.map((step, idx) => (
              <motion.div
                key={step.num}
                initial={{ opacity: 0, x: -12 }}
                whileInView={{ opacity: 1, x: 0 }}
                viewport={{ once: true, margin: "-40px" }}
                transition={{ duration: 0.35, delay: idx * 0.08 }}
                className="relative flex items-start gap-4 pl-1"
              >
                <div className="relative z-10 h-9 w-9 rounded-full bg-[#FFD21F] border-2 border-white flex items-center justify-center text-xs font-extrabold text-[#171638] shrink-0 shadow-[0_6px_18px_rgba(255,210,31,0.4)]">
                  {step.num}
                </div>
                <div className="pt-0.5">
                  <h3 className="text-base font-bold text-[#171638]">{step.title}</h3>
                  <p className="text-sm text-[#525072] mt-1 leading-relaxed">{step.description}</p>
                </div>
              </motion.div>
            ))}
          </div>
        </div>

        {/* Right: Enterprise Product Dashboard Showcase */}
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-60px" }}
          transition={{ duration: 0.45 }}
          className="lg:col-span-7"
        >
          <div className="rounded-3xl bg-white border border-[#E9D5FF] p-4 sm:p-5 shadow-[0_24px_70px_rgba(112,44,245,0.12)]">
            <div className="grid grid-cols-12 gap-4">
              {/* Mini Workspace Sidebar */}
              <div className="hidden sm:flex sm:col-span-3 flex-col justify-between rounded-2xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3">
                <div className="space-y-1">
                  <div className="text-xs font-bold text-[#171638] px-2.5 py-2 mb-1">
                    MetaMate Ops
                  </div>
                  {[
                    { label: "Overview", icon: Activity, active: true },
                    { label: "Sessions", icon: MessageSquare, active: false },
                    { label: "Leads", icon: Users, active: false },
                    { label: "Agents", icon: Bot, active: false },
                    { label: "Analytics", icon: BarChart2, active: false },
                    { label: "Settings", icon: Settings, active: false },
                  ].map((item) => {
                    const Icon = item.icon;
                    return (
                      <div
                        key={item.label}
                        className={`flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium ${
                          item.active
                            ? "bg-[#702CF5] text-white shadow-sm"
                            : "text-[#525072]"
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        {item.label}
                      </div>
                    );
                  })}
                </div>
                <div className="rounded-xl bg-[#FFD21F]/25 border border-[#FFD21F] p-2.5 text-[10px] font-medium text-[#171638]">
                  Sample Workspace Preview
                </div>
              </div>

              {/* Main Enterprise Overview Canvas */}
              <div className="col-span-12 sm:col-span-9 space-y-3.5">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-sm font-bold text-[#171638]">Overview</div>
                    <div className="text-[11px] text-[#525072]">
                      Live AI demo velocity &amp; pipeline conversion
                    </div>
                  </div>
                  <span className="rounded-lg bg-[#FFFEFA] border border-[#171638]/10 px-2.5 py-1 text-[11px] font-medium text-[#525072]">
                    Last 7 days
                  </span>
                </div>

                {/* Top KPI Row */}
                <div className="grid grid-cols-3 gap-2.5">
                  <div className="rounded-xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3">
                    <div className="text-[11px] text-[#525072]">Demo Sessions</div>
                    <div className="text-lg font-bold text-[#171638] mt-0.5">
                      1,248 <span className="text-[11px] text-emerald-600 font-semibold">+12%</span>
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3">
                    <div className="text-[11px] text-[#525072]">Qualified Leads</div>
                    <div className="text-lg font-bold text-[#171638] mt-0.5">
                      412 <span className="text-[11px] text-emerald-600 font-semibold">+18%</span>
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3">
                    <div className="text-[11px] text-[#525072]">Conversion Rate</div>
                    <div className="text-lg font-bold text-[#171638] mt-0.5">
                      33.0% <span className="text-[11px] text-emerald-600 font-semibold">+7%</span>
                    </div>
                  </div>
                </div>

                {/* Middle Row: Activity Area Chart & Language Distribution */}
                <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
                  <div className="md:col-span-7 rounded-xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3.5">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-semibold text-[#171638]">Sessions Over Time</span>
                      <span className="text-[10px] font-semibold text-[#702CF5]">Sub-second latency</span>
                    </div>
                    <svg viewBox="0 0 280 95" className="w-full h-24 overflow-visible">
                      <defs>
                        <linearGradient id="mmArea" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#702CF5" stopOpacity="0.28" />
                          <stop offset="100%" stopColor="#E9D5FF" stopOpacity="0.02" />
                        </linearGradient>
                      </defs>
                      <path
                        d="M0,78 C35,66 55,68 90,54 C125,40 155,48 190,34 C225,20 250,24 280,10 L280,95 L0,95 Z"
                        fill="url(#mmArea)"
                      />
                      <path
                        d="M0,78 C35,66 55,68 90,54 C125,40 155,48 190,34 C225,20 250,24 280,10"
                        fill="none"
                        stroke="#702CF5"
                        strokeWidth="2.6"
                      />
                      {[
                        [0, 78],
                        [90, 54],
                        [190, 34],
                        [280, 10],
                      ].map(([cx, cy], idx) => (
                        <circle key={idx} cx={cx} cy={cy} r="3.8" fill="#FFD21F" stroke="#702CF5" strokeWidth="2" />
                      ))}
                    </svg>
                    <div className="flex justify-between text-[10px] text-[#525072] mt-1">
                      <span>Mon</span>
                      <span>Wed</span>
                      <span>Fri</span>
                      <span>Sun</span>
                    </div>
                  </div>

                  <div className="md:col-span-5 rounded-xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-[#171638] mb-2.5">
                      <Globe2 className="h-3.5 w-3.5 text-[#702CF5]" />
                      Top Languages
                    </div>
                    <div className="space-y-1.5">
                      {LANG_STATS.map((l) => (
                        <div key={l.label} className="space-y-0.5">
                          <div className="flex justify-between text-[10px]">
                            <span className="text-[#525072]">{l.label}</span>
                            <span className="text-[#171638] font-semibold">{l.pct}%</span>
                          </div>
                          <div className="h-1.5 rounded-full bg-[#E9D5FF]/50 overflow-hidden">
                            <div
                              style={{ width: `${l.pct}%`, backgroundColor: l.color }}
                              className="h-full rounded-full"
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Bottom Row: AI Agent Performance & Recent Conversations */}
                <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
                  <div className="md:col-span-5 rounded-xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3">
                    <div className="text-xs font-semibold text-[#171638] mb-2">Agent Performance</div>
                    <div className="space-y-2 text-[11px]">
                      <div className="flex justify-between text-[#525072]">
                        <span>MetaMate (Demo Lead)</span>
                        <span className="text-[#171638] font-semibold">94% resolved</span>
                      </div>
                      <div className="flex justify-between text-[#525072]">
                        <span>Ava (Pricing &amp; ROI)</span>
                        <span className="text-[#702CF5] font-semibold">41% next step</span>
                      </div>
                      <div className="flex justify-between text-[#525072]">
                        <span>Avg Handoff Speed</span>
                        <span className="text-emerald-600 font-semibold">42 sec</span>
                      </div>
                    </div>
                  </div>

                  <div className="md:col-span-7 rounded-xl bg-[#FFFEFA] border border-[#171638]/[0.08] p-3">
                    <div className="text-xs font-semibold text-[#171638] mb-2">Recent Conversations</div>
                    <div className="space-y-1.5">
                      {RECENT_SESSIONS.map((row) => (
                        <div
                          key={row.company}
                          className="flex items-center justify-between text-[11px] rounded-lg bg-[#F8F5FF] border border-[#E9D5FF]/60 px-2.5 py-1.5"
                        >
                          <span className="font-semibold text-[#171638]">{row.company}</span>
                          <span className="text-[#525072]">{row.lang}</span>
                          <span className="font-semibold text-[#702CF5]">{row.score}</span>
                          <span className="font-semibold text-emerald-700">{row.outcome}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}
