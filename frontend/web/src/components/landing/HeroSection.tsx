"use client";

import { motion } from "framer-motion";
import { ArrowRight, Check, Mic, PhoneOff, Play, Sparkles, Video, Volume2 } from "lucide-react";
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
    <section id="hero" className="relative overflow-hidden bg-[#FFFEFA] pt-14 pb-20 lg:pt-20 lg:pb-28">
      {/* Silky multi-layered golden-yellow & electric-purple wave ribbons (top-right + bottom sweep) */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        {/* Soft ambient radial glows */}
        <div className="absolute -top-20 right-[14%] h-[340px] w-[620px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(255,210,31,0.42),rgba(255,210,31,0.12)_55%,transparent_75%)] blur-3xl" />
        <div className="absolute top-[6%] -right-[6%] h-[420px] w-[540px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(112,44,245,0.28),rgba(233,213,255,0.45)_52%,transparent_75%)] blur-3xl" />
        <div className="absolute -bottom-24 left-[10%] h-[300px] w-[640px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(233,213,255,0.55),transparent_72%)] blur-3xl" />
        <div className="absolute -bottom-20 right-[-4%] h-[340px] w-[560px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(255,210,31,0.34),rgba(233,213,255,0.3)_52%,transparent_75%)] blur-3xl" />

        <svg
          viewBox="0 0 1440 700"
          fill="none"
          preserveAspectRatio="none"
          className="absolute inset-0 h-full w-full"
        >
          <defs>
            {/* Top-right golden silk gradient */}
            <linearGradient id="silkGoldTop" x1="0.1" y1="0.2" x2="0.95" y2="0.7">
              <stop offset="0%" stopColor="#FFF8D6" stopOpacity="0" />
              <stop offset="28%" stopColor="#FFE566" stopOpacity="0.52" />
              <stop offset="62%" stopColor="#FFD21F" stopOpacity="0.68" />
              <stop offset="88%" stopColor="#FBBF24" stopOpacity="0.34" />
              <stop offset="100%" stopColor="#E9D5FF" stopOpacity="0" />
            </linearGradient>

            {/* Top-right warm cream sheen */}
            <linearGradient id="silkGoldSheen" x1="0" y1="0" x2="1" y2="0.5">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0" />
              <stop offset="50%" stopColor="#FFF3B0" stopOpacity="0.65" />
              <stop offset="100%" stopColor="#FFD21F" stopOpacity="0.18" />
            </linearGradient>

            {/* Top-right sweeping lavender-purple ribbon */}
            <linearGradient id="silkPurpleTop" x1="0.05" y1="0.4" x2="1" y2="0.2">
              <stop offset="0%" stopColor="#E9D5FF" stopOpacity="0" />
              <stop offset="32%" stopColor="#C084FC" stopOpacity="0.34" />
              <stop offset="68%" stopColor="#8B5CF6" stopOpacity="0.56" />
              <stop offset="100%" stopColor="#702CF5" stopOpacity="0.72" />
            </linearGradient>

            {/* Deep violet upper fold */}
            <linearGradient id="silkPurpleFold" x1="0" y1="0.9" x2="1" y2="0.1">
              <stop offset="0%" stopColor="#E9D5FF" stopOpacity="0.15" />
              <stop offset="55%" stopColor="#9333EA" stopOpacity="0.48" />
              <stop offset="100%" stopColor="#702CF5" stopOpacity="0.78" />
            </linearGradient>

            {/* Bottom smooth lavender-purple silk wave */}
            <linearGradient id="silkPurpleBottom" x1="0" y1="0.5" x2="1" y2="0.3">
              <stop offset="0%" stopColor="#E9D5FF" stopOpacity="0.38" />
              <stop offset="35%" stopColor="#A855F7" stopOpacity="0.42" />
              <stop offset="70%" stopColor="#C084FC" stopOpacity="0.32" />
              <stop offset="100%" stopColor="#FFD21F" stopOpacity="0.22" />
            </linearGradient>

            {/* Bottom warm gold wave accent */}
            <linearGradient id="silkGoldBottom" x1="0.2" y1="0" x2="1" y2="0.9">
              <stop offset="0%" stopColor="#E9D5FF" stopOpacity="0" />
              <stop offset="55%" stopColor="#FFE57F" stopOpacity="0.35" />
              <stop offset="100%" stopColor="#FFD21F" stopOpacity="0.58" />
            </linearGradient>

            <filter id="silkSoftBlur" x="-10%" y="-10%" width="120%" height="120%">
              <feGaussianBlur stdDeviation="8" />
            </filter>
          </defs>

          {/* 1. Soft blurred golden base glow at top-right */}
          <path
            d="M410,-10 C570,55 685,150 865,122 C1060,92 1185,18 1445,45 L1445,-10 Z"
            fill="url(#silkGoldTop)"
            filter="url(#silkSoftBlur)"
          />

          {/* 2. Sweeping purple silk ribbon curving from mid-top across right corner behind Live Demo */}
          <path
            d="M655,148 C795,125 910,205 1075,165 C1225,128 1330,45 1445,8 L1445,355 C1325,285 1190,260 1030,225 C875,190 765,175 655,148 Z"
            fill="url(#silkPurpleTop)"
          />

          {/* 3. Sculpted golden wave fold riding above the purple ribbon */}
          <path
            d="M465,16 C635,108 790,145 965,112 C1120,82 1235,-4 1410,12 C1305,46 1190,138 1030,152 C855,168 680,104 465,16 Z"
            fill="url(#silkGoldSheen)"
          />

          {/* 4. Vibrant right-edge violet ribbon fold curling upward behind card top-right */}
          <path
            d="M1070,225 C1205,212 1320,120 1445,42 L1445,285 C1375,320 1280,315 1165,275 C1120,260 1090,242 1070,225 Z"
            fill="url(#silkPurpleFold)"
            opacity="0.72"
          />

          {/* 5. Delicate luminous highlight crease along top-right fold */}
          <path
            d="M690,142 C845,165 985,188 1135,145 C1265,108 1355,48 1442,14"
            stroke="#FFFFFF"
            strokeOpacity="0.65"
            strokeWidth="2.5"
            fill="none"
          />
          <path
            d="M1115,215 C1235,190 1345,115 1442,58"
            stroke="#E9D5FF"
            strokeOpacity="0.75"
            strokeWidth="2"
            fill="none"
          />

          {/* 6. Bottom flowing lavender-purple silk wave across bottom edge */}
          <path
            d="M-10,635 C185,575 340,665 555,612 C765,560 950,655 1165,575 C1285,530 1375,555 1450,595 L1450,710 L-10,710 Z"
            fill="url(#silkPurpleBottom)"
          />

          {/* 7. Bottom secondary undulating purple crest + bottom-right golden wash */}
          <path
            d="M190,710 C355,620 535,645 735,605 C925,568 1095,625 1450,545 L1450,710 Z"
            fill="url(#silkGoldBottom)"
            opacity="0.85"
          />
          <path
            d="M-10,655 C215,595 415,675 660,625 C865,582 1040,662 1275,605 C1355,585 1410,595 1445,612"
            stroke="#FFFFFF"
            strokeOpacity="0.55"
            strokeWidth="2"
            fill="none"
          />
        </svg>
      </div>

      <div className="relative max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
        {/* Left Column */}
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
          className="lg:col-span-5 space-y-5"
        >
          <div className="inline-flex items-center gap-2 rounded-full bg-white/95 border border-[#171638]/12 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.14em] uppercase text-[#171638] shadow-xs backdrop-blur-sm">
            <Sparkles className="h-3.5 w-3.5 text-[#FFD21F] fill-[#FFD21F]" />
            AI SALES TEAM FOR MODERN BUSINESSES
          </div>

          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-[#171638] leading-[1.06]">
            Meet <span className="text-[#702CF5]">MetaMate.</span>
            <br />
            Your AI Sales
            <br />
            <span className="italic bg-gradient-to-r from-[#FFD21F] via-[#FACC15] to-[#F59E0B] bg-clip-text text-transparent pr-1">
              Specialist.
            </span>
          </h1>

          <p className="text-sm sm:text-base text-[#525072] leading-relaxed max-w-lg">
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
              className="px-6 py-3 rounded-full bg-[#702CF5] hover:bg-[#5E22D4] text-sm font-semibold text-white flex items-center gap-2.5 shadow-[0_12px_28px_rgba(112,44,245,0.32)] transition disabled:opacity-60"
            >
              <Play className="h-4 w-4 fill-current" />
              {launching ? "Starting live call..." : "Try Live Demo"}
            </button>

            <button
              type="button"
              onClick={onBookDemo}
              className="px-6 py-3 rounded-full bg-white hover:bg-[#F8F5FF] border border-[#171638]/14 text-sm font-semibold text-[#171638] shadow-xs transition"
            >
              Book a Demo
            </button>
          </div>

          <div className="grid grid-cols-2 gap-x-4 gap-y-2.5 pt-3">
            {TRUST_BULLETS.map((item) => (
              <div key={item} className="flex items-center gap-2 text-xs font-medium text-[#171638]">
                <span className="h-4 w-4 rounded-full bg-[#FFD21F] flex items-center justify-center shrink-0">
                  <Check className="h-2.5 w-2.5 text-white stroke-[3]" />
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
          <div className="relative rounded-3xl p-[2px] bg-gradient-to-br from-[#FFD21F]/65 via-[#E9D5FF] to-[#702CF5]/50 shadow-[0_24px_75px_rgba(112,44,245,0.16)]">
            <div className="rounded-[22px] bg-white p-4 overflow-hidden relative">
              {/* Top Bar Inside Video Preview */}
              <div className="flex items-center justify-between mb-3">
                <div className="inline-flex items-center gap-2 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  Live Demo
                </div>
                <div className="text-[11px] text-[#525072] font-medium flex items-center gap-2">
                  <Volume2 className="h-3.5 w-3.5 text-[#702CF5]" />
                  EN-NG · Pidgin · Yorùbá · Hausa · Igbo
                </div>
              </div>

              {/* Clean Dual Panel: Unobstructed Face Left + Interactive Chat Right */}
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-3.5 items-stretch">
                {/* Video Presenter Portrait (zero text overlapping face) */}
                <div className="sm:col-span-7 relative rounded-2xl overflow-hidden border border-[#171638]/10 min-h-[290px] sm:min-h-[320px] bg-[#171638]">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/images/metamate-specialist.jpg"
                    alt="MetaMate Nigerian AI Sales Specialist on a live video call"
                    className="w-full h-full object-cover object-[50%_15%]"
                  />
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-[#171638]/80 via-[#171638]/30 to-transparent"
                  />

                  {/* Compact AI Status Badge pinned top-left corner away from face */}
                  <div className="absolute top-3 left-3 inline-flex items-center gap-1.5 rounded-full bg-[#171638]/75 border border-white/20 px-2.5 py-1 text-[10px] font-medium text-white backdrop-blur-md">
                    <MetaMateOrb state="speaking" persona="metamate" className="h-4 w-4" />
                    <span>MetaMate AI · Live</span>
                  </div>

                  {/* Bottom Frosted Call Dock */}
                  <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2 rounded-full bg-[#171638]/80 border border-white/20 px-3 py-1.5 backdrop-blur-md">
                    <span className="h-7 w-7 rounded-full bg-white/15 flex items-center justify-center text-white">
                      <Mic className="h-3.5 w-3.5" />
                    </span>
                    <span className="h-7 w-7 rounded-full bg-white/15 flex items-center justify-center text-white">
                      <Video className="h-3.5 w-3.5" />
                    </span>
                    <div className="flex items-end gap-0.5 h-3.5 px-1.5" aria-hidden="true">
                      {[45, 90, 65, 95, 60].map((pct, i) => (
                        <span
                          key={i}
                          style={{ height: `${pct}%` }}
                          className="w-0.5 rounded-full bg-[#E9D5FF] animate-pulse"
                        />
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={onTryLiveDemo}
                      aria-label="Start live video demo"
                      className="h-7 w-7 rounded-full bg-rose-500 hover:bg-rose-600 flex items-center justify-center text-white transition"
                    >
                      <PhoneOff className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {/* Interactive Conversation Panel cleanly beside the portrait */}
                <div className="sm:col-span-5 flex flex-col justify-between rounded-2xl bg-[#FFFEFA] border border-[#E9D5FF] p-4 space-y-4">
                  <div className="space-y-3">
                    <div className="flex items-center gap-2.5">
                      <span className="h-8 w-8 rounded-full bg-[#702CF5] flex items-center justify-center text-xs font-bold text-white shrink-0">
                        M
                      </span>
                      <div>
                        <div className="text-xs font-bold text-[#171638] leading-none">
                          MetaMate AI
                        </div>
                        <div className="text-[10px] text-[#525072] mt-0.5">Live Demo Agent</div>
                      </div>
                    </div>

                    <div className="rounded-xl bg-[#E9D5FF]/55 border border-[#E9D5FF] p-3 text-xs text-[#171638] font-medium leading-relaxed">
                      Hi! I&apos;m MetaMate. Want me to walk you through Orbit CRM live right now?
                    </div>

                    <div className="rounded-xl bg-[#F4F3F8] border border-[#171638]/[0.06] px-3 py-2 text-[11px] text-[#525072]">
                      Drives real CRM · Guided mouse &amp; voice
                    </div>
                  </div>

                  <div className="space-y-2">
                    <button
                      type="button"
                      onClick={onTryLiveDemo}
                      className="w-full rounded-xl bg-gradient-to-r from-[#702CF5] to-[#8C52FF] px-3.5 py-2.5 text-xs font-semibold text-white flex items-center justify-between hover:opacity-95 transition shadow-md shadow-[#702CF5]/25"
                    >
                      <span>Yes, show me</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={onBookDemo}
                      className="w-full rounded-xl bg-white border border-[#171638]/10 px-3.5 py-2 text-[11px] font-medium text-[#525072] hover:text-[#171638] hover:border-[#702CF5]/30 text-left transition"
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
