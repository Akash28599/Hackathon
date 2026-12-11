"use client";

import { useState } from "react";
import { LandingNavbar } from "@/components/landing/LandingNavbar";
import { HeroSection } from "@/components/landing/HeroSection";
import { TrustedLogos } from "@/components/landing/TrustedLogos";
import { FeaturesSection } from "@/components/landing/FeaturesSection";
import { HowItWorksAndDashboard } from "@/components/landing/HowItWorksAndDashboard";
import { IntegrationsAndTestimonials } from "@/components/landing/IntegrationsAndTestimonials";
import { PricingAndFooter } from "@/components/landing/PricingAndFooter";
import { DemoLaunchModal } from "@/components/landing/DemoLaunchModal";

export default function LandingPage() {
  const [modalOpen, setModalOpen] = useState(false);
  const [planNote, setPlanNote] = useState<string | undefined>(undefined);

  // Every demo starts from the details form so the agent knows the real prospect + company
  function openDemoModal(note?: string) {
    setPlanNote(note);
    setModalOpen(true);
  }

  return (
    <div className="min-h-screen bg-[#FFFEFA] text-[#171638]">
      <LandingNavbar onBookDemo={() => openDemoModal()} />
      <main>
        <HeroSection
          onTryLiveDemo={() => openDemoModal()}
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
          onTryLiveDemo={() => openDemoModal()}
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
