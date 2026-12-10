import { NextResponse } from "next/server";
import { proxyCrmBackend } from "@/lib/backend-proxy";
import { getOrbitState } from "@/lib/store";

export async function GET() {
  const upstream = await proxyCrmBackend<Record<string, unknown>>("/api/crm/summary");
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data);
  }

  const state = getOrbitState();
  const totalPipeline = state.deals.reduce((sum, d) => sum + d.valueNgn, 0);
  const closedWon = state.deals
    .filter((d) => d.stage === "Closed Won")
    .reduce((sum, d) => sum + d.valueNgn, 0);
  const weightedForecast = state.deals.reduce(
    (sum, d) => sum + Math.round(d.valueNgn * (d.probability / 100)),
    0
  );
  const qualifiedCount = state.leads.filter(
    (l) => l.stage === "Qualified" || l.stage === "Converted"
  ).length;

  return NextResponse.json({
    persisted: "memory",
    metrics: {
      totalPipelineNgn: totalPipeline,
      closedWonNgn: closedWon,
      weightedForecastNgn: weightedForecast,
      leadsCount: state.leads.length,
      dealsCount: state.deals.length,
      qualifiedLeadsCount: qualifiedCount,
      conversionRatePct: state.leads.length
        ? Math.round((qualifiedCount / state.leads.length) * 1000) / 10
        : 0,
    },
    stageBreakdown: ["Discovery", "Proposal", "Negotiation", "Closed Won"].map((stage) => ({
      stage,
      count: state.deals.filter((d) => d.stage === stage).length,
      valueNgn: state.deals
        .filter((d) => d.stage === stage)
        .reduce((sum, d) => sum + d.valueNgn, 0),
    })),
    regionBreakdown: [
      { id: "lagos", branch: "Lagos Mainland & Island", valueNgn: 23850000, sharePct: 49 },
      { id: "abuja", branch: "Abuja FCT Enterprise", valueNgn: 6250000, sharePct: 13 },
      { id: "ph", branch: "Port Harcourt & Kano", valueNgn: 18500000, sharePct: 38 },
    ],
    monthlyForecast: [
      { month: "Jul", valueM: 28 },
      { month: "Aug", valueM: 34 },
      { month: "Sep", valueM: 41 },
      { month: "Oct", valueM: 46 },
      { month: "Nov", valueM: 53 },
      { month: "Dec", valueM: Math.max(25, Math.round(totalPipeline / 1_000_000)) },
    ],
  });
}
