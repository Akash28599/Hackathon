export interface TranscriptTurn {
  id?: string;
  speaker: string;
  role: string;
  text: string;
  lang: string;
  latency_ms?: number;
  ts: string;
  audience?: "all" | "prospect" | "team";
  original_text?: string;
  source_lang?: string;
  source_speaker?: string;
  source_role?: string;
  tts_unavailable?: boolean;
  audio_b64?: string | null;
  audio_mime?: string;
  step_sync?: boolean;
}

export interface InterpreterCaptionState {
  translated: string;
  original: string;
  srcLang: string;
  tgtLang: string;
  speaker: string;
  ts: string;
  ttsUnavailable?: boolean;
}

const NATIVE_LANG_BADGE: Record<string, string> = {
  hi: "हिंदी",
  yo: "Yorùbá",
  ha: "Hausa",
  ig: "Igbo",
  pcm: "Pidgin",
  "en-NG": "EN",
  "en-IN": "EN",
  en: "EN",
};

const FULL_LANG_NAME: Record<string, string> = {
  hi: "Hindi",
  yo: "Yorùbá",
  ha: "Hausa",
  ig: "Igbo",
  pcm: "Nigerian Pidgin",
  "en-NG": "English",
  "en-IN": "English",
  en: "English",
};

export function shortLangCode(code?: string): string {
  const c = (code || "").trim();
  if (!c) return "EN";
  if (c.toLowerCase().startsWith("en")) return "EN";
  return c.toUpperCase();
}

export function nativeLangBadge(code?: string): string {
  const c = (code || "").trim();
  return NATIVE_LANG_BADGE[c] ?? shortLangCode(c);
}

export function fullLangName(code?: string): string {
  const c = (code || "").trim();
  return FULL_LANG_NAME[c] ?? (c || "English");
}

export function formatInterpreterPairBadge(srcLang?: string, tgtLang?: string): string {
  return `${nativeLangBadge(srcLang)} → ${nativeLangBadge(tgtLang || "en")}`;
}

export interface BrainTraceItem {
  id: string;
  label: string;
  detail: string;
  kind: "tool" | "guardrail" | "handoff" | "latency" | "switch" | "coach" | "interpreter";
  ts: string;
}

export interface RoiOverlay {
  team_size: number;
  hours_saved_per_week: number;
  total_weekly_hours_saved: number;
  leads_per_month?: number;
  cold_lead_pct?: number;
  avg_deal_value_ngn?: number;
  revenue_leaking_ngn?: number;
  time_savings_ngn?: number;
  plan_name?: string;
  payback_days?: number;
  estimated_monthly_value_ngn: number;
  estimated_plan_cost_ngn: number;
  estimated_net_monthly_ngn: number;
  note: string;
}
