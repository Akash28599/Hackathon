import { NextResponse } from "next/server";
import { getDemoCredentials } from "@/lib/server-env";
import { resetOrbitState } from "@/lib/store";

export async function POST(req: Request) {
  const creds = getDemoCredentials();
  const supplied = req.headers.get("x-demo-reset-token") ?? "";
  if (creds.resetToken && supplied && supplied !== creds.resetToken) {
    return NextResponse.json({ error: "Invalid reset token" }, { status: 403 });
  }
  const state = resetOrbitState();
  return NextResponse.json({
    ok: true,
    reset: true,
    leads_count: state.leads.length,
    deals_count: state.deals.length,
  });
}
