"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, TrendingUp, Users, Wallet, CheckCircle2 } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";
import type { Deal, Lead } from "@/lib/store";

interface CrmSummary {
  metrics: {
    totalPipelineNgn: number;
    closedWonNgn: number;
    weightedForecastNgn: number;
    leadsCount: number;
    dealsCount: number;
    qualifiedLeadsCount: number;
    conversionRatePct: number;
  };
  stageBreakdown: Array<{ stage: string; count: number; valueNgn: number }>;
  regionBreakdown: Array<{ id: string; branch: string; valueNgn: number; sharePct: number }>;
}

export default function DashboardPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [summary, setSummary] = useState<CrmSummary | null>(null);

  useEffect(() => {
    void Promise.all([
      fetch("/api/leads").then((r) => r.json()),
      fetch("/api/deals").then((r) => r.json()),
      fetch("/api/summary").then((r) => r.json()),
    ]).then(([leadsData, dealsData, summaryData]) => {
      setLeads(leadsData.leads ?? []);
      setDeals(dealsData.deals ?? []);
      if (summaryData?.metrics) setSummary(summaryData as CrmSummary);
    });
  }, []);

  const totalPipeline = summary?.metrics.totalPipelineNgn ?? deals.reduce((sum, d) => sum + d.valueNgn, 0);
  const wonRevenue =
    summary?.metrics.closedWonNgn ??
    deals.filter((d) => d.stage === "Closed Won").reduce((sum, d) => sum + d.valueNgn, 0);
  const weightedForecast =
    summary?.metrics.weightedForecastNgn ??
    deals.reduce((sum, d) => sum + Math.round(d.valueNgn * (d.probability / 100)), 0);
  const convRate = summary?.metrics.conversionRatePct ?? 0;

  return (
    <OrbitShell
      title="Revenue Dashboard"
      subtitle="Live Nigerian B2B sales pipeline, weighted Naira forecast, and prospect conversion"
    >
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5 mb-8">
        <div data-testid="kpi-pipeline" className="rounded-xl bg-white border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            Active Pipeline <Wallet className="h-4 w-4 text-violet-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-1.5">
            ₦{(totalPipeline / 1_000_000).toFixed(1)}M
          </div>
          <div className="text-xs text-emerald-600 mt-1">{deals.length} active deals</div>
        </div>

        <div data-testid="kpi-won" className="rounded-xl bg-white border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            Closed Won (MTD) <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-1.5">
            ₦{(wonRevenue / 1_000_000).toFixed(2)}M
          </div>
          <div className="text-xs text-slate-500 mt-1">
            Weighted forecast: ₦{(weightedForecast / 1_000_000).toFixed(1)}M
          </div>
        </div>

        <div data-testid="kpi-leads" className="rounded-xl bg-white border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            Inbound Leads <Users className="h-4 w-4 text-indigo-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-1.5">{leads.length}</div>
          <div className="text-xs text-violet-600 mt-1">
            {summary?.metrics.qualifiedLeadsCount ?? 0} qualified / converted
          </div>
        </div>

        <div data-testid="kpi-velocity" className="rounded-xl bg-white border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            Lead Conversion <TrendingUp className="h-4 w-4 text-teal-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-1.5">{convRate}%</div>
          <div className="text-xs text-emerald-600 mt-1">Avg demo-to-close: 11 days</div>
        </div>
      </div>

      {/* Stage Health + Regional Rollup */}
      {summary && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          <div className="rounded-xl bg-white border border-slate-200 p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-slate-900">Pipeline Stage Distribution</h2>
              <Link
                href="/deals"
                className="text-xs font-medium text-violet-600 hover:text-violet-500 flex items-center gap-1"
              >
                Open Kanban <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {summary.stageBreakdown.map((st) => (
                <div key={st.stage} className="rounded-lg bg-slate-50 border border-slate-100 p-3">
                  <div className="text-[11px] font-medium text-slate-500">{st.stage}</div>
                  <div className="text-base font-bold text-slate-900 mt-1">
                    ₦{(st.valueNgn / 1_000_000).toFixed(1)}M
                  </div>
                  <div className="text-[11px] text-violet-600">{st.count} deals</div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-xl bg-white border border-slate-200 p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-slate-900">Regional Revenue Mix</h2>
              <Link
                href="/reports"
                className="text-xs font-medium text-violet-600 hover:text-violet-500 flex items-center gap-1"
              >
                Full Reports <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
            <div className="space-y-3">
              {summary.regionBreakdown.map((r) => (
                <div key={r.id}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="font-medium text-slate-700">{r.branch}</span>
                    <span className="font-semibold text-slate-900">
                      ₦{r.valueNgn.toLocaleString()} ({r.sharePct}%)
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div className="h-full bg-violet-600 rounded-full" style={{ width: `${r.sharePct}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900">Top Active Deals</h2>
            <Link href="/deals" className="text-xs font-medium text-violet-600 hover:underline">
              Manage Deals
            </Link>
          </div>
          <div className="space-y-3">
            {deals.slice(0, 5).map((d) => (
              <div key={d.id} className="flex items-center justify-between border border-slate-100 rounded-lg p-3.5">
                <div>
                  <div className="font-medium text-sm text-slate-900">{d.title}</div>
                  <div className="text-xs text-slate-500">
                    {d.company} · Owner: {d.owner}
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-semibold text-sm text-slate-900">₦{d.valueNgn.toLocaleString()}</div>
                  <span className="inline-block text-[11px] px-2 py-0.5 rounded-full bg-violet-50 text-violet-700">
                    {d.stage} ({d.probability}%)
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl bg-white border border-slate-200 p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900">Recent Inbound Leads</h2>
            <Link href="/leads" className="text-xs font-medium text-violet-600 hover:underline">
              View All Leads
            </Link>
          </div>
          <div className="space-y-3">
            {leads.slice(0, 5).map((l) => (
              <div key={l.id} className="flex items-center justify-between border border-slate-100 rounded-lg p-3.5">
                <div>
                  <div className="font-medium text-sm text-slate-900">{l.name}</div>
                  <div className="text-xs text-slate-500">
                    {l.company} · {l.source} · {l.region || "Lagos"}
                  </div>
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
