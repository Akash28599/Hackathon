import { NextResponse } from "next/server";
import { getOrbitState, type Deal, type DealStage } from "@/lib/store";

const STAGE_ORDER: DealStage[] = ["Discovery", "Proposal", "Negotiation", "Closed Won"];
const STAGE_PROB: Record<DealStage, number> = {
  Discovery: 35,
  Proposal: 60,
  Negotiation: 80,
  "Closed Won": 100,
};

export async function GET() {
  return NextResponse.json({ deals: getOrbitState().deals });
}

export async function POST(req: Request) {
  const body = (await req.json()) as { action?: string; id?: string; title?: string; company?: string; valueNgn?: number };
  const state = getOrbitState();

  if (body.action === "advance" && body.id) {
    const deal = state.deals.find((d) => d.id === body.id);
    if (!deal) {
      return NextResponse.json({ error: "Deal not found" }, { status: 404 });
    }
    const idx = STAGE_ORDER.indexOf(deal.stage);
    const nextStage = STAGE_ORDER[Math.min(STAGE_ORDER.length - 1, idx + 1)];
    deal.stage = nextStage;
    deal.probability = STAGE_PROB[nextStage];
    return NextResponse.json({ deal });
  }

  const created: Deal = {
    id: `deal-${Date.now()}`,
    title: body.title ?? "New Lagos Pipeline Deal",
    company: body.company ?? "Victoria Island Holdings",
    stage: "Discovery",
    valueNgn: Number(body.valueNgn) || 5500000,
    owner: "Amaka Okafor",
    probability: 35,
  };
  state.deals.unshift(created);
  return NextResponse.json({ deal: created }, { status: 201 });
}
