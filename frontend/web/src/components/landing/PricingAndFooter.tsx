"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, Play } from "lucide-react";

interface PricingAndFooterProps {
  onSelectPlan: (planName: string) => void;
  onTryLiveDemo: () => void;
  onBookDemo: () => void;
}

const PLANS = [
  {
    name: "Starter",
    subtitle: "For early revenue teams validating self-serve demos",
    configurableLabel: "Configurable per workspace",
    recommended: false,
    features: ["Basic AI agent", "Limited demo sessions", "Basic analytics"],
    cta: "Start with Starter",
  },
  {
    name: "Growth",
    subtitle: "For scaling B2B sales teams with live human handoff",
    configurableLabel: "Configurable per seat & session volume",
    recommended: true,
    features: [
      "Multiple AI agents (MetaMate + Ava)",
      "CRM integrations & Calendar routing",
      "Advanced analytics & proposals",
      "Multilingual support (EN-NG, Pidgin, YO, HA, IG, HI)",
    ],
    cta: "Launch Growth Demo",
  },
  {
    name: "Enterprise",
    subtitle: "For multi-region deployments and custom workflows",
    configurableLabel: "Custom deployment",
    recommended: false,
    features: [
      "Custom AI agents",
      "Unlimited sessions",
      "Dedicated support",
      "Advanced security & guardrails",
      "Custom integrations",
    ],
    cta: "Talk to Sales",
  },
];

export function PricingAndFooter({
  onSelectPlan,
  onTryLiveDemo,
  onBookDemo,
}: PricingAndFooterProps) {
  const [currency, setCurrency] = useState<"NGN" | "USD">("NGN");

  return (
    <>
      {/* Section 10: Pricing */}
      {/* <section id="pricing" className="py-20 lg:py-24 max-w-7xl mx-auto px-6">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 mb-12">
          <div>
            <div className="inline-flex items-center rounded-full bg-[#FFD21F]/25 border border-[#FFD21F] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.16em] text-[#171638] mb-3">
              PRICING
            </div>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-[#171638]">
              Choose a plan that scales with you
            </h2>
            <p className="text-sm text-[#525072] mt-2">
              Flexible workspace deployment tiers configured to your demo volume and currency ({currency}).
            </p>
          </div>

          <div className="inline-flex items-center rounded-full bg-white border border-[#171638]/12 p-1 self-start shadow-xs">
            {(["NGN", "USD"] as const).map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setCurrency(c)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-semibold transition ${
                  currency === c
                    ? "bg-[#702CF5] text-white"
                    : "text-[#525072] hover:text-[#171638]"
                }`}
              >
                {c === "NGN" ? "NGN (₦) Workspace" : "USD ($) Global"}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {PLANS.map((plan) => (
            <div
              key={plan.name}
              className={`relative rounded-3xl p-7 flex flex-col justify-between transition ${
                plan.recommended
                  ? "bg-white border-2 border-[#702CF5] shadow-[0_20px_60px_rgba(112,44,245,0.16)]"
                  : "bg-white border border-[#171638]/10 hover:border-[#702CF5]/40 shadow-sm"
              }`}
            >
              {plan.recommended && (
                <span className="absolute -top-3 right-6 rounded-full bg-[#FFD21F] border border-[#171638]/10 px-3 py-1 text-[11px] font-bold text-[#171638] shadow-sm">
                  Recommended
                </span>
              )}

              <div>
                <h3 className="text-lg font-bold text-[#171638]">{plan.name}</h3>
                <p className="text-xs text-[#525072] mt-1">{plan.subtitle}</p>
                <div className="mt-5 pb-5 border-b border-[#171638]/[0.08]">
                  <div className="text-2xl font-bold text-[#171638]">{plan.configurableLabel}</div>
                  <div className="text-[11px] font-semibold text-[#702CF5] mt-1">
                    {currency === "NGN" ? "Billed in Naira (₦)" : "Billed in USD ($)"} · Configure in Setup
                  </div>
                </div>

                <ul className="space-y-3 mt-5">
                  {plan.features.map((feat) => (
                    <li key={feat} className="flex items-start gap-2.5 text-sm text-[#171638]/85">
                      <Check className="h-4 w-4 text-[#702CF5] shrink-0 mt-0.5" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <button
                type="button"
                onClick={() => onSelectPlan(plan.name)}
                className={`mt-8 w-full rounded-full py-3 px-4 text-sm font-semibold transition ${
                  plan.recommended
                    ? "bg-[#702CF5] hover:bg-[#5E22D4] text-white shadow-lg shadow-[#702CF5]/25"
                    : "bg-[#F8F5FF] border border-[#E9D5FF] text-[#171638] hover:bg-[#E9D5FF]/60"
                }`}
              >
                {plan.cta}
              </button>
            </div>
          ))}
        </div>
      </section> */}

      {/* Section 11: Final CTA */}
      <section className="py-12 px-6 max-w-7xl mx-auto">
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-[#5D1FE0] via-[#702CF5] to-[#8C52FF] px-6 py-12 sm:px-12 sm:py-16 text-center shadow-[0_24px_70px_rgba(112,44,245,0.28)]">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 h-64 w-[520px] rounded-full bg-[#FFD21F]/25 blur-3xl"
          />
          <div className="relative max-w-2xl mx-auto space-y-5">
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
              Ready to transform your sales experience?
            </h2>
            <p className="text-sm sm:text-base text-[#E9D5FF]">
              Give every prospect an intelligent product experience, whenever they need it.
            </p>
            <div className="flex flex-wrap items-center justify-center gap-3.5 pt-2">
              <button
                type="button"
                onClick={onTryLiveDemo}
                className="px-6 py-3 rounded-full bg-[#FFD21F] text-[#171638] hover:bg-[#FFE055] text-sm font-bold flex items-center gap-2 transition shadow-lg"
              >
                <Play className="h-4 w-4 fill-current" />
                Try Live Demo
              </button>
              <button
                type="button"
                onClick={onBookDemo}
                className="px-6 py-3 rounded-full bg-white hover:bg-[#F8F5FF] text-[#171638] text-sm font-semibold flex items-center gap-2 transition shadow-md"
              >
                Book a Demo
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Section 12: Footer */}
      <footer className="mt-12 border-t border-[#171638]/[0.08] bg-white py-12">
        <div className="max-w-7xl mx-auto px-6 grid grid-cols-2 md:grid-cols-6 gap-8 text-sm">
          <div className="col-span-2 space-y-3">
            <div className="flex items-center gap-2.5">
              <span className="h-8 w-8 rounded-lg bg-[#702CF5] flex items-center justify-center text-xs font-bold text-white">
                M
              </span>
              <span className="font-bold text-[#171638] text-base">MetaMate</span>
            </div>
            <p className="text-xs text-[#525072] max-w-xs leading-relaxed">
              Contextual, conversational, human-in-the-loop AI video demo specialist built for real
              products and fast revenue teams.
            </p>
          </div>

          <div className="space-y-2.5">
            <div className="text-xs font-bold text-[#171638] uppercase tracking-wider">Product</div>
            <div className="flex flex-col gap-2 text-xs text-[#525072]">
              <a href="#features" className="hover:text-[#702CF5]">Features</a>
              <Link href="/setup" className="hover:text-[#702CF5]">Setup Crawler</Link>
              <Link href="/analytics" className="hover:text-[#702CF5]">Analytics</Link>
            </div>
          </div>

          <div className="space-y-2.5">
            <div className="text-xs font-bold text-[#171638] uppercase tracking-wider">Solutions</div>
            <div className="flex flex-col gap-2 text-xs text-[#525072]">
              <a href="#how-it-works" className="hover:text-[#702CF5]">How It Works</a>
              <Link href="/team" className="hover:text-[#702CF5]">Human Handoff</Link>
              <a href="#integrations" className="hover:text-[#702CF5]">Integrations</a>
            </div>
          </div>

          <div className="space-y-2.5">
            <div className="text-xs font-bold text-[#171638] uppercase tracking-wider">Resources</div>
            <div className="flex flex-col gap-2 text-xs text-[#525072]">
              <a href="#testimonials" className="hover:text-[#702CF5]">Case Scenarios</a>
              <a href="#pricing" className="hover:text-[#702CF5]">Pricing</a>
              <Link href="/setup" className="hover:text-[#702CF5]">Knowledge Map</Link>
            </div>
          </div>

          <div className="space-y-2.5">
            <div className="text-xs font-bold text-[#171638] uppercase tracking-wider">Company</div>
            <div className="flex flex-col gap-2 text-xs text-[#525072]">
              <a href="#hero" className="hover:text-[#702CF5]">Privacy Policy</a>
              <a href="#hero" className="hover:text-[#702CF5]">Terms of Service</a>
              <a href="mailto:hello@metamate.example" className="hover:text-[#702CF5]">Contact</a>
            </div>
          </div>
        </div>

        <div className="max-w-7xl mx-auto px-6 mt-10 pt-6 border-t border-[#171638]/[0.07] flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-[#525072]">
          <span>© 2026 MetaMate AI. Fictional demo data only.</span>
          <div className="flex items-center gap-5">
            <a href="#hero" className="hover:text-[#702CF5]">GitHub</a>
            <a href="#hero" className="hover:text-[#702CF5]">X / Twitter</a>
            <a href="#hero" className="hover:text-[#702CF5]">LinkedIn</a>
          </div>
        </div>
      </footer>
    </>
  );
}
