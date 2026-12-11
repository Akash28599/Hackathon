"use client";

import { motion } from "framer-motion";
import { BarChart3, Globe2, MonitorPlay, UserCheck2 } from "lucide-react";

const FEATURES = [
  {
    icon: MonitorPlay,
    title: "Interactive Product Demonstrations",
    description:
      "AI agents navigate your real application live, move a guided pointer, highlight features, and explain workflows in real time.",
  },
  {
    icon: Globe2,
    title: "Multilingual Conversations",
    description:
      "Converse naturally and switch mid-call across Nigerian English, Pidgin, Yorùbá, Hausa, Igbo, and Hindi.",
  },
  {
    icon: UserCheck2,
    title: "Seamless Human Handoff",
    description:
      "Route pricing discounts, contracts, or custom architecture questions to the right human specialist inside the same live call.",
  },
  {
    icon: BarChart3,
    title: "Actionable Intelligence",
    description:
      "Measure session engagement, buyer confusion markers, BANT signals, next-step conversions, and voice latency in one dashboard.",
  },
];

export function FeaturesSection() {
  return (
    <section id="features" className="py-20 lg:py-24 max-w-7xl mx-auto px-6">
      <div className="text-center max-w-2xl mx-auto mb-12">
        <div className="inline-flex items-center rounded-full bg-[#FFD21F]/25 border border-[#FFD21F] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.16em] text-[#171638] mb-3">
          WHY METAMATE
        </div>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-[#171638]">
          Everything your AI{" "}
          <span className="text-[#702CF5]">
            sales team
          </span>{" "}
          needs.
        </h2>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
        {FEATURES.map((feat, idx) => {
          const Icon = feat.icon;
          return (
            <motion.div
              key={feat.title}
              initial={{ opacity: 0, y: 14 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-60px" }}
              transition={{ duration: 0.35, delay: idx * 0.06 }}
              className="group relative rounded-2xl bg-white border border-[#E9D5FF] hover:border-[#702CF5] p-6 transition shadow-sm hover:shadow-[0_14px_36px_rgba(112,44,245,0.12)] overflow-hidden"
            >
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-12 -right-12 h-28 w-28 rounded-full bg-[#E9D5FF]/60 blur-2xl group-hover:bg-[#FFD21F]/40 transition"
              />
              <div className="h-10 w-10 rounded-xl bg-[#E9D5FF]/55 border border-[#702CF5]/20 flex items-center justify-center mb-4">
                <Icon className="h-5 w-5 text-[#702CF5]" />
              </div>
              <h3 className="text-base font-bold text-[#171638] mb-2">{feat.title}</h3>
              <p className="text-sm text-[#525072] leading-relaxed">{feat.description}</p>
            </motion.div>
          );
        })}
      </div>
    </section>
  );
}
