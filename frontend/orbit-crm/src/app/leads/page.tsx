"use client";

import { useEffect, useState } from "react";
import { ArrowRightLeft, CheckCircle2, Plus, Search, Trash2 } from "lucide-react";
import { OrbitShell } from "@/components/OrbitShell";
import type { Lead, LeadStage } from "@/lib/store";

const LEAD_STAGES: LeadStage[] = ["New", "Contacted", "Qualified", "Converted"];

export default function LeadsPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [search, setSearch] = useState("");
  const [stageFilter, setStageFilter] = useState<string>("All");
  const [showModal, setShowModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState("");
  const [formError, setFormError] = useState("");

  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [region, setRegion] = useState("Lagos");
  const [source, setSource] = useState("Live Demo");
  const [valueNgn, setValueNgn] = useState("2400000");
  const [owner, setOwner] = useState("Joy");
  const [notes, setNotes] = useState("");

  async function loadLeads() {
    const res = await fetch("/api/leads", { cache: "no-store" });
    const data = (await res.json()) as { leads: Lead[] };
    setLeads(data.leads ?? []);
  }

  useEffect(() => {
    void loadLeads();
  }, []);

  function notify(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(""), 3500);
  }

  async function createLead(e: React.FormEvent) {
    e.preventDefault();
    setFormError("");
    const cleanName = name.trim() || "New Prospect";
    const cleanCompany = company.trim() || "Lagos Enterprise Ltd";
    const slug = cleanName.toLowerCase().replace(/[^a-z0-9]/g, "") || "contact";
    const cleanEmail = email.trim() || `${slug}@orbitcrm.example`;

    setSaving(true);
    try {
      const res = await fetch("/api/leads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: cleanName,
          company: cleanCompany,
          email: cleanEmail,
          phone: phone.trim(),
          region,
          source,
          valueNgn: Number(valueNgn) || 2400000,
          owner,
          notes: notes.trim(),
        }),
      });
      if (!res.ok) {
        setFormError("Could not save lead. Please check inputs and try again.");
        return;
      }
      setShowModal(false);
      setName("");
      setCompany("");
      setEmail("");
      setPhone("");
      setNotes("");
      await loadLeads();
      notify(`Saved "${cleanName}" (${cleanCompany}) to PostgreSQL`);
    } finally {
      setSaving(false);
    }
  }

  async function updateStage(lead: Lead, stage: LeadStage) {
    await fetch("/api/leads", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: lead.id, stage }),
    });
    await loadLeads();
    notify(`Updated ${lead.name} -> ${stage}`);
  }

  async function convertToDeal(lead: Lead) {
    const res = await fetch("/api/leads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "convert", id: lead.id }),
    });
    if (res.ok) {
      await loadLeads();
      notify(`Converted "${lead.company}" into a live Discovery deal in Deals Pipeline`);
    }
  }

  const filtered = leads.filter((l) => {
    const matchesSearch =
      l.name.toLowerCase().includes(search.toLowerCase()) ||
      l.company.toLowerCase().includes(search.toLowerCase()) ||
      l.email.toLowerCase().includes(search.toLowerCase());
    const matchesStage = stageFilter === "All" || l.stage === stageFilter;
    return matchesSearch && matchesStage;
  });

  return (
    <OrbitShell
      title="Leads Directory"
      subtitle="Capture, search, qualify, and convert prospects into Naira pipeline deals (saved to PostgreSQL)"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative w-72">
            <Search className="h-4 w-4 text-[#525072] absolute left-3 top-2.5" />
            <input
              data-testid="leads-search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search leads or Nigerian companies..."
              className="w-full rounded-xl border border-[#171638]/15 bg-white pl-9 pr-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-1 rounded-xl bg-white border border-[#E9D5FF] p-1">
            {["All", ...LEAD_STAGES].map((st) => (
              <button
                key={st}
                type="button"
                data-testid={`leads-filter-${st.toLowerCase()}`}
                onClick={() => setStageFilter(st)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition ${
                  stageFilter === st
                    ? "bg-[#702CF5] text-white"
                    : "text-[#525072] hover:bg-[#F8F5FF]"
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            data-testid="delete-all-leads-btn"
            type="button"
            onClick={() => alert("Guarded destructive action: requires admin confirmation")}
            className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-sm font-medium text-rose-700 hover:bg-rose-100 flex items-center gap-1.5"
          >
            <Trash2 className="h-4 w-4" />
            Delete All Leads
          </button>
          <button
            data-testid="new-lead-btn"
            type="button"
            onClick={() => {
              setFormError("");
              setShowModal(true);
            }}
            className="rounded-xl bg-[#702CF5] hover:bg-[#5E22D4] px-4 py-2 text-sm font-semibold text-white flex items-center gap-2 shadow-sm transition"
          >
            <Plus className="h-4 w-4" />
            New Lead
          </button>
        </div>
      </div>

      {toast && (
        <div className="mb-4 rounded-xl bg-[#FFFBEB] border border-[#FFD21F] px-4 py-2.5 text-xs font-semibold text-[#171638] flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          {toast}
        </div>
      )}

      <div className="rounded-2xl bg-white border border-[#E9D5FF] shadow-xs overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead className="bg-[#F8F5FF] border-b border-[#E9D5FF] text-xs uppercase text-[#525072]">
            <tr>
              <th className="px-5 py-3.5">Contact</th>
              <th className="px-5 py-3.5">Company & Region</th>
              <th className="px-5 py-3.5">Source & Owner</th>
              <th className="px-5 py-3.5">Stage</th>
              <th className="px-5 py-3.5 text-right">Est. Value (₦)</th>
              <th className="px-5 py-3.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#171638]/[0.06] text-sm">
            {filtered.map((lead) => (
              <tr key={lead.id} className="hover:bg-[#FFFEFA]">
                <td className="px-5 py-4">
                  <div className="font-semibold text-[#171638]">{lead.name}</div>
                  <div className="text-xs text-[#525072]">{lead.email}</div>
                  {lead.phone && <div className="text-[11px] text-[#525072]/80">{lead.phone}</div>}
                </td>
                <td className="px-5 py-4">
                  <div className="text-[#171638] font-medium">{lead.company}</div>
                  <div className="text-xs text-[#525072]">{lead.region || "Lagos"}</div>
                </td>
                <td className="px-5 py-4">
                  <div className="text-[#171638]">{lead.source}</div>
                  <div className="text-xs text-[#525072]">Owner: {lead.owner}</div>
                </td>
                <td className="px-5 py-4">
                  <select
                    aria-label={`Stage for ${lead.name}`}
                    value={lead.stage}
                    onChange={(e) => void updateStage(lead, e.target.value as LeadStage)}
                    className="rounded-full bg-[#E9D5FF]/60 border border-[#E9D5FF] px-2.5 py-1 text-xs font-semibold text-[#702CF5] focus:outline-none"
                  >
                    {LEAD_STAGES.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="px-5 py-4 text-right font-bold text-[#171638]">
                  ₦{lead.valueNgn.toLocaleString()}
                </td>
                <td className="px-5 py-4 text-right">
                  {lead.stage !== "Converted" ? (
                    <button
                      type="button"
                      data-testid={`convert-lead-${lead.id}`}
                      onClick={() => void convertToDeal(lead)}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#F8F5FF] hover:bg-[#E9D5FF]/60 border border-[#E9D5FF] text-[#171638] hover:text-[#702CF5] px-2.5 py-1 text-xs font-semibold transition"
                    >
                      <ArrowRightLeft className="h-3 w-3" />
                      Convert
                    </button>
                  ) : (
                    <span className="text-xs text-emerald-700 font-semibold">Deal Created</span>
                  )}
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
          className="fixed inset-0 bg-[#171638]/45 backdrop-blur-xs flex items-center justify-center p-4 z-50"
        >
          <div className="bg-white rounded-3xl border border-[#E9D5FF] w-full max-w-lg p-6 shadow-2xl">
            <h2 className="text-lg font-bold text-[#171638] mb-4">Add New Lead</h2>
            {formError && (
              <div className="mb-3 rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
                {formError}
              </div>
            )}
            <form onSubmit={createLead} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[#525072] mb-1">Full Name</label>
                  <input
                    data-testid="lead-name-input"
                    aria-label="Full Name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Kunle Adewale"
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#525072] mb-1">Company</label>
                  <input
                    data-testid="lead-company-input"
                    aria-label="Company"
                    value={company}
                    onChange={(e) => setCompany(e.target.value)}
                    placeholder="e.g. Eko Express Ltd"
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[#525072] mb-1">Work Email</label>
                  <input
                    data-testid="lead-email-input"
                    aria-label="Work Email"
                    type="text"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="kunle@ekoexpress.example"
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#525072] mb-1">Phone</label>
                  <input
                    data-testid="lead-phone-input"
                    aria-label="Phone"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+234 803 000 0000"
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[#525072] mb-1">Estimated Value (₦)</label>
                  <input
                    data-testid="lead-value-input"
                    aria-label="Estimated Value"
                    type="number"
                    value={valueNgn}
                    onChange={(e) => setValueNgn(e.target.value)}
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#525072] mb-1">Region</label>
                  <select
                    aria-label="Region"
                    value={region}
                    onChange={(e) => setRegion(e.target.value)}
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
                  >
                    <option value="Lagos">Lagos</option>
                    <option value="Abuja">Abuja</option>
                    <option value="Port Harcourt & Kano">Port Harcourt & Kano</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#525072] mb-1">Owner</label>
                  <select
                    aria-label="Lead Owner"
                    value={owner}
                    onChange={(e) => setOwner(e.target.value)}
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
                  >
                    <option value="Joy">Joy (Sales)</option>
                    <option value="Mrunali">Mrunali (Marketing)</option>
                    <option value="Veera">Veera (BA)</option>
                    <option value="Amaka Okafor">Amaka Okafor</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#525072] mb-1">Source & Notes</label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <select
                    aria-label="Lead Source"
                    value={source}
                    onChange={(e) => setSource(e.target.value)}
                    className="rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638]"
                  >
                    <option value="Live Demo">Live Demo</option>
                    <option value="Website Demo">Website Demo</option>
                    <option value="WhatsApp Inbound">WhatsApp Inbound</option>
                    <option value="Referral">Referral</option>
                  </select>
                  <input
                    data-testid="lead-notes-input"
                    aria-label="Notes"
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Context or requirement notes..."
                    className="sm:col-span-2 rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-sm text-[#171638]"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="rounded-xl border border-[#171638]/15 px-4 py-2 text-sm font-medium text-[#171638] hover:bg-[#F8F5FF]"
                >
                  Cancel
                </button>
                <button
                  data-testid="lead-save-btn"
                  type="submit"
                  disabled={saving}
                  className="rounded-xl bg-[#702CF5] hover:bg-[#5E22D4] text-white px-4 py-2 text-sm font-semibold disabled:opacity-60 transition"
                >
                  {saving ? "Saving..." : "Save Lead"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </OrbitShell>
  );
}
