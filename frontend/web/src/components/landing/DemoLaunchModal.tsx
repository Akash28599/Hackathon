"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Globe, Play, Sparkles, X } from "lucide-react";
import { apiFetch, LANGUAGES } from "@/lib/api";

interface DemoLaunchModalProps {
  open: boolean;
  onClose: () => void;
  defaultPlanNote?: string;
}

export function DemoLaunchModal({ open, onClose, defaultPlanNote }: DemoLaunchModalProps) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [teamSize, setTeamSize] = useState("");
  const [targetUrl, setTargetUrl] = useState("");
  const [language, setLanguage] = useState("en-IN");
  const [voiceGender, setVoiceGender] = useState<"default" | "female" | "male">("default");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  if (!open) return null;

  async function startDemo(e: React.FormEvent) {
    e.preventDefault();
    const cleanName = name.trim();
    const cleanCompany = company.trim();
    if (!cleanName || !cleanCompany) {
      setError("Please enter your name and company so MetaMate can tailor the demo.");
      return;
    }
    setStarting(true);
    setError("");
    try {
      const res = await apiFetch<{
        call_id: string;
        token?: string;
        livekit_url?: string;
        prospect_identity?: string;
      }>("/api/calls", {
        method: "POST",
        body: JSON.stringify({
          prospect_name: cleanName,
          prospect_company: cleanCompany,
          prospect_email: email.trim(),
          team_size: Number(teamSize) || null,
          language,
          voice_gender: voiceGender === "default" ? "" : voiceGender,
          target_url: targetUrl.trim(),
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
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Start a live MetaMate product demo"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-md p-4"
    >
      <div className="relative w-full max-w-lg rounded-3xl bg-[#11111B] border border-white/15 p-6 sm:p-7 shadow-[0_24px_80px_rgba(145,71,255,0.28)]">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close modal"
          className="absolute top-4 right-4 rounded-full p-1.5 text-[#A5A2B5] hover:text-white hover:bg-white/10 transition"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="flex items-center gap-2 text-xs font-medium text-[#C69AFF] mb-2">
          <Sparkles className="h-3.5 w-3.5" />
          Live AI Demo Room · Ready in Seconds
        </div>
        <h2 className="text-xl font-bold text-white">Start Your Interactive Walkthrough</h2>
        <p className="text-xs text-[#A5A2B5] mt-1">
          {defaultPlanNote ||
            "MetaMate launches a live Orbit CRM browser, talks in your language, and invites a human specialist whenever needed."}
        </p>

        <form onSubmit={startDemo} className="space-y-4 mt-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="demo-name" className="block text-xs font-medium text-[#A5A2B5] mb-1">
                Your Name
              </label>
              <input
                id="demo-name"
                data-testid="demo-name"
                required
                autoComplete="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Tunde Bakare"
                className="w-full rounded-xl bg-[#090910] border border-white/10 px-3.5 py-2.5 text-sm text-white placeholder:text-[#A5A2B5]/50 focus:border-[#9147FF] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="demo-company" className="block text-xs font-medium text-[#A5A2B5] mb-1">
                Company
              </label>
              <input
                id="demo-company"
                data-testid="demo-company"
                required
                autoComplete="organization"
                value={company}
                onChange={(e) => setCompany(e.target.value)}
                placeholder="e.g. Eko Logistics"
                className="w-full rounded-xl bg-[#090910] border border-white/10 px-3.5 py-2.5 text-sm text-white placeholder:text-[#A5A2B5]/50 focus:border-[#9147FF] focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-[#A5A2B5] mb-1">
                Work Email (optional)
              </label>
              <input
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="tunde@ekologistics.example"
                className="w-full rounded-xl bg-[#090910] border border-white/10 px-3.5 py-2.5 text-sm text-white placeholder:text-[#A5A2B5]/50 focus:border-[#9147FF] focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#A5A2B5] mb-1">Team Size</label>
              <input
                type="number"
                min={1}
                max={500}
                value={teamSize}
                placeholder="e.g. 12"
                onChange={(e) => setTeamSize(e.target.value)}
                className="w-full rounded-xl bg-[#090910] border border-white/10 px-3.5 py-2.5 text-sm text-white focus:border-[#9147FF] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-[#A5A2B5] mb-1">
              Website or Product URL to Demo (optional — defaults to Orbit CRM)
            </label>
            <input
              type="url"
              data-testid="launch-target-url-input"
              value={targetUrl}
              onChange={(e) => setTargetUrl(e.target.value)}
              placeholder="e.g. https://linear.app or leave blank for Orbit CRM"
              className="w-full rounded-xl bg-[#090910] border border-white/10 px-3.5 py-2.5 text-sm text-white placeholder:text-[#A5A2B5]/50 focus:border-[#9147FF] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[#A5A2B5] mb-1.5 flex items-center gap-1.5">
              <Globe className="h-3.5 w-3.5 text-[#C69AFF]" />
              Preferred Language
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {LANGUAGES.map((lang) => (
                <button
                  key={lang.code}
                  type="button"
                  onClick={() => setLanguage(lang.code)}
                  className={`px-3 py-2 rounded-xl border text-xs font-medium text-left flex items-center justify-between transition ${
                    language === lang.code
                      ? "bg-[#9147FF]/25 border-[#9147FF] text-white"
                      : "bg-[#171722] border-white/10 text-[#A5A2B5] hover:border-white/25"
                  }`}
                >
                  <span>{lang.label}</span>
                  {lang.beta && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-white/5 text-[#A5A2B5]">
                      beta
                    </span>
                  )}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-[#A5A2B5] mb-1.5">AI Agent Voice</label>
            <div className="grid grid-cols-3 gap-2">
              {(["default", "female", "male"] as const).map((g) => (
                <button
                  key={g}
                  type="button"
                  data-testid={`launch-voice-${g}`}
                  onClick={() => setVoiceGender(g)}
                  className={`px-3 py-2 rounded-xl border text-xs font-medium text-left transition ${
                    voiceGender === g
                      ? "bg-[#9147FF]/25 border-[#9147FF] text-white"
                      : "bg-[#171722] border-white/10 text-[#A5A2B5] hover:border-white/25"
                  }`}
                >
                  {g === "default" ? "Team Default" : g === "female" ? "Female Voice" : "Male Voice"}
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
            data-testid="launch-live-demo-submit"
            className="w-full rounded-xl bg-gradient-to-r from-[#9147FF] to-[#C69AFF] hover:opacity-95 text-white font-semibold py-3 px-5 text-sm flex items-center justify-center gap-2 shadow-lg shadow-[#9147FF]/30 transition disabled:opacity-60"
          >
            <Play className="h-4 w-4 fill-current" />
            {starting ? "Launching live browser & AI voice..." : "Launch Live Demo Room"}
            <ArrowRight className="h-4 w-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
