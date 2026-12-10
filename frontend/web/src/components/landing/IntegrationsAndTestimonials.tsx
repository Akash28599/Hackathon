"use client";

import { motion } from "framer-motion";
import { Blocks, Cloud, Database, Hash, MessageSquare, Users } from "lucide-react";

const INTEGRATIONS = [
  { name: "Slack", icon: Hash, color: "text-[#C69AFF]", badge: "Live" },
  { name: "Custom APIs", icon: MessageSquare, color: "text-[#E9C8FF]", badge: "Live" },
  { name: "Salesforce", icon: Cloud, color: "text-sky-400", badge: "Coming soon" },
  { name: "HubSpot", icon: Database, color: "text-orange-400", badge: "Coming soon" },
  { name: "Zoho CRM", icon: Blocks, color: "text-emerald-400", badge: "Coming soon" },
  { name: "Microsoft Teams", icon: Users, color: "text-indigo-400", badge: "Coming soon" },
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
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
            Works with your existing stack.
          </h2>
          <p className="text-sm text-[#A5A2B5] mt-2">
            Plug into your CRM, team chat, calendars, and product webhooks in minutes.
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
          {INTEGRATIONS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.name}
                className="rounded-2xl bg-[#11111B] border border-white/[0.08] hover:border-[#9147FF]/45 px-4 py-4 flex flex-col items-center justify-center gap-1.5 transition"
              >
                <div className="flex items-center gap-2">
                  <Icon className={`h-4 w-4 ${item.color}`} />
                  <span className="text-xs sm:text-sm font-medium text-white">{item.name}</span>
                </div>
                <span
                  className={`text-[10px] px-2 py-0.5 rounded-full ${
                    item.badge === "Live"
                      ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                      : "bg-white/[0.06] text-[#A5A2B5] border border-white/[0.08]"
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
          <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#C69AFF] mb-2">
            REPRESENTATIVE SCENARIOS
          </div>
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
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
              className="rounded-2xl bg-[#11111B] border border-white/[0.08] p-6 flex flex-col justify-between"
            >
              <p className="text-sm text-[#E9C8FF]/90 leading-relaxed">
                &ldquo;{t.quote}&rdquo;
              </p>
              <div className="flex items-center gap-3 mt-6 pt-4 border-t border-white/[0.06]">
                <div className="h-9 w-9 rounded-full bg-gradient-to-br from-[#9147FF] to-[#C69AFF] flex items-center justify-center text-xs font-bold text-white shrink-0">
                  {t.initials}
                </div>
                <div>
                  <div className="text-xs font-semibold text-white">{t.name}</div>
                  <div className="text-[11px] text-[#A5A2B5]">{t.role}</div>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      </section>
    </>
  );
}
