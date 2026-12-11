"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Orbit, Lock } from "lucide-react";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("demo@orbitcrm.test");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!res.ok) {
        const data = (await res.json()) as { error?: string };
        setError(data.error ?? "Sign-in failed");
        return;
      }
      router.push("/dashboard");
    } catch {
      setError("Network error while signing in");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#FFFEFA] flex items-center justify-center p-6">
      <div className="w-full max-w-md rounded-3xl bg-white border border-[#E9D5FF] p-8 shadow-[0_24px_70px_rgba(112,44,245,0.14)] text-[#171638]">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-10 w-10 rounded-xl bg-[#702CF5] flex items-center justify-center shadow-sm shadow-[#702CF5]/25">
            <Orbit className="h-5 w-5 text-white" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-[#171638]">Orbit CRM Sign In</h1>
            <p className="text-xs text-[#525072]">Sandbox Workspace · Fictional Data Only</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-[#171638] mb-1.5">Work Email</label>
            <input
              data-testid="login-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3.5 py-2.5 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#171638] mb-1.5">Password</label>
            <input
              data-testid="login-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter demo password"
              className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3.5 py-2.5 text-sm text-[#171638] focus:border-[#702CF5] focus:outline-none"
            />
          </div>
          {error && <p className="text-xs text-rose-600 font-medium">{error}</p>}
          <button
            data-testid="login-submit"
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-[#702CF5] hover:bg-[#5E22D4] text-white font-semibold py-2.5 text-sm flex items-center justify-center gap-2 shadow-md shadow-[#702CF5]/25 transition disabled:opacity-60"
          >
            <Lock className="h-4 w-4" />
            {loading ? "Signing in..." : "Sign in to Orbit CRM"}
          </button>
        </form>
      </div>
    </div>
  );
}
