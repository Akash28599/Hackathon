"use client";

import { useEffect, useState } from "react";
import { LandingNavbar } from "@/components/landing/LandingNavbar";
import { HeroSection } from "@/components/landing/HeroSection";
import { DemoLaunchModal } from "@/components/landing/DemoLaunchModal";

export default function LandingPage() {
  const [modalOpen, setModalOpen] = useState(false);
  const [planNote, setPlanNote] = useState<string | undefined>(undefined);

  // Hide the scrollbar only while the landing page is mounted
  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("mm-no-scrollbar");
    return () => root.classList.remove("mm-no-scrollbar");
  }, []);

  // Every demo starts from the details form so the agent knows the real prospect + company
  function openDemoModal(note?: string) {
    setPlanNote(note);
    setModalOpen(true);
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#F8F6FF] text-[#19172F]">
      <LandingNavbar />
      {/* Hero fills the rest of the viewport (single-screen landing) */}
      <main className="flex-1 flex flex-col [&>section]:flex-1 [&>section]:flex [&>section]:flex-col [&>section]:justify-center">
        <HeroSection
          onTryLiveDemo={() => openDemoModal()}
          onBookDemo={() =>
            openDemoModal("Customize your name, company, and language before launching live.")
          }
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
