"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  BellRing,
  Bot,
  CalendarCheck,
  Check,
  ExternalLink,
  Languages,
  Lightbulb,
  PhoneIncoming,
  Play,
  Sparkles,
  UserCheck,
  Volume2,
  X,
} from "lucide-react";
import { AppNav } from "@/components/AppNav";
import {
  formatInterpreterPairBadge,
  type InterpreterCaptionState,
} from "@/components/call/types";
import { AvailabilityCalendar } from "@/components/team/AvailabilityCalendar";
import { adminWsUrl, apiFetch } from "@/lib/api";

interface TeamOverview {
  handoffs: Array<{
    id: string;
    call_id: string;
    role: string;
    team_member_id: string | null;
    person_name: string;
    reason: string;
    status: string;
    calendar_slot: string | null;
    slack_card: Record<string, unknown>;
    requested_at: string;
    joined_at: string | null;
    team_invite_code?: string;
    call: {
      prospect_name: string;
      prospect_company: string;
      features_shown: string[];
      bant: Record<string, unknown>;
      intent_score: number;
      status: string;
    } | null;
  }>;
  active_calls: Array<{
    id: string;
    prospect_name: string;
    prospect_company: string;
    intent_score: number;
    active_agent: string;
    language: string;
    features_shown: string[];
    interpreter_mode?: boolean;
    team_language?: string;
    latest_interpreter?: {
      text?: string;
      original_text?: string;
      source_lang?: string;
      lang?: string;
      source_speaker?: string;
      ts?: string;
      tts_unavailable?: boolean;
    } | null;
  }>;
  team_members: Array<{
    id: string;
    name: string;
    role: string;
    email: string;
    calendar_id?: string;
    slack_handle: string;
    is_available?: boolean;
  }>;
  knowledge_suggestions: Array<{
    id: string;
    call_id: string | null;
    question: string;
    answer: string;
    source_quote: string;
    status: string;
  }>;
  features: Array<{ id: string; name: string; page: string }>;
  integrations_mocked: Record<string, boolean>;
}

type HandoffItem = TeamOverview["handoffs"][number];

interface BookedMeeting {
  id: string;
  member_name: string;
  role: string;
  prospect_name: string;
  prospect_company: string;
  prospect_email: string;
  start_at: string;
  invite_status: string;
}

/** Build a Handoff Queue card straight from a live handoff.requested payload (before refetch). */
function handoffFromEvent(
  callId: string,
  d: Record<string, unknown>,
  activeCalls: TeamOverview["active_calls"]
): HandoffItem {
  const call = activeCalls.find((c) => c.id === callId);
  return {
    id: typeof d.handoff_id === "string" ? d.handoff_id : `pending-${callId}-${String(d.ts || Date.now())}`,
    call_id: callId,
    role: String(d.role || "sales"),
    team_member_id: typeof d.team_member_id === "string" ? d.team_member_id : null,
    person_name: String(d.person || ""),
    reason: String(d.reason || ""),
    status: String(d.status || "notified"),
    calendar_slot: typeof d.calendar_slot === "string" ? d.calendar_slot : null,
    slack_card: (d.slack_card as Record<string, unknown>) || {},
    requested_at: String(d.ts || new Date().toISOString()),
    joined_at: null,
    team_invite_code: typeof d.team_invite_code === "string" ? d.team_invite_code : undefined,
    // A handoff event only fires on a live call, so the call is active
    call: {
      prospect_name: call?.prospect_name || "",
      prospect_company: call?.prospect_company || "",
      features_shown: call?.features_shown || [],
      bant: {},
      intent_score: call?.intent_score ?? 0,
      status: "active",
    },
  };
}

interface WhisperMessage {
  id: string;
  call_id: string;
  hint_for_human: string;
  intent_score?: number;
  competitor_mentioned?: string | null;
  confusion?: boolean;
  ts: string;
}

export default function TeamConsolePage() {
  const [data, setData] = useState<TeamOverview | null>(null);
  const [whispers, setWhispers] = useState<WhisperMessage[]>([]);
  const [interpreterEnabledByCall, setInterpreterEnabledByCall] = useState<Record<string, boolean>>({});
  const [interpreterCaptionsByCall, setInterpreterCaptionsByCall] = useState<
    Record<string, InterpreterCaptionState>
  >({});
  const [interpreterTtsUnavailableByCall, setInterpreterTtsUnavailableByCall] = useState<
    Record<string, boolean>
  >({});
  const [selectedCallId, setSelectedCallId] = useState<string>("");
  const [commandToast, setCommandToast] = useState<string>("");
  const [ringEnabled, setRingEnabled] = useState(true);
  const [suggestionError, setSuggestionError] = useState<string>("");
  const [meetings, setMeetings] = useState<BookedMeeting[]>([]);

  function playIncomingRing() {
    if (!ringEnabled || typeof window === "undefined") return;
    try {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      [0, 0.28].forEach((offset) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = offset === 0 ? 740 : 988;
        gain.gain.setValueAtTime(0.08, ctx.currentTime + offset);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + offset + 0.24);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(ctx.currentTime + offset);
        osc.stop(ctx.currentTime + offset + 0.25);
      });
    } catch {
      // Ignore autoplay blocks
    }
  }

  async function refresh() {
    const res = await apiFetch<TeamOverview>("/api/team/overview");
    setData(res);
    setInterpreterEnabledByCall((prev) => {
      const next = { ...prev };
      for (const c of res.active_calls) {
        if (typeof c.interpreter_mode === "boolean") {
          next[c.id] = c.interpreter_mode;
        }
      }
      return next;
    });
    setInterpreterCaptionsByCall((prev) => {
      const next = { ...prev };
      for (const c of res.active_calls) {
        const li = c.latest_interpreter;
        if (li && li.text) {
          next[c.id] = {
            translated: li.text,
            original: li.original_text || "",
            srcLang: li.source_lang || c.language,
            tgtLang: li.lang || c.team_language || "en-NG",
            speaker: li.source_speaker || c.prospect_name || "Prospect",
            ts: li.ts || new Date().toISOString(),
            ttsUnavailable: Boolean(li.tts_unavailable),
          };
        }
      }
      return next;
    });
    // Functional update: refresh() also runs from the WebSocket closure, where
    // selectedCallId is stale; keep the current pick while that call is still live.
    setSelectedCallId((cur) =>
      cur && res.active_calls.some((c) => c.id === cur) ? cur : res.active_calls[0]?.id || ""
    );
  }

  async function loadMeetings() {
    const res = await apiFetch<{ meetings: BookedMeeting[] }>("/api/scheduling/meetings");
    setMeetings(res.meetings);
  }

  async function cancelMeeting(id: string) {
    await apiFetch(`/api/scheduling/meetings/${id}/cancel`, { method: "POST" });
    await loadMeetings();
  }

  useEffect(() => {
    void refresh().catch(() => undefined);
    void loadMeetings().catch(() => undefined);
    let disposed = false;
    let retries = 0;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let ws: WebSocket | null = null;
    const refetchTimers = new Set<ReturnType<typeof setTimeout>>();

    const handleMessage = (evt: MessageEvent) => {
      try {
        const msg = JSON.parse(evt.data as string) as {
          type: string;
          call_id: string;
          data: Record<string, unknown>;
        };
        if (msg.type === "coach.whisper") {
          setWhispers((prev) => [
            {
              id: `${Date.now()}-${Math.random()}`,
              call_id: msg.call_id,
              hint_for_human: String(msg.data.hint_for_human || ""),
              intent_score: Number(msg.data.intent_score || 0),
              competitor_mentioned: (msg.data.competitor_mentioned as string) || null,
              confusion: Boolean(msg.data.confusion),
              ts: new Date().toLocaleTimeString(),
            },
            ...prev.slice(0, 15),
          ]);
        } else if (msg.type === "interpreter.started") {
          setInterpreterEnabledByCall((prev) => ({ ...prev, [msg.call_id]: true }));
        } else if (msg.type === "interpreter.toggled") {
          setInterpreterEnabledByCall((prev) => ({
            ...prev,
            [msg.call_id]: Boolean(msg.data.enabled),
          }));
        } else if (msg.type === "interpreter.tts_unavailable") {
          setInterpreterTtsUnavailableByCall((prev) => ({ ...prev, [msg.call_id]: true }));
        } else if (msg.type === "interpreter.turn" && msg.data.to === "team") {
          setInterpreterEnabledByCall((prev) => ({ ...prev, [msg.call_id]: true }));
          setInterpreterCaptionsByCall((prev) => ({
            ...prev,
            [msg.call_id]: {
              translated: String(msg.data.translated || ""),
              original: String(msg.data.original || ""),
              srcLang: String(msg.data.src || "hi"),
              tgtLang: String(msg.data.tgt || "en-NG"),
              speaker: String(msg.data.speaker || "Prospect"),
              ts: new Date().toLocaleTimeString(),
              ttsUnavailable: Boolean(msg.data.tts_unavailable),
            },
          }));
        }
        if (msg.type === "handoff.requested") {
          playIncomingRing();
          // Show the card from the event right away (the server persists the row before
          // broadcasting and sends its id + join code), then reconcile with the server.
          setData((prev) => {
            if (!prev) return prev;
            const card = handoffFromEvent(msg.call_id, msg.data || {}, prev.active_calls);
            if (prev.handoffs.some((h) => h.id === card.id)) return prev;
            return { ...prev, handoffs: [card, ...prev.handoffs] };
          });
          const t = setTimeout(() => {
            refetchTimers.delete(t);
            if (!disposed) void refresh().catch(() => undefined);
          }, 1500);
          refetchTimers.add(t);
        }
        if (msg.type === "meeting.scheduled" || msg.type === "meeting.cancelled") {
          void loadMeetings().catch(() => undefined);
        }
        if (msg.type === "handoff.requested" || msg.type === "call.started" || msg.type === "call.ended") {
          void refresh().catch(() => undefined);
        }
      } catch {
        // ignore
      }
    };

    // Reconnect with backoff (same pattern as the call room) unless the page unmounted.
    const connect = () => {
      const sock = new WebSocket(adminWsUrl("/ws/team"));
      ws = sock;
      sock.onopen = () => {
        // Catch up on anything missed while disconnected
        if (retries > 0) void refresh().catch(() => undefined);
        retries = 0;
      };
      sock.onmessage = handleMessage;
      sock.onclose = () => {
        if (ws === sock) ws = null;
        if (disposed) return;
        retryTimer = setTimeout(connect, Math.min(4000, 400 * 2 ** retries));
        retries += 1;
      };
    };
    connect();

    return () => {
      disposed = true;
      if (retryTimer) clearTimeout(retryTimer);
      refetchTimers.forEach((t) => clearTimeout(t));
      refetchTimers.clear();
      const sock = ws;
      ws = null;
      sock?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function assignOwner(handoffId: string, memberId: string) {
    await apiFetch(`/api/team/handoffs/${handoffId}/assign`, {
      method: "POST",
      body: JSON.stringify({ team_member_id: memberId }),
    });
    await refresh();
  }

  async function sendCommand(command: string, payload: Record<string, unknown> = {}) {
    if (!selectedCallId) return;
    await apiFetch(`/api/team/calls/${selectedCallId}/command`, {
      method: "POST",
      body: JSON.stringify({ command, payload }),
    });
    setCommandToast(`Sent command: ${command}`);
    setTimeout(() => setCommandToast(""), 2500);
  }

  async function reviewSuggestion(id: string, decision: "approved" | "rejected") {
    setSuggestionError("");
    try {
      await apiFetch(`/api/team/knowledge-suggestions/${id}/review`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
    } catch {
      // The API refuses to publish an empty / "needs review" answer into the FAQ
      setSuggestionError(
        decision === "approved"
          ? "This suggestion has no real answer yet, so it can't be approved. Reject it instead."
          : "Could not update this suggestion. Try again."
      );
      return;
    }
    await refresh();
  }

  return (
    <div className="min-h-screen bg-[#FFFEFA] text-[#171638]">
      <AppNav />

      <main className="max-w-7xl mx-auto px-6 py-8 space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-[#171638]">Team Console — Human-in-Loop</h1>
            <p className="text-sm text-[#525072] mt-1">
              Live handoff briefings, AI Coach whisper hints, agent screen commands, and FAQ approvals
            </p>
          </div>
          {data && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() => setRingEnabled((v) => !v)}
                className={`px-3 py-1 rounded-full border font-semibold flex items-center gap-1.5 transition ${
                  ringEnabled
                    ? "bg-[#FFD21F]/35 border-[#FFD21F] text-[#171638]"
                    : "bg-white border-[#171638]/12 text-[#525072]"
                }`}
              >
                <Volume2 className="h-3.5 w-3.5 text-[#702CF5]" />
                Ring Sound: {ringEnabled ? "On" : "Muted"}
              </button>
              <span className="px-3 py-1 rounded-full bg-white border border-[#E9D5FF] text-[#171638] font-medium">
                Slack: {data.integrations_mocked.slack ? "Mock Console Mode" : "Live Webhook"}
              </span>
              <span className="px-3 py-1 rounded-full bg-[#E9D5FF]/60 border border-[#E9D5FF] text-[#702CF5] font-semibold">
                Active Calls: {data.active_calls.length}
              </span>
            </div>
          )}
        </div>

        {/* Incoming Call Ring Alert Banner */}
        {data &&
          data.handoffs
            .filter((h) => h.call?.status === "active" && (h.status === "notified" || h.status === "requested"))
            .slice(0, 1)
            .map((incoming) => (
              <div
                key={`ring-${incoming.id}`}
                className="rounded-2xl bg-gradient-to-r from-[#F5F0FF] via-white to-[#FFFBEB] border-2 border-[#702CF5] p-5 flex flex-wrap items-center justify-between gap-4 shadow-[0_14px_40px_rgba(112,44,245,0.16)]"
              >
                <div className="flex items-start gap-3.5">
                  <div className="h-11 w-11 rounded-full bg-[#FFD21F] border-2 border-white flex items-center justify-center shrink-0 animate-pulse shadow-sm">
                    <PhoneIncoming className="h-5 w-5 text-[#171638]" />
                  </div>
                  <div>
                    <div className="text-xs font-bold uppercase tracking-wider text-[#702CF5]">
                      Incoming Live Call Handoff · Ringing {incoming.person_name}
                    </div>
                    <div className="text-base font-bold text-[#171638] mt-0.5">
                      {incoming.call?.prospect_company || "Live Prospect"} ({incoming.role})
                    </div>
                    <p className="text-xs text-[#525072] mt-0.5">{incoming.reason}</p>
                  </div>
                </div>
                <Link
                  href={`/call/${incoming.call_id}?role=team&member=${encodeURIComponent(incoming.person_name || "Joy")}&code=${encodeURIComponent(incoming.team_invite_code || "")}`}
                  className="rounded-xl bg-[#702CF5] hover:bg-[#5E22D4] px-5 py-2.5 text-sm font-bold text-white flex items-center gap-2 shadow-lg shadow-[#702CF5]/25 transition"
                >
                  <PhoneIncoming className="h-4 w-4" />
                  Answer & Join Live Call
                </Link>
              </div>
            ))}

        {/* Team Calendar Status Strip */}
        {data && data.team_members.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {data.team_members.map((m) => (
              <div
                key={m.id}
                className="px-3 py-1.5 rounded-xl bg-white border border-[#E9D5FF] text-xs flex items-center gap-2 shadow-2xs"
              >
                <CalendarCheck className="h-3.5 w-3.5 text-[#702CF5]" />
                <span className="font-semibold text-[#171638]">{m.name}</span>
                <span className="text-[#525072]">({m.role})</span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                    m.is_available !== false
                      ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                      : "bg-[#FFD21F]/35 text-[#171638] border border-[#FFD21F]"
                  }`}
                >
                  {m.is_available !== false ? "Free" : "Busy"}
                </span>
              </div>
            ))}
          </div>
        )}

        <AvailabilityCalendar refreshKey={meetings} />

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Incoming Handoffs */}
          <section className="lg:col-span-7 space-y-4">
            <div
              data-testid="booked-meetings"
              className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs space-y-2"
            >
              <h2 className="text-base font-bold text-[#171638]">Booked Meetings</h2>
              {meetings.length === 0 ? (
                <p className="text-xs text-[#525072]">No upcoming meetings.</p>
              ) : (
                meetings.map((m) => (
                  <div
                    key={m.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-[#171638]/10 p-3 text-xs text-[#171638]"
                  >
                    <div>
                      <div className="font-semibold">
                        {new Date(m.start_at).toLocaleString()} · {m.member_name} ({m.role})
                      </div>
                      <div className="text-[#525072]">
                        {m.prospect_name} {m.prospect_company && `· ${m.prospect_company}`} ·{" "}
                        {m.prospect_email} · invite {m.invite_status}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void cancelMeeting(m.id)}
                      className="px-2.5 py-1 rounded-lg bg-[#F4F3F8] hover:bg-rose-50 hover:text-rose-600 font-medium transition"
                    >
                      Cancel
                    </button>
                  </div>
                ))
              )}
            </div>
            <h2 className="text-base font-bold text-[#171638] flex items-center gap-2">
              <BellRing className="h-4 w-4 text-[#702CF5]" />
              Handoff Queue & Slack Cards
            </h2>

            {!data || data.handoffs.length === 0 ? (
              <div className="rounded-2xl bg-white border border-[#E9D5FF] p-6 text-sm text-[#525072] shadow-xs">
                No handoffs triggered yet. Ask MetaMate about discounts, contracts, or click
                &ldquo;Talk to a human&rdquo; in a call to see live routing + Slack briefing cards here.
              </div>
            ) : (
              data.handoffs.map((h) => (
                <div
                  key={h.id}
                  className="rounded-2xl bg-white border border-[#E9D5FF] p-5 space-y-4 shadow-xs"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-bold text-[#171638]">
                          {h.call?.prospect_company || "Live Prospect"}
                        </span>
                        <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-[#E9D5FF]/60 text-[#702CF5] border border-[#E9D5FF]">
                          {h.role} · {h.status}
                        </span>
                      </div>
                      <p className="text-xs text-[#525072] mt-1">
                        Prospect: {h.call?.prospect_name || "Visitor"} · Intent:{" "}
                        <strong className="text-[#171638]">{h.call?.intent_score ?? 0}/100</strong>
                      </p>
                    </div>

                    <Link
                      href={`/call/${h.call_id}?role=team&member=${encodeURIComponent(h.person_name || "Amaka Okafor")}&code=${encodeURIComponent(h.team_invite_code || "")}`}
                      className="rounded-xl bg-[#702CF5] hover:bg-[#5E22D4] px-3.5 py-2 text-xs font-semibold text-white flex items-center gap-1.5 shadow-sm transition"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Join call
                    </Link>
                  </div>

                  <div className="rounded-xl bg-[#FFFEFA] border border-[#171638]/10 p-3.5 text-xs space-y-1.5">
                    <div className="text-[#171638]">
                      <strong className="text-[#171638]">Question / Reason:</strong> {h.reason}
                    </div>
                    <div className="text-[#525072]">
                      <strong className="text-[#171638]">Features seen:</strong>{" "}
                      {(h.call?.features_shown ?? []).join(", ") || "Discovery"}
                    </div>
                    {h.calendar_slot && (
                      <div className="rounded-lg bg-[#FFD21F]/25 border border-[#FFD21F] px-2.5 py-1 text-[#171638] font-medium">
                        {/* Only "scheduled" means a real calendar event exists */}
                        {h.status === "scheduled"
                          ? `Calendar busy — booked next free slot: ${h.calendar_slot}`
                          : `Busy — proposed time ${h.calendar_slot} (not booked; confirm with the prospect)`}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <div className="flex items-center gap-2">
                      <UserCheck className="h-4 w-4 text-[#702CF5]" />
                      <span className="text-xs text-[#525072]">Owner:</span>
                      <select
                        value={h.team_member_id || ""}
                        disabled={h.id.startsWith("pending-")}
                        onChange={(e) => void assignOwner(h.id, e.target.value)}
                        className="rounded-lg bg-[#FFFEFA] border border-[#171638]/15 px-2.5 py-1.5 text-xs text-[#171638]"
                      >
                        <option value="">Assign owner...</option>
                        {data.team_members.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.name} ({m.role})
                          </option>
                        ))}
                      </select>
                    </div>
                    <span className="text-[11px] font-medium text-[#525072]">
                      Assigned: {h.person_name || "Unassigned"}
                    </span>
                  </div>
                </div>
              ))
            )}
          </section>

          {/* Whisper Panel + Human -> AI Commands */}
          <section className="lg:col-span-5 space-y-5">
            <div className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-[#171638] flex items-center gap-2">
                  <Bot className="h-4 w-4 text-[#702CF5]" />
                  Live Whisper & Agent Remote
                </h2>
                {commandToast && <span className="text-xs font-semibold text-emerald-700">{commandToast}</span>}
              </div>

              {data && data.active_calls.length > 0 ? (
                <>
                  <select
                    value={selectedCallId}
                    onChange={(e) => setSelectedCallId(e.target.value)}
                    className="w-full rounded-xl bg-[#FFFEFA] border border-[#171638]/15 px-3 py-2 text-xs font-medium text-[#171638]"
                  >
                    {data.active_calls.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.prospect_company || c.prospect_name || c.id.slice(0, 8)} ({c.language})
                      </option>
                    ))}
                  </select>

                  <div>
                    <div className="text-xs font-semibold text-[#525072] mb-2">
                      Command AI to drive screen while you speak:
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {data.features.slice(0, 5).map((f) => (
                        <button
                          key={f.id}
                          type="button"
                          onClick={() => void sendCommand("show_feature", { feature_id: f.id })}
                          className="px-3 py-1.5 rounded-lg bg-[#FFFEFA] hover:bg-[#F5F0FF] border border-[#E9D5FF] text-xs font-medium text-[#171638] flex items-center gap-1 transition"
                        >
                          <Play className="h-3 w-3 text-[#702CF5]" />
                          {f.name}
                        </button>
                      ))}
                      <button
                        type="button"
                        onClick={() => void sendCommand("show_roi")}
                        className="px-3 py-1.5 rounded-lg bg-[#FFD21F]/30 hover:bg-[#FFD21F]/50 border border-[#FFD21F] text-xs font-semibold text-[#171638] transition"
                      >
                        Show ROI Overlay
                      </button>
                      <button
                        type="button"
                        onClick={() => void sendCommand("transfer_to_metamate")}
                        className="px-3 py-1.5 rounded-lg bg-[#E9D5FF]/60 hover:bg-[#E9D5FF] border border-[#702CF5]/30 text-xs font-semibold text-[#702CF5] transition"
                      >
                        Back to MetaMate
                      </button>
                    </div>
                  </div>
                </>
              ) : (
                <p className="text-xs text-[#525072]">
                  No active call right now — start a demo to control the agent screen remotely.
                </p>
              )}

              <div className="border-t border-[#171638]/[0.08] pt-3">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="text-xs font-bold text-[#702CF5] flex items-center gap-1.5">
                    <Languages className="h-3.5 w-3.5 text-[#702CF5]" />
                    Interpreter (Team-only Captions)
                    {selectedCallId && interpreterCaptionsByCall[selectedCallId] && (
                      <span className="px-2 py-0.5 rounded-full bg-[#E9D5FF]/70 border border-[#E9D5FF] text-[10px] font-bold text-[#171638]">
                        {formatInterpreterPairBadge(
                          interpreterCaptionsByCall[selectedCallId].srcLang,
                          interpreterCaptionsByCall[selectedCallId].tgtLang
                        )}
                      </span>
                    )}
                    {selectedCallId && interpreterTtsUnavailableByCall[selectedCallId] && (
                      <span className="px-2 py-0.5 rounded-full bg-[#FFD21F]/30 border border-[#FFD21F] text-[10px] font-semibold text-[#171638]">
                        beta / captions only
                      </span>
                    )}
                  </div>
                  {selectedCallId && (
                    <button
                      type="button"
                      onClick={() => {
                        const next = !interpreterEnabledByCall[selectedCallId];
                        setInterpreterEnabledByCall((prev) => ({
                          ...prev,
                          [selectedCallId]: next,
                        }));
                        void sendCommand("interpreter_toggle", { enabled: next });
                      }}
                      className={`px-2.5 py-0.5 rounded-full border text-[10px] font-semibold transition ${
                        interpreterEnabledByCall[selectedCallId]
                          ? "bg-[#702CF5] border-[#702CF5] text-white"
                          : "bg-[#FFFEFA] border-[#171638]/15 text-[#525072]"
                      }`}
                    >
                      {interpreterEnabledByCall[selectedCallId] ? "Interpreter On" : "Interpreter Off"}
                    </button>
                  )}
                </div>
                {selectedCallId && interpreterCaptionsByCall[selectedCallId] ? (
                  <div
                    data-testid="team-console-interpreter-card"
                    className="rounded-xl bg-[#F8F5FF] border border-[#702CF5]/30 p-3 space-y-1 mb-3"
                  >
                    <p className="text-base font-bold text-[#171638] leading-snug">
                      {interpreterCaptionsByCall[selectedCallId].translated}
                    </p>
                    {interpreterCaptionsByCall[selectedCallId].original && (
                      <p className="text-xs text-[#525072]">
                        {interpreterCaptionsByCall[selectedCallId].original}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-[#525072] mb-3">
                    When a non-English prospect speaks while a teammate is on the call, live English
                    translations appear here.
                  </p>
                )}
              </div>

              <div className="border-t border-[#171638]/[0.08] pt-3">
                <div className="text-xs font-semibold text-[#171638] mb-2 flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-[#FFD21F] fill-[#FFD21F]" />
                  Coach Whisper Hints (Team-only)
                </div>
                <div className="space-y-2 max-h-48 overflow-y-auto">
                  {whispers.length === 0 ? (
                    <p className="text-xs text-[#525072]">
                      Coach analyzes every prospect turn asynchronously and posts hints here.
                    </p>
                  ) : (
                    whispers.map((w) => (
                      <div
                        key={w.id}
                        className="rounded-lg bg-[#FFFEFA] border border-[#E9D5FF] p-2.5 text-xs"
                      >
                        <div className="flex justify-between text-[10px] font-medium text-[#702CF5] mb-0.5">
                          <span>Intent {w.intent_score ?? 0}/100</span>
                          <span className="text-[#525072]">{w.ts}</span>
                        </div>
                        <p className="text-[#171638]">{w.hint_for_human}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>

            {/* Learn-from-human Knowledge Suggestions */}
            <div className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs space-y-3">
              <h2 className="text-base font-bold text-[#171638] flex items-center gap-2">
                <Lightbulb className="h-4 w-4 text-[#FFD21F]" />
                Knowledge Suggestions (Human Approval)
              </h2>
              {suggestionError && <p className="text-xs text-rose-600 font-medium">{suggestionError}</p>}
              {data?.knowledge_suggestions.map((s) => (
                <div
                  key={s.id}
                  className="rounded-xl bg-[#FFFEFA] border border-[#171638]/10 p-3.5 space-y-2 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-semibold text-[#171638]">{s.question}</div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                        s.status === "approved"
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          : s.status === "rejected"
                            ? "bg-rose-50 text-rose-700 border border-rose-200"
                            : "bg-[#FFD21F]/30 text-[#171638] border border-[#FFD21F]"
                      }`}
                    >
                      {s.status}
                    </span>
                  </div>
                  <p className="text-[#525072]">{s.answer}</p>
                  {s.status === "pending" && (
                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => void reviewSuggestion(s.id, "approved")}
                        className="px-3 py-1 rounded-lg bg-[#702CF5] hover:bg-[#5E22D4] text-white font-semibold flex items-center gap-1 transition"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve into FAQ
                      </button>
                      <button
                        type="button"
                        onClick={() => void reviewSuggestion(s.id, "rejected")}
                        className="px-3 py-1 rounded-lg bg-[#F4F3F8] hover:bg-[#E9D5FF]/50 text-[#171638] font-medium flex items-center gap-1 transition"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
