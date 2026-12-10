"use client";

import { useEffect, useState } from "react";
import { OrbitShell } from "@/components/OrbitShell";
import type { Deal, Lead } from "@/lib/store";

export default function DashboardPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);

  useEffect(() => {
    void Promise.all([
      fetch("/api/leads").then((r) => r.json()),
      fetch("/api/deals").then((r) => r.json()),
    ]).then(([leadsData, dealsData]) => {
      setLeads(leadsData.leads ?? []);
      setDeals(dealsData.deals ?? []);
    });
  }, []);

  const totalPipeline = deals.reduce((sum, d) => sum + d.valueNgn, 0);
  const wonRevenue = deals.filter((d) => d.stage === "Closed Won").reduce((sum, d) => sum + d.valueNgn, 0);

  return (
    <OrbitShell
      title="Revenue Dashboard"
      subtitle="Live Nigerian B2B sales pipeline, rep velocity, and closed Naira revenue"
    >
      <div className="grid grid-cols-1 md:grid-cols-4 gap-5 mb-8">
        <div data-testid="kpi-pipeline" className="rounded-xl bg-white border border-slate-200 p-5">
          <div className="text-xs font-medium text-slate-500">Active Pipeline</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">₦{(totalPipeline / 1_000_000).toFixed(1)}M</div>
          <div className="text-xs text-emerald-600 mt-1">{deals.length} active deals</div>
        </div>
        <div data-testid="kpi-won" className="rounded-xl bg-white border border-slate-200 p-5">
          <div className="text-xs font-medium text-slate-500">Closed Won (MTD)</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">₦{(wonRevenue / 1_000_000).toFixed(2)}M</div>
          <div className="text-xs text-slate-500 mt-1">WAT Fiscal Q4</div>
        </div>
        <div data-testid="kpi-leads" className="rounded-xl bg-white border border-slate-200 p-5">
          <div className="text-xs font-medium text-slate-500">Inbound Leads</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{leads.length}</div>
          <div className="text-xs text-violet-600 mt-1">Lagos, Abuja, Kano & PH</div>
        </div>
        <div data-testid="kpi-velocity" className="rounded-xl bg-white border border-slate-200 p-5">
          <div className="text-xs font-medium text-slate-500">Avg Demo-to-Close</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">11 days</div>
          <div className="text-xs text-emerald-600 mt-1">4 hrs/rep saved weekly</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <h2 className="text-base font-semibold text-slate-900 mb-4">Top Active Deals</h2>
          <div className="space-y-3">
            {deals.map((d) => (
              <div key={d.id} className="flex items-center justify-between border border-slate-100 rounded-lg p-3.5">
                <div>
                  <div className="font-medium text-sm text-slate-900">{d.title}</div>
                  <div className="text-xs text-slate-500">{d.company} · Owner: {d.owner}</div>
                </div>
                <div className="text-right">
                  <div className="font-semibold text-sm text-slate-900">₦{d.valueNgn.toLocaleString()}</div>
                  <span className="inline-block text-[11px] px-2 py-0.5 rounded-full bg-violet-50 text-violet-700">
                    {d.stage}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <h2 className="text-base font-semibold text-slate-900 mb-4">Recent Inbound Leads</h2>
          <div className="space-y-3">
            {leads.slice(0, 5).map((l) => (
              <div key={l.id} className="flex items-center justify-between border border-slate-100 rounded-lg p-3.5">
                <div>
                  <div className="font-medium text-sm text-slate-900">{l.name}</div>
                  <div className="text-xs text-slate-500">{l.company} · {l.source}</div>
                </div>
                <div className="text-right">
                  <div className="font-semibold text-sm text-slate-900">₦{l.valueNgn.toLocaleString()}</div>
                  <span className="inline-block text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                    {l.stage}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </OrbitShell>
  );
}
