import { useSyncExternalStore } from "react";

/** Admin console session (token from POST /api/admin/login), kept in localStorage. */

const KEY = "metamate_admin_session";
const listeners = new Set<() => void>();

interface StoredSession {
  token: string;
  exp: number; // unix seconds
  email?: string;
}

function readSession(): StoredSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredSession;
    if (!parsed.token || !parsed.exp || parsed.exp * 1000 <= Date.now()) return null;
    return parsed;
  } catch {
    return null;
  }
}

function notify() {
  listeners.forEach((l) => l());
}

export function getAdminToken(): string | null {
  return readSession()?.token ?? null;
}

export function getAdminEmail(): string | null {
  return readSession()?.email ?? null;
}

export function setAdminSession(token: string, exp: number, email?: string) {
  window.localStorage.setItem(KEY, JSON.stringify({ token, exp, email }));
  notify();
}

export function clearAdminSession() {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(KEY);
  notify();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

/** Current admin token in the browser; null during server rendering and when logged out. */
export function useAdminToken(): string | null {
  return useSyncExternalStore(subscribe, getAdminToken, () => null);
}

/** False during server rendering / hydration, true once running in the browser. */
export function useIsClient(): boolean {
  return useSyncExternalStore(
    () => () => {},
    () => true,
    () => false
  );
}
