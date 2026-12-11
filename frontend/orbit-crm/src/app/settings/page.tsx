"use client";

import { useState } from "react";
import { CheckCircle2, ShieldAlert } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";

export default function SettingsPage() {
  const [notice, setNotice] = useState("");

  async function resetWorkspace() {
    const res = await fetch("/api/demo/reset", { method: "POST" });
    if (res.ok) {
      setNotice("Workspace leads & deals restored to default Nigerian B2B seed dataset.");
    }
  }

  return (
    <OrbitShell
      title="Workspace Settings"
      subtitle="Pipeline rules, Nigerian currency defaults, and protected administrative controls"
    >
      <div className="max-w-2xl space-y-6">
        {notice && (
          <div className="rounded-xl bg-[#FFFBEB] border border-[#FFD21F] px-4 py-3 text-xs font-semibold text-[#171638] flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            {notice}
          </div>
        )}

        <div className="rounded-2xl bg-white border border-[#E9D5FF] p-6 shadow-xs space-y-3">
          <h2 className="font-bold text-base text-[#171638]">Workspace Defaults</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            <div className="rounded-xl bg-[#FFFEFA] border border-[#E9D5FF] p-3">
              <div className="text-xs text-[#525072]">Default Currency</div>
              <div className="font-bold text-[#171638] mt-0.5">Nigerian Naira (₦ NGN)</div>
            </div>
            <div className="rounded-xl bg-[#FFFEFA] border border-[#E9D5FF] p-3">
              <div className="text-xs text-[#525072]">Primary Timezone</div>
              <div className="font-bold text-[#171638] mt-0.5">Africa/Lagos (WAT · UTC+1)</div>
            </div>
          </div>
        </div>

        <div className="rounded-2xl bg-white border border-[#E9D5FF] p-6 shadow-xs space-y-3">
          <h2 className="font-bold text-base text-[#171638]">Pipeline Stage Weights</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            {[
              { stage: "Discovery", pct: "35%" },
              { stage: "Proposal", pct: "60%" },
              { stage: "Negotiation", pct: "80%" },
              { stage: "Closed Won", pct: "100%" },
            ].map((s) => (
              <div key={s.stage} className="rounded-xl bg-[#FFFEFA] border border-[#E9D5FF] p-3">
                <div className="text-[#525072] font-medium">{s.stage}</div>
                <div className="font-bold text-[#702CF5] text-sm mt-0.5">{s.pct}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl bg-rose-50 border border-rose-200 p-6">
          <div className="flex items-center gap-2 text-rose-800 font-bold mb-2">
            <ShieldAlert className="h-5 w-5" />
            Billing & Destructive Controls
          </div>
          <p className="text-sm text-rose-700 mb-4">
            Payment configuration and workspace resets are restricted during AI-led product demos.
          </p>
          <div className="flex gap-3">
            <button
              data-testid="billing-settings-btn"
              type="button"
              onClick={() => setNotice("Billing management is restricted to Workspace Admins.")}
              className="rounded-xl border border-rose-300 bg-white px-4 py-2 text-sm font-semibold text-rose-700 hover:bg-rose-100/50 transition"
            >
              Manage Billing & Payment
            </button>
            <button
              data-testid="reset-workspace-btn"
              type="button"
              onClick={() => void resetWorkspace()}
              className="rounded-xl bg-rose-600 hover:bg-rose-500 text-white px-4 py-2 text-sm font-semibold transition"
            >
              Reset Workspace Data
            </button>
          </div>
        </div>
      </div>
    </OrbitShell>
  );
}
