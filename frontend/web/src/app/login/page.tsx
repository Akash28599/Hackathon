"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Lock } from "lucide-react";
import { AppNav } from "@/components/AppNav";
import { apiFetch } from "@/lib/api";
import { setAdminSession } from "@/lib/auth";

function safeNext(next: string | null): string {
  // Only allow same-site paths, never an external URL
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/team";
}

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = safeNext(searchParams.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await apiFetch<{ token: string; expires_at: number; email: string }>(
        "/api/admin/login",
        { method: "POST", body: JSON.stringify({ email, password }) }
      );
      setAdminSession(res.token, res.expires_at, res.email);
      router.replace(next);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      setError(
        msg.includes("429")
          ? "Too many failed attempts. Try again in a few minutes."
          : msg.includes("503")
            ? "Admin login is not configured. Set ADMIN_EMAIL and ADMIN_PASSWORD in .env and restart the API."
            : msg.includes("401")
              ? "Invalid email or password."
              : "Could not reach the MetaMate API."
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      className="w-full max-w-sm rounded-3xl bg-white border border-[#E9D5FF] p-7 shadow-[0_24px_70px_rgba(112,44,245,0.14)]"
    >
      <div className="flex items-center gap-2.5 mb-1">
        <span className="h-9 w-9 rounded-xl bg-[#702CF5] flex items-center justify-center shadow-md shadow-[#702CF5]/25">
          <Lock className="h-4 w-4 text-white" />
        </span>
        <h1 className="text-lg font-bold text-[#171638]">Admin login</h1>
      </div>
      <p className="text-xs text-[#525072] mb-5">
        Setup, Team Console and Analytics are available to admins only.
      </p>

      <label className="block text-xs font-semibold text-[#171638] mb-1" htmlFor="admin-email">
        Email
      </label>
      <input
        id="admin-email"
        data-testid="admin-email"
        type="email"
        autoComplete="username"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        className="w-full mb-4 rounded-xl bg-[#FFFEFA] border border-[#171638]/15 focus:border-[#702CF5] px-3.5 py-2.5 text-sm text-[#171638] outline-none"
      />

      <label className="block text-xs font-semibold text-[#171638] mb-1" htmlFor="admin-password">
        Password
      </label>
      <input
        id="admin-password"
        data-testid="admin-password"
        type="password"
        autoComplete="current-password"
        required
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        className="w-full mb-4 rounded-xl bg-[#FFFEFA] border border-[#171638]/15 focus:border-[#702CF5] px-3.5 py-2.5 text-sm text-[#171638] outline-none"
      />

      {error && (
        <p role="alert" className="mb-4 text-xs text-rose-600 font-medium">
          {error}
        </p>
      )}

      <button
        data-testid="admin-login-submit"
        type="submit"
        disabled={busy}
        className="w-full py-2.5 rounded-xl bg-[#702CF5] hover:bg-[#5E22D4] text-white text-sm font-semibold shadow-md shadow-[#702CF5]/25 disabled:opacity-50 transition"
      >
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}

export default function LoginPage() {
  return (
    <div className="min-h-screen bg-[#FFFEFA] text-[#171638]">
      <AppNav />
      <main className="flex items-center justify-center px-4 py-20">
        <Suspense fallback={null}>
          <LoginForm />
        </Suspense>
      </main>
    </div>
  );
}
