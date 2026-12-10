"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Check, Download, Printer } from "lucide-react";
import { AppNav } from "@/components/AppNav";
import { API_URL, apiFetch } from "@/lib/api";

interface ProposalData {
  product: string;
  company: string;
  prospect_name: string;
  prospect_role: string;
  team_size: number;
  use_case: string;
  features_seen: string[];
  recommended_plan: { name: string; public_price: string; includes: string[] };
  estimated_monthly_ngn: number;
  roi_estimate: {
    hours_saved_per_week: number;
    estimated_monthly_value_ngn: number;
    note: string;
  };
  next_step: { type?: string; when?: string; owner?: string };
  owner: string;
}

export default function ProposalPage() {
  const params = useParams<{ callId: string }>();
  const [proposal, setProposal] = useState<ProposalData | null>(null);

  useEffect(() => {
    void apiFetch<{ proposal: ProposalData }>(`/api/proposals/${params.callId}`).then((res) =>
      setProposal(res.proposal)
    );
  }, [params.callId]);

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <AppNav />

      <main className="max-w-4xl mx-auto px-6 py-8">
        <div className="flex justify-end gap-3 mb-5 no-print">
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-xl bg-zinc-800 hover:bg-zinc-700 px-4 py-2 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Printer className="h-4 w-4" />
            Print Page
          </button>
          <a
            href={`${API_URL}/api/proposals/${params.callId}/pdf`}
            className="rounded-xl bg-violet-600 hover:bg-violet-500 px-4 py-2 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Download className="h-4 w-4" />
            Export PDF
          </a>
        </div>

        {proposal ? (
          <article className="rounded-3xl bg-white text-slate-900 p-8 sm:p-10 shadow-2xl space-y-6">
            <header className="border-b border-slate-200 pb-6 flex flex-wrap justify-between gap-4">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-violet-600">
                  Personalized Proposal · {proposal.product}
                </div>
                <h1 className="text-3xl font-bold text-slate-900 mt-1">{proposal.company}</h1>
                <p className="text-sm text-slate-600 mt-1">
                  Prepared for {proposal.prospect_name} ({proposal.prospect_role}) ·{" "}
                  {proposal.team_size} seats
                </p>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-500">Account Owner</div>
                <div className="font-semibold text-slate-900">{proposal.owner}</div>
              </div>
            </header>

            <section>
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500 mb-2">
                Primary Business Goal
              </h2>
              <p className="text-base text-slate-800">{proposal.use_case}</p>
            </section>

            <section>
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500 mb-2">
                Workflows Demonstrated Live
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {proposal.features_seen.map((feat) => (
                  <div
                    key={feat}
                    className="rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-2.5 text-sm font-medium flex items-center gap-2"
                  >
                    <Check className="h-4 w-4 text-emerald-600" />
                    {feat}
                  </div>
                ))}
              </div>
            </section>

            <section className="grid grid-cols-1 sm:grid-cols-2 gap-5">
              <div className="rounded-2xl border border-violet-200 bg-violet-50/50 p-5">
                <div className="text-xs font-semibold text-violet-700 uppercase">
                  Recommended Public Plan
                </div>
                <div className="text-xl font-bold text-slate-900 mt-1">
                  {proposal.recommended_plan?.name}
                </div>
                <div className="text-sm font-medium text-violet-700 mt-0.5">
                  {proposal.recommended_plan?.public_price}
                </div>
                <ul className="mt-3 space-y-1.5 text-xs text-slate-700">
                  {proposal.recommended_plan?.includes?.map((inc) => (
                    <li key={inc}>• {inc}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-5">
                <div className="text-xs font-semibold text-emerald-700 uppercase">
                  Estimated Monthly Impact (NGN)
                </div>
                <div className="text-2xl font-bold text-slate-900 mt-1">
                  ₦{proposal.roi_estimate?.estimated_monthly_value_ngn?.toLocaleString()}/mo
                </div>
                <div className="text-sm text-slate-700 mt-1">
                  ~{proposal.roi_estimate?.hours_saved_per_week} selling hours recovered weekly
                </div>
                <p className="text-[11px] text-slate-500 mt-3">{proposal.roi_estimate?.note}</p>
              </div>
            </section>

            <footer className="rounded-2xl bg-slate-900 text-white p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-xs text-slate-400">Agreed Next Step</div>
                <div className="font-semibold text-base">
                  {String(proposal.next_step?.type || "Follow-up meeting").toUpperCase()} —{" "}
                  {proposal.next_step?.when || "Scheduled with owner"}
                </div>
              </div>
              <div className="text-xs text-slate-300">Public pricing only · No unapproved terms</div>
            </footer>
          </article>
        ) : (
          <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-8 text-sm text-zinc-400">
            Loading proposal...
          </div>
        )}
      </main>
    </div>
  );
}
