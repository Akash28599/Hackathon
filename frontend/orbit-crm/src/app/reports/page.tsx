"use client";

import { useState } from "react";
import { Download } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";

const MONTHLY_NGN = [
  { month: "Jul", valueM: 28 },
  { month: "Aug", valueM: 34 },
  { month: "Sep", valueM: 41 },
  { month: "Oct", valueM: 46 },
  { month: "Nov", valueM: 53 },
  { month: "Dec", valueM: 61 },
];

export default function ReportsPage() {
  const [exported, setExported] = useState(false);

  return (
    <OrbitShell
      title="Revenue & Conversion Reports"
      subtitle="Monthly Naira forecast, regional branch rollup (Lagos/Abuja/PH), and CSV export"
    >
      <div className="flex justify-end mb-5">
        <button
          data-testid="export-reports-btn"
          type="button"
          onClick={() => setExported(true)}
          className="rounded-lg bg-violet-600 hover:bg-violet-500 text-white px-4 py-2 text-sm font-medium flex items-center gap-2"
        >
          <Download className="h-4 w-4" />
          Export CSV
        </button>
      </div>

      {exported && (
        <div className="mb-5 rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-3 text-sm text-emerald-800">
          Exported `orbit-revenue-forecast-ngn.csv` (6 months, Naira branch breakdown).
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <h2 className="font-semibold text-base text-slate-900 mb-6">Monthly Pipeline Forecast (₦ Millions)</h2>
          <div className="flex items-end gap-4 h-56 pt-4">
            {MONTHLY_NGN.map((item) => (
              <div key={item.month} className="flex-1 flex flex-col items-center gap-2 h-full justify-end">
                <div className="text-xs font-semibold text-slate-700">₦{item.valueM}M</div>
                <div
                  className="w-full rounded-t-lg bg-violet-600 transition-all"
                  style={{ height: `${Math.round((item.valueM / 65) * 100)}%` }}
                />
                <div className="text-xs text-slate-500">{item.month}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <h2 className="font-semibold text-base text-slate-900 mb-4">Regional Branch Breakdown</h2>
          <div className="space-y-4">
            {[
              { branch: "Lagos Mainland & Island", amount: "₦31,400,000", share: "65%" },
              { branch: "Abuja FCT Enterprise", amount: "₦10,950,000", share: "22%" },
              { branch: "Port Harcourt & Kano", amount: "₦6,250,000", share: "13%" },
            ].map((row) => (
              <div key={row.branch}>
                <div className="flex justify-between text-sm mb-1">
                  <span className="font-medium text-slate-800">{row.branch}</span>
                  <span className="font-semibold text-slate-900">{row.amount}</span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-100 overflow-hidden">
                  <div className="h-full bg-violet-600 rounded-full" style={{ width: row.share }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </OrbitShell>
  );
}
