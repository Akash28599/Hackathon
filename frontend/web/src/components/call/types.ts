export interface TranscriptTurn {
  speaker: string;
  role: string;
  text: string;
  lang: string;
  latency_ms?: number;
  ts: string;
  audio_b64?: string | null;
  audio_mime?: string;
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
  estimated_monthly_value_ngn: number;
  estimated_plan_cost_ngn: number;
  estimated_net_monthly_ngn: number;
  note: string;
}
