"use client";

import { ShieldAlert } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";

export default function SettingsPage() {
  return (
    <OrbitShell
      title="Workspace Settings"
      subtitle="Protected administrative controls (guarded against automated demo actions)"
    >
      <div className="max-w-2xl space-y-6">
        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <h2 className="font-semibold text-base text-slate-900 mb-2">Workspace Defaults</h2>
          <p className="text-sm text-slate-600 mb-4">
            Currency: Nigerian Naira (₦ NGN) · Timezone: Africa/Lagos (WAT)
          </p>
        </div>

        <div className="rounded-xl bg-rose-50 border border-rose-200 p-6">
          <div className="flex items-center gap-2 text-rose-800 font-semibold mb-2">
            <ShieldAlert className="h-5 w-5" />
            Billing & Destructive Controls
          </div>
          <p className="text-sm text-rose-700 mb-4">
            Payment configuration and workspace deletion are restricted during AI-led product demos.
          </p>
          <div className="flex gap-3">
            <button
              data-testid="billing-settings-btn"
              type="button"
              className="rounded-lg border border-rose-300 bg-white px-4 py-2 text-sm font-medium text-rose-700"
            >
              Manage Billing & Payment
            </button>
            <button
              data-testid="reset-workspace-btn"
              type="button"
              className="rounded-lg bg-rose-600 text-white px-4 py-2 text-sm font-medium"
            >
              Reset Workspace Data
            </button>
          </div>
        </div>
      </div>
    </OrbitShell>
  );
}
