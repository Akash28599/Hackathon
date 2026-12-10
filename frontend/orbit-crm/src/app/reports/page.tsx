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
  const [selectedMonth, setSelectedMonth] = useState<(typeof MONTHLY_NGN)[number] | null>(null);

  return (
    <OrbitShell
      title="Revenue & Conversion Reports"
      subtitle="Monthly Naira forecast, regional branch rollup (Lagos/Abuja/PH), and CSV export"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="min-h-6">
          {selectedMonth && (
            <span className="inline-flex items-center rounded-full bg-violet-50 border border-violet-200 px-3 py-1 text-xs font-medium text-violet-800">
              {selectedMonth.month} Pipeline Forecast: ₦{selectedMonth.valueM},000,000
            </span>
          )}
        </div>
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
            {MONTHLY_NGN.map((item) => {
              const active = selectedMonth?.month === item.month;
              return (
                <button
                  key={item.month}
                  type="button"
                  data-testid={`report-month-${item.month.toLowerCase()}`}
                  aria-label={`${item.month} month forecast ₦${item.valueM}M`}
                  onClick={() => setSelectedMonth(item)}
                  className={`flex-1 flex flex-col items-center gap-2 h-full justify-end rounded-lg px-1 py-1 transition ${
                    active ? "ring-2 ring-violet-500 bg-violet-50/70" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="text-xs font-semibold text-slate-700">₦{item.valueM}M</div>
                  <div
                    className={`w-full rounded-t-lg transition-all ${
                      active ? "bg-violet-700" : "bg-violet-600"
                    }`}
                    style={{ height: `${Math.round((item.valueM / 65) * 100)}%` }}
                  />
                  <div className="text-xs font-medium text-slate-600">{item.month}</div>
                </button>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <h2 className="font-semibold text-base text-slate-900 mb-4">Regional Branch Breakdown</h2>
          <div className="space-y-4">
            {[
              { id: "lagos", branch: "Lagos Mainland & Island", amount: "₦31,400,000", share: "65%" },
              { id: "abuja", branch: "Abuja FCT Enterprise", amount: "₦10,950,000", share: "22%" },
              { id: "ph", branch: "Port Harcourt & Kano", amount: "₦6,250,000", share: "13%" },
            ].map((row) => (
              <div
                key={row.branch}
                data-testid={`report-branch-${row.id}`}
                aria-label={`${row.branch} ${row.amount} (${row.share})`}
              >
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
