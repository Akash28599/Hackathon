"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AlertTriangle, CheckCircle2, Copy, FileText, Languages, Mail, MessageCircle, MessageSquare, UserCheck } from "lucide-react";
import { AppNav } from "@/components/AppNav";
import { apiFetch } from "@/lib/api";
import { buildWhatsAppRecapUrl } from "@/lib/whatsapp";

interface CallReportResponse {
  call: {
    id: string;
    prospect_name: string;
    prospect_company: string;
    prospect_role: string;
    team_size: number | null;
    language: string;
    intent_score: number;
    is_after_hours: boolean;
    started_at?: string;
  };
  report: {
    summary: string;
    key_topics?: string[];
    action_items?: string[];
    speaker_stats?: {
      user_turns?: number;
      agent_turns?: number;
      team_turns?: number;
      total_turns?: number;
    };
    questions: Array<{ ts?: string; text: string; answered_by: string }>;
    confusion_points: Array<{ ts?: string; reason: string; quote: string }>;
    objections: Array<{ type: string; text: string; resolved: boolean }>;
    handoffs: Array<{ ts?: string; role: string; person: string; reason: string }>;
    interpreter?: {
      enabled: boolean;
      translated_turns: number;
      languages: string[];
      avg_translation_latency_ms: number;
      human_commitments: Array<{ ts?: string; text: string; person: string }>;
    };
    features_shown: string[];
    bant: Record<string, string>;
    intent_score: number;
    buying_signals: string[];
    next_step: Record<string, unknown> | null;
    owner: string;
    follow_up_email: string;
    knowledge_suggestions: Array<{ q: string; a: string; source_quote?: string }>;
  } | null;
  transcript: Array<{ speaker: string; role: string; text: string; lang: string; latency_ms?: number }>;
  quality: { avg_latency_ms: number; total_cost_usd: number };
}

function formatOffset(startedAt?: string, eventTs?: string): string | null {
  if (!startedAt || !eventTs) return null;
  const startMs = Date.parse(startedAt);
  const evtMs = Date.parse(eventTs);
  if (Number.isNaN(startMs) || Number.isNaN(evtMs)) return null;
  const totalSec = Math.max(0, Math.round((evtMs - startMs) / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `+${mins}:${String(secs).padStart(2, "0")}`;
}

export default function CallReportPage() {
  const params = useParams<{ callId: string }>();
  const [data, setData] = useState<CallReportResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const [copiedTranscript, setCopiedTranscript] = useState(false);
  const [speakerFilter, setSpeakerFilter] = useState<"all" | "user" | "agent">("all");
  const [proposalShareUrl, setProposalShareUrl] = useState("");

  useEffect(() => {
    setProposalShareUrl(`${window.location.origin}/proposal/${params.callId}`);
    void apiFetch<CallReportResponse>(`/api/analytics/${params.callId}`).then(setData);
  }, [params.callId]);

  const rep = data?.report;
  const whatsappUrl = data
    ? buildWhatsAppRecapUrl({
        company: data.call.prospect_company || "your team",
        prospectName: data.call.prospect_name,
        summary: rep?.summary,
        owner: rep?.owner,
        nextStep: rep?.next_step
          ? `${String(rep.next_step.type || "Meeting").toUpperCase()} (${String(
              rep.next_step.when || "Confirmed"
            )})`
          : undefined,
        proposalUrl: proposalShareUrl,
      })
    : "";

  function copyEmail() {
    if (!rep?.follow_up_email) return;
    void navigator.clipboard.writeText(rep.follow_up_email);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  function copyTranscript() {
    if (!data?.transcript?.length) return;
    const text = data.transcript
      .map((t) => `${t.role === "prospect" ? "You" : t.speaker}: ${t.text}`)
      .join("\n");
    void navigator.clipboard.writeText(text);
    setCopiedTranscript(true);
    setTimeout(() => setCopiedTranscript(false), 2000);
  }

  const filteredTranscript = (data?.transcript ?? []).filter((t) => {
    if (speakerFilter === "user") return t.role === "prospect";
    if (speakerFilter === "agent") return t.role !== "prospect";
    return true;
  });

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <AppNav />

      <main className="max-w-7xl mx-auto px-6 py-8 space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="text-xs text-violet-400 font-medium">Post-Call Analyst Report</div>
            <h1 className="text-2xl font-bold text-white mt-0.5">
              {data?.call.prospect_company || "Demo Session"} — {data?.call.prospect_name || "Prospect"}
            </h1>
            <p className="text-xs text-zinc-400 mt-1">
              Language: {data?.call.language} · Avg latency: {data?.quality.avg_latency_ms ?? 0} ms ·
              Cost: ${(data?.quality.total_cost_usd ?? 0).toFixed(4)}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {whatsappUrl && (
              <a
                href={whatsappUrl}
                target="_blank"
                rel="noopener noreferrer"
                data-testid="share-whatsapp-analytics"
                className="rounded-xl bg-emerald-600 hover:bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-white flex items-center gap-2 transition"
              >
                <MessageCircle className="h-4 w-4" />
                Share on WhatsApp
              </a>
            )}
            <Link
              href={`/proposal/${params.callId}`}
              className="rounded-xl bg-violet-600 hover:bg-violet-500 px-4 py-2.5 text-sm font-semibold text-white flex items-center gap-2"
            >
              <FileText className="h-4 w-4" />
              Open Tailored Proposal
            </Link>
          </div>
        </div>

        {rep && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 space-y-6">
              <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <h2 className="text-sm font-semibold text-white">Executive Summary & Analytics</h2>
                  {rep.speaker_stats && (
                    <span className="text-[11px] text-zinc-400">
                      {rep.speaker_stats.user_turns ?? 0} User · {rep.speaker_stats.agent_turns ?? 0} AI
                      {rep.speaker_stats.team_turns ? ` · ${rep.speaker_stats.team_turns} Team` : ""} turns
                    </span>
                  )}
                </div>
                <p className="text-sm text-zinc-300 leading-relaxed">{rep.summary}</p>
                {rep.key_topics && rep.key_topics.length > 0 && (
                  <div className="mt-4 pt-3 border-t border-zinc-800 space-y-1.5">
                    <div className="text-xs font-medium text-zinc-400">Key Topics Discussed</div>
                    <ul className="list-disc list-inside text-xs text-zinc-300 space-y-1">
                      {rep.key_topics.map((topic, idx) => (
                        <li key={idx}>{topic}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {rep.action_items && rep.action_items.length > 0 && (
                  <div className="mt-3 pt-3 border-t border-zinc-800 space-y-1.5">
                    <div className="text-xs font-medium text-teal-300">Action Items</div>
                    <ul className="list-disc list-inside text-xs text-zinc-300 space-y-1">
                      {rep.action_items.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="mt-4 flex flex-wrap gap-2">
                  {rep.features_shown.map((f) => (
                    <span
                      key={f}
                      className="text-xs px-2.5 py-1 rounded-full bg-violet-500/15 text-violet-300 border border-violet-500/30"
                    >
                      {f}
                    </span>
                  ))}
                </div>
              </div>

              {/* Timeline markers: Questions, Confusion, Handoffs */}
              <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5 space-y-4">
                <h2 className="text-sm font-semibold text-white">Key Call Markers</h2>

                <div className="space-y-2">
                  <div className="text-xs font-medium text-zinc-400">Questions Asked</div>
                  {rep.questions.length === 0 ? (
                    <p className="text-xs text-zinc-500">No explicit questions logged.</p>
                  ) : (
                    rep.questions.map((q, i) => {
                      const offset = formatOffset(data?.call.started_at, q.ts);
                      return (
                        <div
                          key={i}
                          className="rounded-xl bg-zinc-950 border border-zinc-800 p-3 text-xs flex items-center justify-between gap-2"
                        >
                          <div className="text-zinc-200">
                            {offset && (
                              <span className="font-mono text-[11px] text-violet-400 mr-2">
                                {offset}
                              </span>
                            )}
                            <span>{q.text}</span>
                          </div>
                          <span className="px-2 py-0.5 rounded bg-zinc-800 text-zinc-300 shrink-0">
                            {q.answered_by}
                          </span>
                        </div>
                      );
                    })
                  )}
                </div>

                {rep.confusion_points.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-medium text-amber-300 flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Confusion Points Detected
                    </div>
                    {rep.confusion_points.map((cp, i) => {
                      const offset = formatOffset(data?.call.started_at, cp.ts);
                      return (
                        <div
                          key={i}
                          className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-100"
                        >
                          <div className="font-semibold flex items-center justify-between gap-2">
                            <span>{cp.reason}</span>
                            {offset && (
                              <span className="font-mono text-[11px] text-amber-300">{offset}</span>
                            )}
                          </div>
                          <div className="opacity-80 mt-0.5">&ldquo;{cp.quote}&rdquo;</div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {rep.handoffs.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-medium text-teal-300 flex items-center gap-1.5">
                      <UserCheck className="h-3.5 w-3.5" />
                      Human Handoffs
                    </div>
                    {rep.handoffs.map((h, i) => {
                      const offset = formatOffset(data?.call.started_at, h.ts);
                      return (
                        <div
                          key={i}
                          className="rounded-xl bg-teal-500/10 border border-teal-500/30 p-3 text-xs text-teal-100 flex items-center justify-between gap-2"
                        >
                          <div>
                            <strong>{h.person}</strong> ({h.role}) — {h.reason}
                          </div>
                          {offset && (
                            <span className="font-mono text-[11px] text-teal-300 shrink-0">
                              {offset}
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}

                {rep.interpreter &&
                  (rep.interpreter.translated_turns > 0 ||
                    rep.interpreter.human_commitments.length > 0) && (
                    <div className="space-y-2 pt-2 border-t border-zinc-800">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="text-xs font-medium text-indigo-300 flex items-center gap-1.5">
                          <Languages className="h-3.5 w-3.5" />
                          Live Interpreter & Human Commitments
                        </div>
                        <span className="text-[11px] text-zinc-400">
                          {rep.interpreter.translated_turns} translated turns ·{" "}
                          {rep.interpreter.languages.join(", ") || "—"} · avg{" "}
                          {rep.interpreter.avg_translation_latency_ms} ms
                        </span>
                      </div>
                      {rep.interpreter.human_commitments.map((hc, i) => {
                        const offset = formatOffset(data?.call.started_at, hc.ts);
                        return (
                          <div
                            key={i}
                            className="rounded-xl bg-indigo-500/10 border border-indigo-500/30 p-3 text-xs text-indigo-100 flex items-center justify-between gap-2"
                          >
                            <div>
                              <strong>{hc.person} (Human commitment):</strong> {hc.text}
                            </div>
                            {offset && (
                              <span className="font-mono text-[11px] text-indigo-300 shrink-0">
                                {offset}
                              </span>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
              </div>

              {/* Transcript */}
              <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                    <MessageSquare className="h-4 w-4 text-violet-400" />
                    Stored Call Transcript ({filteredTranscript.length} turns)
                  </h2>
                  <div className="flex items-center gap-2">
                    <div className="flex rounded-lg bg-zinc-950 border border-zinc-800 p-0.5 text-[11px]">
                      {(["all", "user", "agent"] as const).map((f) => (
                        <button
                          key={f}
                          type="button"
                          onClick={() => setSpeakerFilter(f)}
                          className={`px-2 py-0.5 rounded-md capitalize ${
                            speakerFilter === f ? "bg-violet-600 text-white" : "text-zinc-400"
                          }`}
                        >
                          {f}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={copyTranscript}
                      className="text-xs px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 flex items-center gap-1"
                    >
                      <Copy className="h-3 w-3" />
                      {copiedTranscript ? "Copied" : "Copy"}
                    </button>
                  </div>
                </div>
                <div className="space-y-2.5 max-h-96 overflow-y-auto">
                  {filteredTranscript.map((t, i) => (
                    <div key={i} className="rounded-xl bg-zinc-950 border border-zinc-800 p-3 text-xs">
                      <div className="flex justify-between text-zinc-400 mb-1">
                        <strong className={t.role === "prospect" ? "text-emerald-300" : "text-violet-300"}>
                          {t.role === "prospect" ? "You" : t.speaker}
                        </strong>
                        <span>{t.lang}</span>
                      </div>
                      <p className="text-zinc-300">{t.text}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="lg:col-span-5 space-y-6">
              <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5 space-y-3">
                <h2 className="text-sm font-semibold text-white">Next Step & Owner</h2>
                {rep.next_step ? (
                  <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/30 p-3.5 text-xs text-emerald-200 flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 shrink-0" />
                    <span>
                      <strong>{String(rep.next_step.type ?? "Next Step").toUpperCase()}</strong> ·{" "}
                      {String(rep.next_step.when || "Confirmed")} · Owner: {rep.owner}
                    </span>
                  </div>
                ) : (
                  <div className="rounded-xl bg-zinc-950 border border-zinc-800 p-3.5 text-xs text-zinc-400">
                    No next step confirmed yet · Owner: {rep.owner}
                  </div>
                )}
                <div className="text-xs text-zinc-400 space-y-1">
                  <div>
                    <strong>Intent Score:</strong> {rep.intent_score}/100
                  </div>
                  <div>
                    <strong>BANT Need:</strong> {rep.bant?.need || "Captured during demo"}
                  </div>
                </div>
              </div>

              <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                    <Mail className="h-4 w-4 text-violet-400" />
                    Follow-up Email Draft
                  </h2>
                  <button
                    type="button"
                    onClick={copyEmail}
                    className="text-xs px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 flex items-center gap-1"
                  >
                    <Copy className="h-3 w-3" />
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
                <pre className="whitespace-pre-wrap font-sans text-xs text-zinc-300 rounded-xl bg-zinc-950 border border-zinc-800 p-3.5 leading-relaxed">
                  {rep.follow_up_email}
                </pre>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
