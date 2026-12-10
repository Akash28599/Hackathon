"use client";

import { useEffect, useState } from "react";
import { ArrowRight, Plus } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";
import type { Deal, DealStage } from "@/lib/store";

const STAGES: DealStage[] = ["Discovery", "Proposal", "Negotiation", "Closed Won"];

export default function DealsPage() {
  const [deals, setDeals] = useState<Deal[]>([]);
  const [notice, setNotice] = useState("");

  async function loadDeals() {
    const res = await fetch("/api/deals");
    const data = (await res.json()) as { deals: Deal[] };
    setDeals(data.deals ?? []);
  }

  useEffect(() => {
    void loadDeals();
  }, []);

  async function advanceDeal(deal: Deal) {
    await fetch("/api/deals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "advance", id: deal.id }),
    });
    setNotice(`Moved "${deal.title}" to the next pipeline stage.`);
    await loadDeals();
  }

  async function createDeal() {
    await fetch("/api/deals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: "Ikoyi Tech Fleet Expansion",
        company: "Ikoyi Logistics",
        valueNgn: 6800000,
      }),
    });
    setNotice('Created deal "Ikoyi Tech Fleet Expansion" (₦6,800,000) in Discovery.');
    await loadDeals();
  }

  return (
    <OrbitShell
      title="Kanban Deals Pipeline"
      subtitle="Move deals from Discovery to Closed Won and update live forecasts"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="min-h-6 text-xs font-medium text-emerald-700">
          {notice && (
            <span className="inline-flex items-center rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1">
              {notice}
            </span>
          )}
        </div>
        <button
          data-testid="new-deal-btn"
          aria-label="Create New Deal"
          type="button"
          onClick={createDeal}
          className="rounded-lg bg-violet-600 hover:bg-violet-500 text-white px-4 py-2 text-sm font-medium flex items-center gap-2"
        >
          <Plus className="h-4 w-4" />
          New Deal
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-5">
        {STAGES.map((stage) => {
          const stageDeals = deals.filter((d) => d.stage === stage);
          return (
            <div key={stage} className="rounded-xl bg-slate-100/80 border border-slate-200 p-4 min-h-[380px]">
              <div className="flex items-center justify-between mb-3">
                <h2 className="font-semibold text-sm text-slate-800">{stage}</h2>
                <span className="text-xs rounded-full bg-white px-2 py-0.5 border border-slate-200 text-slate-600">
                  {stageDeals.length}
                </span>
              </div>
              <div className="space-y-3">
                {stageDeals.map((deal, idx) => (
                  <div key={deal.id} className="rounded-lg bg-white border border-slate-200 p-4 shadow-xs">
                    <div className="font-medium text-sm text-slate-900">{deal.title}</div>
                    <div className="text-xs text-slate-500 mt-0.5">{deal.company}</div>
                    <div className="mt-3 flex items-center justify-between">
                      <span className="text-sm font-semibold text-slate-900">
                        ₦{deal.valueNgn.toLocaleString()}
                      </span>
                      <span className="text-xs text-slate-500">{deal.probability}%</span>
                    </div>
                    {stage !== "Closed Won" && (
                      <button
                        data-testid={idx === 0 && stage === "Discovery" ? "deal-advance-btn" : `deal-advance-${deal.id}`}
                        aria-label={`Advance ${deal.title} from ${stage} stage`}
                        type="button"
                        onClick={() => advanceDeal(deal)}
                        className="mt-3 w-full rounded-md bg-violet-50 hover:bg-violet-100 text-violet-700 text-xs font-medium py-1.5 flex items-center justify-center gap-1"
                      >
                        Advance Stage
                        <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </OrbitShell>
  );
}
