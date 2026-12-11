"use client";

import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  AudioLines,
  CalendarClock,
  Check,
  Mic,
  MousePointer2,
  PhoneOff,
  Play,
  Sparkles,
  Video,
} from "lucide-react";
import { MetaMateOrb } from "@/components/orb/MetaMateOrb";
import { WelcomeAvatar } from "@/components/landing/WelcomeAvatar";
import { AnimatedSilkWaves } from "@/components/landing/AnimatedSilkWaves";

/*
 * Brand palette
 *   Royal Purple  #7138E8   Midnight Navy #19172F   Champagne Gold #F5C928
 *   Lavender White #F8F6FF  Pure White    #FFFFFF   Emerald Green  #20B98A
 */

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
  // Keep the wave still for visitors who ask their system for reduced motion
  const animateWaves = !useReducedMotion();

  return (
    <section
      id="hero"
      className="relative overflow-hidden bg-[linear-gradient(160deg,#FFFDF8_0%,#FBF9FF_45%,#F3EEFF_100%)] pt-14 pb-20 lg:pt-20 lg:pb-28"
    >
      {/* Background: soft cream-to-lavender wash with purple silk ribbons and faint champagne accents */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -top-24 right-[12%] h-[360px] w-[640px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(196,176,250,0.38),rgba(248,246,255,0.2)_55%,transparent_75%)] blur-3xl" />
        <div className="absolute top-[4%] -right-[6%] h-[440px] w-[560px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(113,56,232,0.22),rgba(228,218,255,0.4)_52%,transparent_75%)] blur-3xl" />
        <div className="absolute -bottom-24 left-[8%] h-[300px] w-[640px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(228,218,255,0.6),transparent_72%)] blur-3xl" />
        <div className="absolute -bottom-24 right-[-4%] h-[320px] w-[540px] rounded-full bg-[radial-gradient(ellipse_at_center,rgba(245,201,40,0.12),rgba(228,218,255,0.28)_52%,transparent_75%)] blur-3xl" />

        <svg
          viewBox="0 0 1440 700"
          fill="none"
          preserveAspectRatio="none"
          className="absolute inset-0 h-full w-full"
        >
          <defs>
            {/* Faint champagne haze, top-right */}
            <linearGradient id="silkGoldTop" x1="0.1" y1="0.2" x2="0.95" y2="0.7">
              <stop offset="0%" stopColor="#FFF8E1" stopOpacity="0" />
              <stop offset="55%" stopColor="#F5C928" stopOpacity="0.14" />
              <stop offset="100%" stopColor="#E4DAFF" stopOpacity="0" />
            </linearGradient>

            {/* Pearl sheen riding above the purple ribbon */}
            <linearGradient id="silkGoldSheen" x1="0" y1="0" x2="1" y2="0.5">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0" />
              <stop offset="50%" stopColor="#FFFFFF" stopOpacity="0.7" />
              <stop offset="100%" stopColor="#F8F6FF" stopOpacity="0.3" />
            </linearGradient>

            {/* Sweeping royal-purple ribbon, top-right */}
            <linearGradient id="silkPurpleTop" x1="0.05" y1="0.4" x2="1" y2="0.2">
              <stop offset="0%" stopColor="#E4DAFF" stopOpacity="0" />
              <stop offset="32%" stopColor="#A98BF5" stopOpacity="0.28" />
              <stop offset="68%" stopColor="#8A5CF2" stopOpacity="0.46" />
              <stop offset="100%" stopColor="#7138E8" stopOpacity="0.62" />
            </linearGradient>

            {/* Deep purple upper fold */}
            <linearGradient id="silkPurpleFold" x1="0" y1="0.9" x2="1" y2="0.1">
              <stop offset="0%" stopColor="#E4DAFF" stopOpacity="0.12" />
              <stop offset="55%" stopColor="#7F4BEA" stopOpacity="0.4" />
              <stop offset="100%" stopColor="#5B27C9" stopOpacity="0.66" />
            </linearGradient>

            {/* Bottom lavender silk wave */}
            <linearGradient id="silkPurpleBottom" x1="0" y1="0.5" x2="1" y2="0.3">
              <stop offset="0%" stopColor="#EDE6FF" stopOpacity="0.5" />
              <stop offset="35%" stopColor="#B49AF7" stopOpacity="0.38" />
              <stop offset="70%" stopColor="#CDBDF9" stopOpacity="0.3" />
              <stop offset="100%" stopColor="#F5C928" stopOpacity="0.1" />
            </linearGradient>

            {/* Bottom champagne wash (kept subtle) */}
            <linearGradient id="silkGoldBottom" x1="0.2" y1="0" x2="1" y2="0.9">
              <stop offset="0%" stopColor="#E4DAFF" stopOpacity="0" />
              <stop offset="55%" stopColor="#F7E6A6" stopOpacity="0.16" />
              <stop offset="100%" stopColor="#F5C928" stopOpacity="0.24" />
            </linearGradient>

            <filter id="silkSoftBlur" x="-10%" y="-10%" width="120%" height="120%">
              <feGaussianBlur stdDeviation="8" />
            </filter>
          </defs>

          {/* 1. Faint champagne haze at top-right */}
          <path
            d="M410,-10 C570,55 685,150 865,122 C1060,92 1185,18 1445,45 L1445,-10 Z"
            fill="url(#silkGoldTop)"
            filter="url(#silkSoftBlur)"
          />

          {/* 2. Sweeping purple silk ribbon across the right corner */}
          <path
            d="M655,148 C795,125 910,205 1075,165 C1225,128 1330,45 1445,8 L1445,355 C1325,285 1190,260 1030,225 C875,190 765,175 655,148 Z"
            fill="url(#silkPurpleTop)"
          />

          {/* 3. Pearl sheen fold above the ribbon */}
          <path
            d="M465,16 C635,108 790,145 965,112 C1120,82 1235,-4 1410,12 C1305,46 1190,138 1030,152 C855,168 680,104 465,16 Z"
            fill="url(#silkGoldSheen)"
          />

          {/* 4. Right-edge purple fold */}
          <path
            d="M1070,225 C1205,212 1320,120 1445,42 L1445,285 C1375,320 1280,315 1165,275 C1120,260 1090,242 1070,225 Z"
            fill="url(#silkPurpleFold)"
            opacity="0.72"
          />

          {/* 5. Luminous highlight creases */}
          <path
            d="M690,142 C845,165 985,188 1135,145 C1265,108 1355,48 1442,14"
            stroke="#FFFFFF"
            strokeOpacity="0.7"
            strokeWidth="2.5"
            fill="none"
          />
          <path
            d="M1115,215 C1235,190 1345,115 1442,58"
            stroke="#E4DAFF"
            strokeOpacity="0.8"
            strokeWidth="2"
            fill="none"
          />

          {/* 6–7. Bottom lavender wave, champagne wash and highlight line (gently flowing) */}
          <AnimatedSilkWaves animate={animateWaves} />
        </svg>
      </div>

      <div className="relative max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
        {/* Left column */}
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
          className="lg:col-span-5 space-y-6"
        >
          <div className="inline-flex items-center gap-2 rounded-full bg-white/80 border border-[#19172F]/10 px-3.5 py-1.5 text-[10px] sm:text-[11px] font-semibold tracking-[0.1em] sm:tracking-[0.16em] uppercase text-[#19172F]/80 shadow-[0_1px_2px_rgba(25,23,47,0.05)] backdrop-blur-sm">
            <Sparkles className="h-3.5 w-3.5 text-[#F5C928] fill-[#F5C928]" />
            AI Sales Team for Modern Businesses
          </div>

          <h1 className="text-[40px] sm:text-5xl lg:text-[56px] font-bold tracking-[-0.03em] text-[#19172F] leading-[1.04]">
            Meet{" "}
            <span className="bg-gradient-to-r from-[#8A5CF2] via-[#7138E8] to-[#5B27C9] bg-clip-text text-transparent">
              MetaMate.
            </span>
            <span className="block mt-4 whitespace-nowrap text-[22px] sm:text-[30px] font-semibold tracking-[-0.02em] text-[#19172F]">
              From &ldquo;Show Me&rdquo; to{" "}
              <span className="relative inline-block text-[#7138E8]">
                &ldquo;Showtime.&rdquo;
                {/* Champagne-gold flourish */}
                <svg
                  aria-hidden="true"
                  viewBox="0 0 200 12"
                  preserveAspectRatio="none"
                  className="absolute left-0 -bottom-2 h-2.5 w-full"
                >
                  <path
                    d="M2 9 C 50 2, 120 2, 198 7"
                    stroke="#F5C928"
                    strokeWidth="3.5"
                    strokeLinecap="round"
                    fill="none"
                  />
                </svg>
              </span>
            </span>
          </h1>

          <div className="relative max-w-[440px] pl-4">
            <span
              aria-hidden="true"
              className="absolute left-0 top-1 bottom-1 w-[2px] rounded-full bg-gradient-to-b from-[#7138E8] via-[#A98BF5] to-[#F5C928]"
            />
            <p className="text-[15px] font-medium leading-snug text-[#19172F] text-balance">
              Deliver intelligent, interactive product demonstrations{" "}
              <span className="text-[#7138E8] font-semibold">24/7</span>.
            </p>
            <p className="mt-1.5 text-[13.5px] leading-[1.65] text-[#4A4766]/90 text-pretty">
              Let AI engage prospects, navigate your product, answer questions, and turn interest
              into qualified opportunities.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <span className="mm-orbit">
              <button
                type="button"
                disabled={launching}
                onClick={onTryLiveDemo}
                data-testid="start-live-demo-btn"
                className="mm-btn-primary h-12 px-6 rounded-full text-[15px] font-semibold flex items-center gap-2.5"
              >
                <Play className="h-4 w-4 fill-current" />
                {launching ? "Starting live call..." : "Try Live Demo"}
              </button>
            </span>

            <button
              type="button"
              onClick={onBookDemo}
              className="h-12 px-6 rounded-full bg-white hover:bg-[#F8F6FF] border border-[#19172F]/12 hover:border-[#7138E8]/30 text-[15px] font-semibold text-[#19172F] shadow-[0_1px_2px_rgba(25,23,47,0.06)] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7138E8]"
            >
              Book a Demo
            </button>
          </div>

          <div className="grid grid-cols-2 gap-x-5 gap-y-3 pt-2 max-w-md">
            {TRUST_BULLETS.map((item) => (
              <div key={item} className="flex items-center gap-2.5 text-[13px] font-medium text-[#19172F]/85">
                <span className="h-5 w-5 rounded-full bg-[#20B98A]/12 flex items-center justify-center shrink-0">
                  <Check className="h-3 w-3 text-[#169A72] stroke-[3]" />
                </span>
                <span>{item}</span>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Right column: AI avatar stage */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
          className="lg:col-span-7 relative"
        >
          {/* Purple aura that keeps the avatar the focal point */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -inset-6 rounded-[40px] bg-[radial-gradient(ellipse_at_35%_50%,rgba(113,56,232,0.22),transparent_65%)] blur-2xl"
          />

          <div className="relative rounded-[28px] p-px bg-gradient-to-br from-white via-[#E4DAFF] to-[#7138E8]/45 shadow-[0_30px_80px_-24px_rgba(113,56,232,0.38),0_12px_24px_-12px_rgba(25,23,47,0.14)]">
            <div className="rounded-[27px] bg-white/85 backdrop-blur-xl p-4 sm:p-5 overflow-hidden relative">
              {/* Status row */}
              <div className="flex items-center justify-between mb-3.5">
                <div className="inline-flex items-center gap-2 rounded-full bg-[#20B98A]/10 border border-[#20B98A]/25 px-2.5 py-1 text-[11px] font-semibold text-[#128A66]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#20B98A] animate-pulse" />
                  Live Demo
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-stretch">
                {/* AI avatar video */}
                <div className="sm:col-span-7 relative rounded-[20px] overflow-hidden ring-1 ring-[#7138E8]/25 min-h-[300px] sm:min-h-[340px] bg-[#19172F] shadow-[0_18px_40px_-14px_rgba(113,56,232,0.6)]">
                  <WelcomeAvatar />
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-[#19172F]/80 via-[#19172F]/30 to-transparent"
                  />

                  <div className="absolute top-3 left-3 inline-flex items-center gap-1.5 rounded-full bg-[#19172F]/70 border border-white/15 px-2.5 py-1 text-[10px] font-medium text-white backdrop-blur-md">
                    <MetaMateOrb state="speaking" persona="metamate" className="h-4 w-4" />
                    <span>MetaMate AI · Live</span>
                  </div>

                  {/* Frosted call dock */}
                  <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2 rounded-full bg-[#19172F]/75 border border-white/15 px-3 py-1.5 backdrop-blur-md shadow-lg shadow-[#19172F]/30">
                    <span className="h-7 w-7 rounded-full bg-white/12 flex items-center justify-center text-white">
                      <Mic className="h-3.5 w-3.5" />
                    </span>
                    <span className="h-7 w-7 rounded-full bg-white/12 flex items-center justify-center text-white">
                      <Video className="h-3.5 w-3.5" />
                    </span>
                    <div className="flex items-end gap-0.5 h-3.5 px-1.5" aria-hidden="true">
                      {[45, 90, 65, 95, 60].map((pct, i) => (
                        <span
                          key={i}
                          style={{ height: `${pct}%` }}
                          className="w-0.5 rounded-full bg-[#C9B6FA] animate-pulse"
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

                {/* Conversation panel */}
                <div className="sm:col-span-5 flex flex-col rounded-[20px] bg-white border border-[#19172F]/[0.07] shadow-[0_1px_2px_rgba(25,23,47,0.04),0_12px_30px_-16px_rgba(113,56,232,0.28)] overflow-hidden">
                  <div className="flex items-center gap-3 px-4 py-3.5 border-b border-[#19172F]/[0.06]">
                    <span className="relative shrink-0">
                      <span className="h-9 w-9 rounded-full bg-gradient-to-br from-[#8A5CF2] to-[#5B27C9] flex items-center justify-center text-[13px] font-bold text-white shadow-sm shadow-[#7138E8]/30">
                        M
                      </span>
                      <span
                        role="img"
                        aria-label="Online"
                        className="absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full bg-[#20B98A] ring-2 ring-white"
                      />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="text-[13px] font-semibold text-[#19172F] leading-tight">MetaMate AI</div>
                      <div className="text-[11px] text-[#4A4766] leading-tight mt-0.5 truncate">Live demo agent</div>
                    </div>
                    <span className="rounded-md bg-[#F5C928]/20 px-1.5 py-0.5 text-[10px] font-bold tracking-wider text-[#7A5C00]">
                      AI
                    </span>
                  </div>

                  <div className="flex-1 px-4 pt-4 pb-3 space-y-3 bg-gradient-to-b from-[#F8F6FF] to-white">
                    <div>
                      <div className="rounded-2xl rounded-tl-md bg-white border border-[#E4DAFF] px-3.5 py-2.5 text-[13px] leading-[1.5] text-[#19172F] shadow-[0_1px_2px_rgba(25,23,47,0.04)]">
                        Hi! I&apos;m MetaMate. Want me to walk you through Orbit CRM live right now?
                      </div>
                      <div className="mt-1 pl-1 text-[10px] text-[#19172F]/50">MetaMate · just now</div>
                    </div>

                    <ul className="space-y-1.5">
                      <li className="flex items-center gap-2 text-[11.5px] text-[#4A4766]">
                        <span className="h-5 w-5 rounded-md bg-[#7138E8]/[0.08] flex items-center justify-center text-[#7138E8] shrink-0">
                          <MousePointer2 className="h-3 w-3" />
                        </span>
                        Drives the real CRM live
                      </li>
                      <li className="flex items-center gap-2 text-[11.5px] text-[#4A4766]">
                        <span className="h-5 w-5 rounded-md bg-[#7138E8]/[0.08] flex items-center justify-center text-[#7138E8] shrink-0">
                          <AudioLines className="h-3 w-3" />
                        </span>
                        Guided mouse &amp; voice
                      </li>
                    </ul>
                  </div>

                  <div className="px-4 pb-4 pt-1 space-y-1.5">
                    <button
                      type="button"
                      onClick={onTryLiveDemo}
                      className="mm-btn-primary group w-full h-10 rounded-xl pl-4 pr-1.5 text-[13px] font-semibold flex items-center justify-between"
                    >
                      Yes, show me
                      <span className="h-7 w-7 rounded-lg bg-white/15 flex items-center justify-center transition-transform group-hover:translate-x-0.5">
                        <ArrowRight className="h-3.5 w-3.5" />
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={onBookDemo}
                      className="w-full h-9 rounded-xl text-[12px] font-medium text-[#4A4766] hover:text-[#7138E8] hover:bg-[#7138E8]/[0.05] flex items-center justify-center gap-1.5 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7138E8]"
                    >
                      <CalendarClock className="h-3.5 w-3.5" />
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
