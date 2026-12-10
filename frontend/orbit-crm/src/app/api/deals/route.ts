import { NextResponse } from "next/server";
import { proxyCrmBackend } from "@/lib/backend-proxy";
import { getOrbitState, type Deal, type DealStage } from "@/lib/store";

const STAGE_ORDER: DealStage[] = ["Discovery", "Proposal", "Negotiation", "Closed Won"];
const STAGE_PROB: Record<DealStage, number> = {
  Discovery: 35,
  Proposal: 60,
  Negotiation: 80,
  "Closed Won": 100,
};

export async function GET() {
  const upstream = await proxyCrmBackend<{ deals: Deal[]; persisted?: string }>("/api/crm/deals");
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data);
  }
  return NextResponse.json({ deals: getOrbitState().deals, persisted: "memory" });
}

export async function POST(req: Request) {
  const body = (await req.json()) as {
    action?: string;
    id?: string;
    title?: string;
    company?: string;
    stage?: DealStage;
    valueNgn?: number;
    owner?: string;
    region?: string;
    notes?: string;
  };

  if (body.action === "advance" && body.id) {
    const upstream = await proxyCrmBackend<{ deal: Deal; persisted?: string }>(
      `/api/crm/deals/${encodeURIComponent(body.id)}`,
      { method: "PATCH", body: JSON.stringify({ action: "advance" }) }
    );
    if (upstream.ok && upstream.data) {
      return NextResponse.json(upstream.data);
    }
    const state = getOrbitState();
    const deal = state.deals.find((d) => d.id === body.id);
    if (!deal) return NextResponse.json({ error: "Deal not found" }, { status: 404 });
    const idx = STAGE_ORDER.indexOf(deal.stage);
    const nextStage = STAGE_ORDER[Math.min(STAGE_ORDER.length - 1, idx + 1)];
    deal.stage = nextStage;
    deal.probability = STAGE_PROB[nextStage];
    return NextResponse.json({ deal, persisted: "memory" });
  }

  const upstream = await proxyCrmBackend<{ deal: Deal; persisted?: string }>("/api/crm/deals", {
    method: "POST",
    body: JSON.stringify(body),
  });
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data, { status: 201 });
  }

  const state = getOrbitState();
  const stage: DealStage = body.stage && STAGE_PROB[body.stage] ? body.stage : "Discovery";
  const created: Deal = {
    id: `deal-${Date.now()}`,
    title: (body.title ?? "New Lagos Pipeline Deal").trim() || "New Lagos Pipeline Deal",
    company: (body.company ?? "Victoria Island Holdings").trim() || "Victoria Island Holdings",
    stage,
    valueNgn: Number(body.valueNgn) || 5500000,
    owner: body.owner ?? "Amaka Okafor",
    probability: STAGE_PROB[stage],
    region: body.region ?? "Lagos",
    notes: body.notes ?? "",
  };
  state.deals.unshift(created);
  return NextResponse.json({ deal: created, persisted: "memory" }, { status: 201 });
}

export async function PATCH(req: Request) {
  const body = (await req.json()) as Partial<Deal> & { action?: string; id?: string };
  if (!body.id) {
    return NextResponse.json({ error: "Missing deal id" }, { status: 400 });
  }
  const upstream = await proxyCrmBackend<{ deal: Deal; persisted?: string }>(
    `/api/crm/deals/${encodeURIComponent(body.id)}`,
    { method: "PATCH", body: JSON.stringify(body) }
  );
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data);
  }
  const state = getOrbitState();
  const deal = state.deals.find((d) => d.id === body.id);
  if (!deal) return NextResponse.json({ error: "Deal not found" }, { status: 404 });
  if (body.stage && STAGE_PROB[body.stage]) {
    deal.stage = body.stage;
    deal.probability = STAGE_PROB[body.stage];
  }
  Object.assign(deal, body);
  return NextResponse.json({ deal, persisted: "memory" });
}
