import { NextResponse } from "next/server";
import { getDemoCredentials } from "@/lib/server-env";

export async function POST(req: Request) {
  const body = (await req.json()) as { email?: string; password?: string };
  const creds = getDemoCredentials();
  const email = (body.email ?? "").trim();
  const password = body.password ?? "";

  const valid =
    email.toLowerCase() === creds.user.toLowerCase() &&
    (creds.pass ? password === creds.pass : password.length > 0);

  if (!valid) {
    return NextResponse.json({ error: "Invalid Orbit CRM demo credentials" }, { status: 401 });
  }

  const res = NextResponse.json({ ok: true, user: creds.user });
  res.cookies.set("orbit_demo_session", "active", {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
  });
  return res;
}
