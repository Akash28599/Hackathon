import { clearAdminSession, getAdminToken } from "@/lib/auth";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export function wsUrl(path: string): string {
  const base = API_URL.replace(/^http/, "ws");
  return `${base}${path}`;
}

/** WebSocket URL for admin-only sockets (/ws/team, /ws/setup/*): browsers can't set headers. */
export function adminWsUrl(path: string): string {
  const token = getAdminToken();
  const sep = path.includes("?") ? "&" : "?";
  return token ? `${wsUrl(path)}${sep}token=${encodeURIComponent(token)}` : wsUrl(path);
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAdminToken();
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (res.status === 401 && token) {
    // Session expired or credentials rotated: drop it so the admin guard sends us to /login
    clearAdminSession();
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return (await res.json()) as T;
}

export const LANGUAGES = [
  { code: "en-IN", label: "Indian English", short: "EN-IN", beta: false },
  { code: "en-NG", label: "Nigerian English", short: "EN-NG", beta: false },
  { code: "pcm", label: "Nigerian Pidgin", short: "Pidgin", beta: true },
  { code: "yo", label: "Yorùbá", short: "YO", beta: false },
  { code: "ha", label: "Hausa", short: "HA", beta: true },
  { code: "ig", label: "Igbo", short: "IG", beta: true },
  { code: "hi", label: "Hindi (हिन्दी)", short: "HI", beta: true },
] as const;
