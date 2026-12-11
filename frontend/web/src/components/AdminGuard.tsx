"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Lock } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAdminToken, useIsClient } from "@/lib/auth";

/** Renders admin pages only for a valid admin session; otherwise redirects to /login. */
export function AdminGuard({ children }: { children: React.ReactNode }) {
  const token = useAdminToken();
  const isClient = useIsClient();
  const router = useRouter();
  const pathname = usePathname();
  const [verifiedToken, setVerifiedToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isClient) return;
    if (!token) {
      router.replace(`/login?next=${encodeURIComponent(pathname || "/team")}`);
      return;
    }
    if (verifiedToken === token) return;
    let active = true;
    apiFetch("/api/admin/me")
      .then(() => {
        if (active) setVerifiedToken(token);
      })
      .catch((err: unknown) => {
        // A 401 has already cleared the session in apiFetch, which re-runs this effect and
        // redirects to /login. Anything else (backend down) is shown without logging out.
        if (active) setError(err instanceof Error ? err.message : "Cannot reach the API");
      });
    return () => {
      active = false;
    };
  }, [isClient, token, verifiedToken, pathname, router]);

  if (token && verifiedToken === token) return <>{children}</>;

  return (
    <div className="min-h-[60vh] flex items-center justify-center text-sm text-[#525072] bg-[#FFFEFA]">
      <span className="flex items-center gap-2 rounded-xl bg-white border border-[#E9D5FF] px-4 py-2.5 shadow-xs">
        <Lock className="h-4 w-4 text-[#702CF5]" />
        {error && token ? `Could not verify admin session (${error}).` : "Checking admin access…"}
      </span>
    </div>
  );
}
