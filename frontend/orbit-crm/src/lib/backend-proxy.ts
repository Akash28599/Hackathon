import { getEnvValue } from "@/lib/server-env";

function candidateBaseUrls(): string[] {
  const candidates = [
    process.env.ORBIT_API_URL,
    process.env.API_URL,
    "http://127.0.0.1:8001",
    getEnvValue("API_URL"),
    "http://127.0.0.1:8000",
  ]
    .filter((v): v is string => Boolean(v && v.trim()))
    .map((v) => v.trim().replace(/\/$/, ""));

  return Array.from(new Set(candidates));
}

export async function proxyCrmBackend<T>(
  path: string,
  init: RequestInit = {}
): Promise<{ ok: boolean; status: number; data: T | null }> {
  for (const base of candidateBaseUrls()) {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 4500);
      const res = await fetch(`${base}${path}`, {
        ...init,
        cache: "no-store",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          ...(init.headers ?? {}),
        },
      });
      clearTimeout(timer);
      const contentType = res.headers.get("content-type") ?? "";
      if (!contentType.includes("application/json")) {
        continue;
      }
      const data = (await res.json()) as T & { detail?: string };
      // Verify response comes from our FastAPI CRM router (not another local server)
      if (
        res.ok &&
        typeof data === "object" &&
        data !== null &&
        ("persisted" in data || "leads" in data || "deals" in data || "lead" in data || "deal" in data || "ok" in data)
      ) {
        return { ok: true, status: res.status, data };
      }
      if (res.status >= 400 && res.status < 500) {
        return { ok: false, status: res.status, data };
      }
    } catch {
      // Try next backend candidate URL
    }
  }
  return { ok: false, status: 503, data: null };
}
