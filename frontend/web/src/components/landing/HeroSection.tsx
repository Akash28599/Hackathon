"use client";

import { motion } from "framer-motion";
import { ArrowRight, Check, Mic, PhoneOff, Play, Video, Volume2 } from "lucide-react";
import { MetaMateOrb } from "@/components/orb/MetaMateOrb";

interface HeroSectionProps {
  onTryLiveDemo: () => void;
  onBookDemo: () => void;
  launching?: boolean;
}

const TRUST_BULLETS = [
  "24/7 AI Availability",
  "Multilingual Conversations",
  "CRM Integration",
  "Human Handoff",
];

export function HeroSection({ onTryLiveDemo, onBookDemo, launching = false }: HeroSectionProps) {
  return (
    <section id="hero" className="relative overflow-hidden pt-10 pb-16 lg:pt-14 lg:pb-22">
      {/* Subtle purple ambient backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-36 left-1/2 -translate-x-1/2 h-[540px] w-[980px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(145,71,255,0.22),transparent_68%)] blur-2xl"
      />

      <div className="relative max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
        {/* Left Column */}
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
          className="lg:col-span-5 space-y-5"
        >
          <div className="inline-flex items-center gap-2 rounded-full bg-[#171722] border border-white/10 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.14em] uppercase text-[#C69AFF]">
            <span className="h-2 w-2 rounded-full bg-[#9147FF] animate-pulse" />
            AI SALES TEAM FOR MODERN BUSINESSES
          </div>

          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-white leading-[1.08]">
            Meet{" "}
            <span className="bg-gradient-to-r from-[#C69AFF] via-[#E9C8FF] to-[#9147FF] bg-clip-text text-transparent">
              MetaMate.
            </span>
            <br />
            Your AI{" "}
            <span className="bg-gradient-to-r from-white via-[#E9C8FF] to-[#C69AFF] bg-clip-text text-transparent">
              Sales Specialist.
            </span>
          </h1>

          <p className="text-sm sm:text-base text-[#A5A2B5] leading-relaxed max-w-lg">
            Deliver intelligent, interactive product demonstrations 24/7. Let AI engage prospects,
            navigate your product, answer questions and convert interest into qualified
            opportunities.
          </p>

          <div className="flex flex-wrap items-center gap-3.5 pt-1">
            <button
              type="button"
              disabled={launching}
              onClick={onTryLiveDemo}
              data-testid="start-live-demo-btn"
              className="px-6 py-3 rounded-full bg-gradient-to-r from-[#9147FF] to-[#C69AFF] hover:opacity-95 text-sm font-semibold text-white flex items-center gap-2.5 shadow-[0_12px_36px_rgba(145,71,255,0.38)] transition disabled:opacity-60"
            >
              <Play className="h-4 w-4 fill-current" />
              {launching ? "Starting live call..." : "Try Live Demo"}
              <ArrowRight className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={onBookDemo}
              className="px-6 py-3 rounded-full bg-[#171722] hover:bg-[#1e1e2d] border border-white/12 text-sm font-medium text-white transition"
            >
              Book a Demo
            </button>
          </div>

          <div className="grid grid-cols-2 gap-x-4 gap-y-2.5 pt-3">
            {TRUST_BULLETS.map((item) => (
              <div key={item} className="flex items-center gap-2 text-xs text-[#A5A2B5]">
                <span className="h-4 w-4 rounded-full bg-[#9147FF]/20 border border-[#9147FF]/50 flex items-center justify-center shrink-0">
                  <Check className="h-2.5 w-2.5 text-[#E9C8FF]" />
                </span>
                <span>{item}</span>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Right Column: Side-by-Side Unobstructed AI Video Stage */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.08 }}
          className="lg:col-span-7"
        >
          <div className="relative rounded-3xl p-[1px] bg-gradient-to-br from-[#9147FF]/60 via-white/15 to-[#C69AFF]/25 shadow-[0_24px_80px_rgba(145,71,255,0.28)]">
            <div className="rounded-[23px] bg-[#11111B] p-4 overflow-hidden relative">
              {/* Top Bar Inside Video Preview */}
              <div className="flex items-center justify-between mb-3">
                <div className="inline-flex items-center gap-2 rounded-full bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-1 text-[11px] font-medium text-emerald-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Live Demo
                </div>
                <div className="text-[11px] text-[#A5A2B5] flex items-center gap-2">
                  <Volume2 className="h-3.5 w-3.5 text-[#C69AFF]" />
                  EN-NG · Pidgin · Yorùbá · Hausa · Igbo
                </div>
              </div>

              {/* Clean Dual Panel: Unobstructed Face Left + Interactive Chat Right */}
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-3.5 items-stretch">
                {/* Video Presenter Portrait (zero text overlapping face) */}
                <div className="sm:col-span-7 relative rounded-2xl overflow-hidden border border-white/10 min-h-[290px] sm:min-h-[320px] bg-[#090910]">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/images/metamate-specialist.jpg"
                    alt="MetaMate Nigerian AI Sales Specialist on a live video call"
                    className="w-full h-full object-cover object-[50%_15%]"
                  />
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-[#090910]/90 via-[#090910]/35 to-transparent"
                  />

                  {/* Compact AI Status Badge pinned top-left corner away from face */}
                  <div className="absolute top-3 left-3 inline-flex items-center gap-1.5 rounded-full bg-[#090910]/70 border border-white/15 px-2.5 py-1 text-[10px] font-medium text-white backdrop-blur-md">
                    <MetaMateOrb state="speaking" persona="metamate" className="h-4 w-4" />
                    <span>MetaMate AI · Live</span>
                  </div>

                  {/* Bottom Frosted Call Dock */}
                  <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2 rounded-full bg-[#090910]/80 border border-white/15 px-3 py-1.5 backdrop-blur-md">
                    <span className="h-7 w-7 rounded-full bg-white/10 flex items-center justify-center text-white">
                      <Mic className="h-3.5 w-3.5" />
                    </span>
                    <span className="h-7 w-7 rounded-full bg-white/10 flex items-center justify-center text-white">
                      <Video className="h-3.5 w-3.5" />
                    </span>
                    <div className="flex items-end gap-0.5 h-3.5 px-1.5" aria-hidden="true">
                      {[45, 90, 65, 95, 60].map((pct, i) => (
                        <span
                          key={i}
                          style={{ height: `${pct}%` }}
                          className="w-0.5 rounded-full bg-[#C69AFF] animate-pulse"
                        />
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={onTryLiveDemo}
                      aria-label="Start live video demo"
                      className="h-7 w-7 rounded-full bg-rose-500/90 hover:bg-rose-500 flex items-center justify-center text-white transition"
                    >
                      <PhoneOff className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {/* Interactive Conversation Panel cleanly beside the portrait */}
                <div className="sm:col-span-5 flex flex-col justify-between rounded-2xl bg-[#171722] border border-white/10 p-4 space-y-4">
                  <div className="space-y-3">
                    <div className="flex items-center gap-2.5">
                      <span className="h-7 w-7 rounded-full bg-gradient-to-br from-[#9147FF] to-[#C69AFF] flex items-center justify-center text-xs font-bold text-white shrink-0">
                        M
                      </span>
                      <div>
                        <div className="text-xs font-semibold text-white leading-none">
                          MetaMate AI
                        </div>
                        <div className="text-[10px] text-[#A5A2B5] mt-0.5">Live Demo Agent</div>
                      </div>
                    </div>

                    <div className="rounded-xl bg-[#090910]/85 border border-white/10 p-3 text-xs text-[#E9C8FF] leading-relaxed">
                      Hi! I&apos;m MetaMate. Want me to walk you through Orbit CRM live right now?
                    </div>

                    <div className="rounded-xl bg-[#090910]/55 border border-white/[0.06] px-3 py-2 text-[11px] text-[#A5A2B5]">
                      Drives real CRM · Guided mouse &amp; voice
                    </div>
                  </div>

                  <div className="space-y-2">
                    <button
                      type="button"
                      onClick={onTryLiveDemo}
                      className="w-full rounded-xl bg-gradient-to-r from-[#9147FF] to-[#C69AFF] px-3.5 py-2.5 text-xs font-semibold text-white flex items-center justify-between hover:opacity-95 transition shadow-md shadow-[#9147FF]/30"
                    >
                      <span>Yes, show me</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={onBookDemo}
                      className="w-full rounded-xl bg-[#090910]/70 border border-white/10 px-3.5 py-2 text-[11px] text-[#A5A2B5] hover:text-white text-left transition"
                    >
                      Not right now · Book later
                    </button>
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
