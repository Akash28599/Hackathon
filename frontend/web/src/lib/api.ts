export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export function wsUrl(path: string): string {
  const base = API_URL.replace(/^http/, "ws");
  return `${base}${path}`;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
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
