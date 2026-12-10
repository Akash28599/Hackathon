import { NextResponse } from "next/server";
import { getOrbitState, type Lead } from "@/lib/store";

export async function GET() {
  return NextResponse.json({ leads: getOrbitState().leads });
}

export async function POST(req: Request) {
  const body = (await req.json()) as Partial<Lead>;
  const state = getOrbitState();
  const newLead: Lead = {
    id: `lead-${Date.now()}`,
    name: (body.name ?? "New Prospect").trim() || "New Prospect",
    company: (body.company ?? "Lagos Enterprise").trim() || "Lagos Enterprise",
    email: (body.email ?? "contact@example.com").trim() || "contact@example.com",
    source: body.source ?? "Live Demo",
    stage: "New",
    valueNgn: Number(body.valueNgn) || 2400000,
    owner: body.owner ?? "Amaka Okafor",
  };
  state.leads.unshift(newLead);
  return NextResponse.json({ lead: newLead }, { status: 201 });
}
