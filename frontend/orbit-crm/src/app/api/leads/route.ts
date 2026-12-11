import { NextResponse } from "next/server";
import { proxyCrmBackend } from "@/lib/backend-proxy";
import { getOrbitState, type Deal, type Lead } from "@/lib/store";

export async function GET(req: Request) {
  const { searchParams } = new URL(req.url);
  const qs = searchParams.toString();
  const upstream = await proxyCrmBackend<{ leads: Lead[]; persisted?: string }>(
    `/api/crm/leads${qs ? `?${qs}` : ""}`
  );
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data);
  }
  return NextResponse.json({ leads: getOrbitState().leads, persisted: "memory" });
}

export async function POST(req: Request) {
  const body = (await req.json()) as Partial<Lead> & { action?: string; id?: string };

  if (body.action === "convert" && body.id) {
    const upstream = await proxyCrmBackend<{ lead: Lead; deal: Deal; persisted?: string }>(
      `/api/crm/leads/${encodeURIComponent(body.id)}/convert`,
      { method: "POST" }
    );
    if (upstream.ok && upstream.data) {
      return NextResponse.json(upstream.data, { status: 201 });
    }
    const state = getOrbitState();
    const lead = state.leads.find((l) => l.id === body.id);
    if (!lead) return NextResponse.json({ error: "Lead not found" }, { status: 404 });
    lead.stage = "Converted";
    const deal: Deal = {
      id: `deal-${Date.now()}`,
      title: `${lead.company} Rollout`,
      company: lead.company,
      stage: "Discovery",
      valueNgn: Math.max(lead.valueNgn, 1500000),
      owner: lead.owner || "Amaka Okafor",
      probability: 35,
      region: lead.region || "Lagos",
      leadId: lead.id,
    };
    state.deals.unshift(deal);
    return NextResponse.json({ lead, deal, persisted: "memory" }, { status: 201 });
  }

  const upstream = await proxyCrmBackend<{ lead: Lead; persisted?: string }>("/api/crm/leads", {
    method: "POST",
    body: JSON.stringify(body),
  });
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data, { status: 201 });
  }

  const state = getOrbitState();
  const cleanName = (body.name ?? "New Prospect").trim() || "New Prospect";
  const cleanCompany = (body.company ?? "Lagos Enterprise").trim() || "Lagos Enterprise";
  const slug = cleanName.toLowerCase().replace(/[^a-z0-9]/g, "") || "contact";
  const newLead: Lead = {
    id: `lead-${Date.now()}`,
    name: cleanName,
    company: cleanCompany,
    email: (body.email ?? "").trim() || `${slug}@orbitcrm.example`,
    phone: (body.phone ?? "").trim(),
    region: (body.region ?? "Lagos").trim(),
    source: body.source ?? "Live Demo",
    stage: body.stage ?? "New",
    valueNgn: Number(body.valueNgn) || 2400000,
    owner: body.owner ?? "Amaka Okafor",
    notes: (body.notes ?? "").trim(),
  };
  state.leads.unshift(newLead);
  return NextResponse.json({ lead: newLead, persisted: "memory" }, { status: 201 });
}

export async function PATCH(req: Request) {
  const body = (await req.json()) as Partial<Lead> & { id?: string };
  if (!body.id) {
    return NextResponse.json({ error: "Missing lead id" }, { status: 400 });
  }
  const upstream = await proxyCrmBackend<{ lead: Lead; persisted?: string }>(
    `/api/crm/leads/${encodeURIComponent(body.id)}`,
    {
      method: "PATCH",
      body: JSON.stringify(body),
    }
  );
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data);
  }
  const state = getOrbitState();
  const lead = state.leads.find((l) => l.id === body.id);
  if (!lead) return NextResponse.json({ error: "Lead not found" }, { status: 404 });
  Object.assign(lead, body);
  return NextResponse.json({ lead, persisted: "memory" });
}

export async function DELETE(req: Request) {
  const { searchParams } = new URL(req.url);
  const id = searchParams.get("id");
  if (!id) {
    return NextResponse.json({ error: "Missing lead id" }, { status: 400 });
  }
  const upstream = await proxyCrmBackend<{ ok: boolean; deleted_id: string }>(
    `/api/crm/leads/${encodeURIComponent(id)}`,
    { method: "DELETE" }
  );
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data);
  }
  const state = getOrbitState();
  state.leads = state.leads.filter((l) => l.id !== id);
  return NextResponse.json({ ok: true, deleted_id: id });
}
