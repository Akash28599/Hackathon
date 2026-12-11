export interface TranscriptTurn {
  id?: string;
  speaker: string;
  role: string;
  text: string;
  lang: string;
  latency_ms?: number;
  ts: string;
  audio_b64?: string | null;
  audio_mime?: string;
  step_sync?: boolean;
}

export interface BrainTraceItem {
  id: string;
  label: string;
  detail: string;
  kind: "tool" | "guardrail" | "handoff" | "latency" | "switch" | "coach";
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
