"use client";

import { useEffect, useState } from "react";
import { Plus, Search, Trash2 } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";
import type { Lead } from "@/lib/store";

export default function LeadsPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [search, setSearch] = useState("");
  const [showModal, setShowModal] = useState(false);
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [valueNgn, setValueNgn] = useState("2400000");

  async function loadLeads() {
    const res = await fetch("/api/leads");
    const data = (await res.json()) as { leads: Lead[] };
    setLeads(data.leads ?? []);
  }

  useEffect(() => {
    void loadLeads();
  }, []);

  async function createLead(e: React.FormEvent) {
    e.preventDefault();
    const res = await fetch("/api/leads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, company, email, valueNgn: Number(valueNgn) }),
    });
    if (res.ok) {
      setShowModal(false);
      setName("");
      setCompany("");
      setEmail("");
      await loadLeads();
    }
  }

  const filtered = leads.filter(
    (l) =>
      l.name.toLowerCase().includes(search.toLowerCase()) ||
      l.company.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <OrbitShell
      title="Leads Directory"
      subtitle="Capture, search, and qualify every prospect in Naira (₦)"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div className="relative w-80">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
          <input
            data-testid="leads-search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search leads or Nigerian companies..."
            className="w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 py-2 text-sm focus:border-violet-500 focus:outline-none"
          />
        </div>
        <div className="flex items-center gap-3">
          <button
            data-testid="delete-all-leads-btn"
            type="button"
            onClick={() => alert("Guarded destructive action: requires admin confirmation")}
            className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-sm font-medium text-rose-700 hover:bg-rose-100 flex items-center gap-1.5"
          >
            <Trash2 className="h-4 w-4" />
            Delete All Leads
          </button>
          <button
            data-testid="new-lead-btn"
            type="button"
            onClick={() => setShowModal(true)}
            className="rounded-lg bg-violet-600 hover:bg-violet-500 px-4 py-2 text-sm font-medium text-white flex items-center gap-2 shadow-sm"
          >
            <Plus className="h-4 w-4" />
            New Lead
          </button>
        </div>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
        <table className="w-full text-left border-collapse">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-5 py-3.5">Contact</th>
              <th className="px-5 py-3.5">Company</th>
              <th className="px-5 py-3.5">Source</th>
              <th className="px-5 py-3.5">Stage</th>
              <th className="px-5 py-3.5 text-right">Est. Value (₦)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 text-sm">
            {filtered.map((lead) => (
              <tr key={lead.id} className="hover:bg-slate-50/70">
                <td className="px-5 py-4">
                  <div className="font-medium text-slate-900">{lead.name}</div>
                  <div className="text-xs text-slate-500">{lead.email}</div>
                </td>
                <td className="px-5 py-4 text-slate-700">{lead.company}</td>
                <td className="px-5 py-4 text-slate-600">{lead.source}</td>
                <td className="px-5 py-4">
                  <span className="inline-flex rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-medium text-violet-700">
                    {lead.stage}
                  </span>
                </td>
                <td className="px-5 py-4 text-right font-semibold text-slate-900">
                  ₦{lead.valueNgn.toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Add New Lead"
          className="fixed inset-0 bg-slate-950/50 flex items-center justify-center p-4 z-50"
        >
          <div className="bg-white rounded-2xl border border-slate-200 w-full max-w-md p-6 shadow-xl">
            <h2 className="text-lg font-semibold text-slate-900 mb-4">Add New Lead</h2>
            <form onSubmit={createLead} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Full Name</label>
                <input
                  data-testid="lead-name-input"
                  aria-label="Full Name"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Kunle Adewale"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Company</label>
                <input
                  data-testid="lead-company-input"
                  aria-label="Company"
                  required
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                  placeholder="e.g. Eko Express Ltd"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Work Email</label>
                <input
                  data-testid="lead-email-input"
                  aria-label="Work Email"
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="kunle@ekoexpress.example"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Estimated Value (₦)</label>
                <input
                  data-testid="lead-value-input"
                  aria-label="Estimated Value"
                  required
                  type="number"
                  value={valueNgn}
                  onChange={(e) => setValueNgn(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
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
                  data-testid="lead-save-btn"
                  type="submit"
                  className="rounded-lg bg-violet-600 text-white px-4 py-2 text-sm font-medium"
                >
                  Save Lead
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </OrbitShell>
  );
}
