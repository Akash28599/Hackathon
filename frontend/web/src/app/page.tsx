"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Globe, Play, ShieldCheck, Sparkles, Users } from "lucide-react";
import { AppNav } from "@/components/AppNav";
import { MetaMateOrb } from "@/components/orb/MetaMateOrb";
import { apiFetch, LANGUAGES } from "@/lib/api";

export default function LandingPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [teamSize, setTeamSize] = useState("12");
  const [language, setLanguage] = useState("en-NG");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  async function startDemo(e: React.FormEvent) {
    e.preventDefault();
    setStarting(true);
    setError("");
    try {
      const res = await apiFetch<{
        call_id: string;
        token?: string;
        livekit_url?: string;
        prospect_identity?: string;
        mode?: string;
      }>("/api/calls", {
        method: "POST",
        body: JSON.stringify({
          prospect_name: name || "Lagos Prospect",
          company: company,
          prospect_company: company || "Victoria Island Demo Co",
          prospect_email: email,
          team_size: Number(teamSize) || 12,
          language,
          start_browser: true,
        }),
      });
      if (res.token && res.livekit_url) {
        sessionStorage.setItem(
          `metamate_lk_${res.call_id}`,
          JSON.stringify({
            token: res.token,
            url: res.livekit_url,
            identity: res.prospect_identity ?? "",
          })
        );
      }
      router.push(`/call/${res.call_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start demo room");
    } finally {
      setStarting(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#171717] text-zinc-100">
      <AppNav />

      <main className="max-w-7xl mx-auto px-6 py-12 lg:py-20 grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
        <div className="lg:col-span-6 space-y-7">
          <div className="inline-flex items-center gap-2 rounded-full bg-[#FFF21A]/10 border border-[#FFF21A]/35 px-3.5 py-1.5 text-xs font-medium text-[#FFF21A]">
            <span className="h-2 w-2 rounded-full bg-[#FFF21A] animate-pulse" />
            Available 24/7 · Sub-second Live Walkthroughs
          </div>

          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-white leading-[1.1]">
            An AI demo specialist that{" "}
            <span className="bg-gradient-to-r from-[#FFF21A] via-[#d8b4fe] to-[#A66BFF] bg-clip-text text-transparent">
              drives your real product
            </span>{" "}
            and teams up with humans.
          </h1>

          <p className="text-base sm:text-lg text-zinc-400 leading-relaxed max-w-xl">
            No slides. No waiting days for a sales calendar. MetaMate shares its screen, logs in
            securely to Orbit CRM, walks prospects through workflows in Nigerian English, Pidgin,
            Yorùbá, Hausa, Igbo, or Hindi, and brings your human specialist into the same call when
            judgement matters.
          </p>

          <div className="grid grid-cols-3 gap-4 pt-2 max-w-lg">
            <div className="rounded-xl bg-zinc-900/70 border border-zinc-800 p-3.5">
              <Sparkles className="h-4 w-4 text-violet-400 mb-1.5" />
              <div className="text-xs font-semibold text-zinc-100">Live Browser</div>
              <div className="text-[11px] text-zinc-400 mt-0.5">Real Playwright UI + highlights</div>
            </div>
            <div className="rounded-xl bg-zinc-900/70 border border-zinc-800 p-3.5">
              <Users className="h-4 w-4 text-teal-400 mb-1.5" />
              <div className="text-xs font-semibold text-zinc-100">Human-in-Loop</div>
              <div className="text-[11px] text-zinc-400 mt-0.5">Slack & Calendar warm handoff</div>
            </div>
            <div className="rounded-xl bg-zinc-900/70 border border-zinc-800 p-3.5">
              <ShieldCheck className="h-4 w-4 text-emerald-400 mb-1.5" />
              <div className="text-xs font-semibold text-zinc-100">Honest Selling</div>
              <div className="text-[11px] text-zinc-400 mt-0.5">Approved facts + guardrails</div>
            </div>
          </div>
        </div>

        <div className="lg:col-span-6">
          <div className="rounded-3xl bg-[#1f1f23] border border-white/10 p-7 sm:p-8 shadow-2xl shadow-[#A66BFF]/15">
            <div className="flex flex-col items-center mb-6">
              <MetaMateOrb state="idle" persona="metamate" className="h-44 w-44" />
              <p className="text-xs text-zinc-400 text-center max-w-sm mt-1">
                &ldquo;Hi, I&apos;m MetaMate, an AI assistant. Tell me what you&apos;d like to
                achieve and I&apos;ll show you how Orbit does it.&rdquo;
              </p>
            </div>

            <form onSubmit={startDemo} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1">
                    Your Name (optional)
                  </label>
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Tunde Bakare"
                    className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3.5 py-2.5 text-sm text-white focus:border-violet-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1">
                    Company (optional)
                  </label>
                  <input
                    value={company}
                    onChange={(e) => setCompany(e.target.value)}
                    placeholder="e.g. Eko Logistics Ltd"
                    className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3.5 py-2.5 text-sm text-white focus:border-violet-500 focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1">
                    Work Email (optional)
                  </label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="tunde@ekologistics.example"
                    className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3.5 py-2.5 text-sm text-white focus:border-violet-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1">Team Size</label>
                  <input
                    type="number"
                    min={1}
                    max={500}
                    value={teamSize}
                    onChange={(e) => setTeamSize(e.target.value)}
                    className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3.5 py-2.5 text-sm text-white focus:border-violet-500 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-400 mb-1.5 flex items-center gap-1.5">
                  <Globe className="h-3.5 w-3.5 text-violet-400" />
                  Preferred Demo Language
                </label>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {LANGUAGES.map((lang) => (
                    <button
                      key={lang.code}
                      type="button"
                      onClick={() => setLanguage(lang.code)}
                      className={`px-3 py-2 rounded-xl border text-xs font-medium text-left flex items-center justify-between transition ${
                        language === lang.code
                          ? "bg-[#A66BFF]/20 border-[#A66BFF] text-white"
                          : "bg-[#171717] border-white/10 text-zinc-400 hover:border-white/25"
                      }`}
                    >
                      <span>{lang.label}</span>
                      {lang.beta && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-400">
                          beta
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              </div>

              {error && (
                <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3.5 py-2 text-xs text-rose-300">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={starting}
                data-testid="start-live-demo-btn"
                className="w-full rounded-xl bg-[#FFF21A] hover:bg-[#f2e400] text-[#171717] font-bold py-3.5 px-5 text-sm flex items-center justify-center gap-2.5 shadow-lg shadow-[#FFF21A]/20 transition disabled:opacity-60"
              >
                <Play className="h-4 w-4 fill-current" />
                {starting ? "Spinning up live product room..." : "Start live demo"}
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>
      </main>
    </div>
  );
}
