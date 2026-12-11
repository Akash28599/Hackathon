"use client";

import { motion } from "framer-motion";
import { Blocks, Cloud, Database, Hash, MessageSquare, Users } from "lucide-react";

const INTEGRATIONS = [
  { name: "Slack", icon: Hash, color: "text-[#702CF5]", badge: "Live" },
  { name: "Custom APIs", icon: MessageSquare, color: "text-[#702CF5]", badge: "Live" },
  { name: "Salesforce", icon: Cloud, color: "text-sky-600", badge: "Coming soon" },
  { name: "HubSpot", icon: Database, color: "text-amber-600", badge: "Coming soon" },
  { name: "Zoho CRM", icon: Blocks, color: "text-emerald-600", badge: "Coming soon" },
  { name: "Microsoft Teams", icon: Users, color: "text-indigo-600", badge: "Coming soon" },
];

const TESTIMONIALS = [
  {
    initials: "TB",
    name: "Tunde Bakare",
    role: "Head of Growth, Eko Logistics (Illustrative Demo)",
    quote:
      "Prospects used to wait three days for a walkthrough. Now MetaMate demos our real workflow at midnight in English or Pidgin and books sales directly.",
  },
  {
    initials: "AO",
    name: "Amaka Okafor",
    role: "Sales Director, Orbit CRM (Illustrative Demo)",
    quote:
      "Our specialists only join when commercial judgement or custom discounts come up—and MetaMate briefs us cleanly with BANT and buying intent.",
  },
  {
    initials: "RM",
    name: "Ravi Menon",
    role: "VP Revenue Ops, PrimeBank (Illustrative Demo)",
    quote:
      "Every call outputs verified confusion points, objections, and an instant Naira proposal instead of manual CRM note-taking.",
  },
];

export function IntegrationsAndTestimonials() {
  return (
    <>
      {/* Section 8: Integrations */}
      <section id="integrations" className="py-16 lg:py-20 max-w-7xl mx-auto px-6">
        <div className="text-center max-w-2xl mx-auto mb-10">
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#171638]">
            Works with your existing stack.
          </h2>
          <p className="text-sm text-[#525072] mt-2">
            Plug into your CRM, team chat, calendars, and product webhooks in minutes.
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
          {INTEGRATIONS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.name}
                className="rounded-2xl bg-white border border-[#E9D5FF] hover:border-[#702CF5] px-4 py-4 flex flex-col items-center justify-center gap-1.5 shadow-xs transition"
              >
                <div className="flex items-center gap-2">
                  <Icon className={`h-4 w-4 ${item.color}`} />
                  <span className="text-xs sm:text-sm font-semibold text-[#171638]">{item.name}</span>
                </div>
                <span
                  className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                    item.badge === "Live"
                      ? "bg-[#FFD21F]/30 text-[#171638] border border-[#FFD21F]"
                      : "bg-[#F4F3F8] text-[#525072] border border-[#171638]/10"
                  }`}
                >
                  {item.badge}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* Section 9: Representative Testimonials */}
      <section id="testimonials" className="py-16 lg:py-20 max-w-7xl mx-auto px-6">
        <div className="text-center max-w-2xl mx-auto mb-12">
          <div className="inline-flex items-center rounded-full bg-[#E9D5FF]/60 border border-[#E9D5FF] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.16em] text-[#702CF5] mb-3">
            REPRESENTATIVE SCENARIOS
          </div>
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-[#171638]">
            Teams are closing more deals with MetaMate
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {TESTIMONIALS.map((t, idx) => (
            <motion.div
              key={t.name}
              initial={{ opacity: 0, y: 14 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-50px" }}
              transition={{ duration: 0.35, delay: idx * 0.06 }}
              className="rounded-2xl bg-white border border-[#E9D5FF] p-6 shadow-sm flex flex-col justify-between"
            >
              <p className="text-sm text-[#171638]/90 leading-relaxed">
                &ldquo;{t.quote}&rdquo;
              </p>
              <div className="flex items-center gap-3 mt-6 pt-4 border-t border-[#171638]/[0.07]">
                <div className="h-9 w-9 rounded-full bg-[#702CF5] flex items-center justify-center text-xs font-bold text-white shrink-0">
                  {t.initials}
                </div>
                <div>
                  <div className="text-xs font-bold text-[#171638]">{t.name}</div>
                  <div className="text-[11px] text-[#525072]">{t.role}</div>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      </section>
    </>
  );
}
