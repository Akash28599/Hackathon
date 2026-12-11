"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown, Menu, X } from "lucide-react";

const DROPDOWNS: Record<string, Array<{ label: string; desc: string; href: string }>> = {
  Product: [
    { label: "Live Demo Room", desc: "Real Playwright browser + voice walkthrough", href: "#hero" },
    { label: "Zero-Setup Crawler", desc: "Paste any URL to map features in 3D", href: "/setup" },
    { label: "Revenue Analytics", desc: "Buying intent, objections & ROI telemetry", href: "/analytics" },
  ],
  Solutions: [
    { label: "Interactive Product Demos", desc: "24/7 autonomous product tours", href: "#features" },
    { label: "Human-in-the-Loop Sales", desc: "Instant Slack & Calendar handoff", href: "/team" },
    { label: "Multilingual Selling", desc: "English, Pidgin, Yorùbá, Hausa, Igbo & Hindi", href: "#how-it-works" },
  ],
  Resources: [
    { label: "Integrations", desc: "Slack, Calendar & Custom APIs (CRM sync coming soon)", href: "#integrations" },
    { label: "Customer Stories", desc: "Illustrative Nigerian team scenarios", href: "#testimonials" },
    { label: "Workspace Setup", desc: "Configure credentials & routing rules", href: "/setup" },
  ],
};

export function LandingNavbar() {
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-[#19172F]/[0.05] bg-[#FDFCFF]/80 backdrop-blur-xl">
      <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
        {/* Brand */}
        <Link href="/" className="flex items-center gap-2.5 group">
          <span className="h-9 w-9 rounded-xl bg-white border border-[#E9D5FF] flex items-center justify-center shadow-sm shadow-[#7138E8]/10">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="12" cy="12" r="7" stroke="#7138E8" strokeWidth="1.9" />
              <circle cx="12" cy="12" r="3" fill="#7138E8" />
              <path d="M12 2v3M12 19v3M2 12h3M19 12h3" stroke="#7138E8" strokeWidth="1.7" strokeLinecap="round" />
            </svg>
          </span>
          <span className="text-lg font-bold tracking-tight text-[#19172F]">MetaMate</span>
        </Link>

        {/* Center Nav */}
        <nav className="hidden md:flex items-center gap-1" aria-label="Primary navigation">
          {Object.entries(DROPDOWNS).map(([key, items]) => (
            <div
              key={key}
              className="relative"
              onMouseEnter={() => setOpenMenu(key)}
              onMouseLeave={() => setOpenMenu(null)}
            >
              <button
                type="button"
                onClick={() => setOpenMenu(openMenu === key ? null : key)}
                className="px-3.5 py-2 rounded-lg text-sm font-medium text-[#19172F]/80 hover:text-[#7138E8] flex items-center gap-1 transition"
              >
                {key}
                <ChevronDown className="h-3.5 w-3.5 opacity-70" />
              </button>
              {openMenu === key && (
                <div className="absolute left-0 top-full pt-2 w-72">
                  <div className="rounded-2xl bg-white border border-[#E9D5FF] p-2 shadow-xl shadow-[#19172F]/10">
                    {items.map((item) => (
                      <Link
                        key={item.label}
                        href={item.href}
                        onClick={() => setOpenMenu(null)}
                        className="block rounded-xl px-3.5 py-2.5 hover:bg-[#F8F6FF] transition"
                      >
                        <div className="text-sm font-semibold text-[#19172F]">{item.label}</div>
                        <div className="text-xs text-[#4A4766] mt-0.5">{item.desc}</div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
          <a
            href="#pricing"
            className="px-3.5 py-2 rounded-lg text-sm font-medium text-[#19172F]/80 hover:text-[#7138E8] transition"
          >
            Pricing
          </a>
        </nav>

        {/* Right CTAs */}
        <div className="hidden md:flex items-center gap-3">
          <Link
            href="/login"
            className="px-3.5 py-2 rounded-lg text-sm font-medium text-[#19172F] hover:text-[#7138E8] transition"
          >
            Login
          </Link>
        </div>

        {/* Mobile menu toggle */}
        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          aria-label="Toggle menu"
          className="md:hidden rounded-lg p-2 text-[#19172F]/80 hover:text-[#7138E8] hover:bg-[#E9D5FF]/35"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-[#19172F]/[0.08] bg-white px-6 py-4 space-y-3">
          <a href="#features" onClick={() => setMobileOpen(false)} className="block text-sm font-medium text-[#19172F]/80 hover:text-[#7138E8]">
            Product &amp; Features
          </a>
          <a href="#how-it-works" onClick={() => setMobileOpen(false)} className="block text-sm font-medium text-[#19172F]/80 hover:text-[#7138E8]">
            How It Works
          </a>
          <a href="#integrations" onClick={() => setMobileOpen(false)} className="block text-sm font-medium text-[#19172F]/80 hover:text-[#7138E8]">
            Integrations
          </a>
          <a href="#pricing" onClick={() => setMobileOpen(false)} className="block text-sm font-medium text-[#19172F]/80 hover:text-[#7138E8]">
            Pricing
          </a>
          <div className="pt-2 flex items-center gap-3">
            <Link href="/login" className="text-sm font-medium text-[#19172F] hover:text-[#7138E8]">
              Login
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
