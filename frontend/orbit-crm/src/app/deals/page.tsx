"use client";

import { useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, Plus } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";
import type { Deal, DealStage } from "@/lib/store";

const STAGES: DealStage[] = ["Discovery", "Proposal", "Negotiation", "Closed Won"];

export default function DealsPage() {
  const [deals, setDeals] = useState<Deal[]>([]);
  const [notice, setNotice] = useState("");
  const [showModal, setShowModal] = useState(false);
  const [saving, setSaving] = useState(false);

  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [valueNgn, setValueNgn] = useState("6800000");
  const [region, setRegion] = useState("Lagos");
  const [owner, setOwner] = useState("Joy");
  const [notes, setNotes] = useState("");

  async function loadDeals() {
    const res = await fetch("/api/deals", { cache: "no-store" });
    const data = (await res.json()) as { deals: Deal[] };
    setDeals(data.deals ?? []);
  }

  useEffect(() => {
    void loadDeals();
  }, []);

  async function advanceDeal(deal: Deal) {
    await fetch("/api/deals", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "advance", id: deal.id }),
    });
    setNotice(`Moved "${deal.title}" to the next pipeline stage (saved in PostgreSQL).`);
    await loadDeals();
  }

  async function createDeal(e: React.FormEvent) {
    e.preventDefault();
    const cleanTitle = title.trim() || "Ikoyi Tech Fleet Expansion";
    const cleanCompany = company.trim() || "Ikoyi Logistics Ltd";
    const cleanVal = Number(valueNgn) || 6800000;
    setSaving(true);
    try {
      const res = await fetch("/api/deals", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: cleanTitle,
          company: cleanCompany,
          valueNgn: cleanVal,
          region,
          owner,
          notes: notes.trim(),
        }),
      });
      if (res.ok) {
        setShowModal(false);
        setTitle("");
        setCompany("");
        setNotes("");
        setNotice(`Saved deal "${cleanTitle}" (₦${cleanVal.toLocaleString()}) to PostgreSQL.`);
        await loadDeals();
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <OrbitShell
      title="Kanban Deals Pipeline"
      subtitle="Move deals from Discovery to Closed Won and update live forecasts in PostgreSQL"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="min-h-6 text-xs font-medium text-emerald-700">
          {notice && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
              {notice}
            </span>
          )}
        </div>
        <button
          data-testid="new-deal-btn"
          aria-label="Create New Deal"
          type="button"
          onClick={() => setShowModal(true)}
          className="rounded-lg bg-violet-600 hover:bg-violet-500 text-white px-4 py-2 text-sm font-medium flex items-center gap-2"
        >
          <Plus className="h-4 w-4" />
          New Deal
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-5">
        {STAGES.map((stage) => {
          const stageDeals = deals.filter((d) => d.stage === stage);
          const stageTotal = stageDeals.reduce((sum, d) => sum + d.valueNgn, 0);
          return (
            <div key={stage} className="rounded-xl bg-slate-100/80 border border-slate-200 p-4 min-h-[400px]">
              <div className="flex items-center justify-between mb-1">
                <h2 className="font-semibold text-sm text-slate-800">{stage}</h2>
                <span className="text-xs rounded-full bg-white px-2 py-0.5 border border-slate-200 text-slate-600">
                  {stageDeals.length}
                </span>
              </div>
              <div className="text-xs font-medium text-slate-500 mb-3">
                ₦{(stageTotal / 1_000_000).toFixed(1)}M total
              </div>
              <div className="space-y-3">
                {stageDeals.map((deal, idx) => (
                  <div key={deal.id} className="rounded-lg bg-white border border-slate-200 p-4 shadow-xs">
                    <div className="font-medium text-sm text-slate-900">{deal.title}</div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      {deal.company} · {deal.region || "Lagos"}
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5">Owner: {deal.owner}</div>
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
                        onClick={() => void advanceDeal(deal)}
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

      {showModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Add New Deal"
          className="fixed inset-0 bg-slate-950/50 flex items-center justify-center p-4 z-50"
        >
          <div className="bg-white rounded-2xl border border-slate-200 w-full max-w-md p-6 shadow-xl">
            <h2 className="text-lg font-semibold text-slate-900 mb-4">Add New Deal</h2>
            <form onSubmit={createDeal} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Deal Title</label>
                <input
                  data-testid="deal-title-input"
                  aria-label="Deal Title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Ikoyi Tech Fleet Expansion"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Company</label>
                <input
                  data-testid="deal-company-input"
                  aria-label="Deal Company"
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                  placeholder="e.g. Ikoyi Logistics Ltd"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Deal Value (₦)</label>
                  <input
                    data-testid="deal-value-input"
                    aria-label="Deal Value"
                    type="number"
                    value={valueNgn}
                    onChange={(e) => setValueNgn(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Region</label>
                  <select
                    aria-label="Deal Region"
                    value={region}
                    onChange={(e) => setRegion(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="Lagos">Lagos</option>
                    <option value="Abuja">Abuja</option>
                    <option value="Port Harcourt & Kano">Port Harcourt & Kano</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Owner</label>
                <select
                  aria-label="Deal Owner"
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="Joy">Joy (Sales)</option>
                  <option value="Veera">Veera (BA)</option>
                  <option value="Mrunali">Mrunali (Marketing)</option>
                  <option value="Amaka Okafor">Amaka Okafor</option>
                </select>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="rounded-lg border border-slate-200 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  data-testid="deal-save-btn"
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-violet-600 hover:bg-violet-500 text-white px-4 py-2 text-sm font-medium disabled:opacity-60"
                >
                  {saving ? "Saving..." : "Save Deal"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </OrbitShell>
  );
}
