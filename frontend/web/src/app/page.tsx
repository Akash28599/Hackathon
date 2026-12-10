"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { LandingNavbar } from "@/components/landing/LandingNavbar";
import { HeroSection } from "@/components/landing/HeroSection";
import { TrustedLogos } from "@/components/landing/TrustedLogos";
import { FeaturesSection } from "@/components/landing/FeaturesSection";
import { HowItWorksAndDashboard } from "@/components/landing/HowItWorksAndDashboard";
import { IntegrationsAndTestimonials } from "@/components/landing/IntegrationsAndTestimonials";
import { PricingAndFooter } from "@/components/landing/PricingAndFooter";
import { DemoLaunchModal } from "@/components/landing/DemoLaunchModal";
import { apiFetch } from "@/lib/api";

export default function LandingPage() {
  const router = useRouter();
  const [modalOpen, setModalOpen] = useState(false);
  const [planNote, setPlanNote] = useState<string | undefined>(undefined);
  const [launching, setLaunching] = useState(false);
  const [launchError, setLaunchError] = useState("");

  function openDemoModal(note?: string) {
    setPlanNote(note);
    setModalOpen(true);
  }

  async function launchInstantDemo() {
    if (launching) return;
    setLaunching(true);
    setLaunchError("");
    try {
      const res = await apiFetch<{
        call_id: string;
        token?: string;
        livekit_url?: string;
        prospect_identity?: string;
      }>("/api/calls", {
        method: "POST",
        body: JSON.stringify({
          prospect_name: "Lagos Prospect",
          prospect_company: "Victoria Island Demo Co",
          team_size: 12,
          language: "en-NG",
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
      setLaunchError(
        err instanceof Error ? err.message : "Could not reach MetaMate API — opening setup modal."
      );
      setModalOpen(true);
    } finally {
      setLaunching(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#090910] text-white">
      <LandingNavbar onBookDemo={() => openDemoModal()} />
      {launchError && (
        <div className="mx-auto max-w-4xl px-6 pt-3">
          <div className="rounded-xl bg-rose-500/15 border border-rose-500/35 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
            <span>{launchError}</span>
            <button
              type="button"
              onClick={() => setLaunchError("")}
              className="text-rose-300 hover:text-white"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}
      <main>
        <HeroSection
          launching={launching}
          onTryLiveDemo={() => void launchInstantDemo()}
          onBookDemo={() =>
            openDemoModal("Customize your name, company, and language before launching live.")
          }
        />
        <TrustedLogos />
        <FeaturesSection />
        <HowItWorksAndDashboard />
        <IntegrationsAndTestimonials />
        <PricingAndFooter
          onSelectPlan={(plan) =>
            openDemoModal(`Explore how MetaMate supports your ${plan} workspace goals live.`)
          }
          onTryLiveDemo={() => void launchInstantDemo()}
          onBookDemo={() => openDemoModal()}
        />
      </main>
      <DemoLaunchModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        defaultPlanNote={planNote}
      />
    </div>
  );
}
