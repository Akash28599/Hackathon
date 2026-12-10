import { NextResponse } from "next/server";
import { proxyCrmBackend } from "@/lib/backend-proxy";
import { getDemoCredentials } from "@/lib/server-env";
import { resetOrbitState } from "@/lib/store";

export async function POST(req: Request) {
  const creds = getDemoCredentials();
  const supplied = req.headers.get("x-demo-reset-token") ?? "";
  if (creds.resetToken && supplied && supplied !== creds.resetToken) {
    return NextResponse.json({ error: "Invalid reset token" }, { status: 403 });
  }

  const upstream = await proxyCrmBackend<{
    ok: boolean;
    reset: boolean;
    leads_count: number;
    deals_count: number;
    persisted?: string;
  }>("/api/crm/reset", {
    method: "POST",
    headers: supplied ? { "x-demo-reset-token": supplied } : {},
  });

  const state = resetOrbitState();
  if (upstream.ok && upstream.data) {
    return NextResponse.json(upstream.data);
  }
  return NextResponse.json({
    ok: true,
    reset: true,
    persisted: "memory",
    leads_count: state.leads.length,
    deals_count: state.deals.length,
  });
}
