"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type CellState = "free" | "booked" | "busy" | "off" | "past";

interface CalendarData {
  day: string;
  timezone: string;
  times: string[];
  members: Array<{
    id: string;
    name: string;
    role: string;
    google_calendar: boolean;
    cells: Array<{ state: CellState; label: string }>;
  }>;
}

const CELL_STYLE: Record<CellState, string> = {
  free: "bg-emerald-100 border-emerald-300",
  booked: "bg-[#702CF5] border-[#702CF5]",
  busy: "bg-[#FFD21F] border-[#FFD21F]",
  off: "bg-[#F4F3F8] border-[#F4F3F8]",
  past: "bg-[#E4E2EC] border-[#E4E2EC]",
};

const LEGEND: Array<[CellState, string]> = [
  ["free", "Free"],
  ["booked", "Demo booked"],
  ["busy", "Google busy"],
  ["off", "Off hours"],
  ["past", "Past"],
];

function today(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Per-person day view of free slots and scheduled demos. Reloads when `refreshKey` changes. */
export function AvailabilityCalendar({ refreshKey }: { refreshKey?: unknown }) {
  const [day, setDay] = useState(today);
  const [data, setData] = useState<CalendarData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiFetch<CalendarData>(`/api/scheduling/calendar?day=${day}`)
      .then((res) => {
        if (!active) return;
        setData(res);
        setError("");
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Could not load the calendar");
      });
    return () => {
      active = false;
    };
  }, [day, refreshKey]);

  const loading = !error && data?.day !== day;
  const time = (iso: string) =>
    new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

  return (
    <section
      data-testid="availability-calendar"
      className="rounded-2xl bg-white border border-[#E9D5FF] p-5 shadow-xs space-y-3 text-xs text-[#171638]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-bold">Team Availability</h2>
        <div className="flex flex-wrap items-center gap-3">
          {LEGEND.map(([state, label]) => (
            <span key={state} className="flex items-center gap-1 text-[#525072]">
              <span className={`inline-block h-3 w-3 rounded border ${CELL_STYLE[state]}`} />
              {label}
            </span>
          ))}
          <input
            type="date"
            aria-label="Calendar day"
            value={day}
            onChange={(e) => e.target.value && setDay(e.target.value)}
            className="rounded-lg border border-[#171638]/15 px-2 py-1"
          />
        </div>
      </div>

      {error && <p className="text-rose-600">{error}</p>}
      {loading && <p className="text-[#525072]">Loading calendar…</p>}
      {!loading && data && data.members.length === 0 && (
        <p className="text-[#525072]">Nobody is on the roster for this day.</p>
      )}
      {!loading && data && data.members.length > 0 && (
        <div className="overflow-x-auto">
          <table className="border-separate border-spacing-0.5">
            <thead>
              <tr>
                <th className="sticky left-0 bg-white text-left pr-3">Person</th>
                {data.times.map((t, i) => (
                  <th key={t} className="min-w-7 text-left font-normal text-[#525072] whitespace-nowrap">
                    {i % 2 === 0 ? time(t) : ""}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.members.map((m) => (
                <tr key={m.id}>
                  <th className="sticky left-0 bg-white text-left pr-3 whitespace-nowrap">
                    {m.name}
                    <span className="block font-normal text-[#525072]">{m.role}</span>
                  </th>
                  {m.cells.map((c, i) => (
                    <td
                      key={data.times[i]}
                      title={`${m.name} · ${time(data.times[i])} · ${c.label}`}
                      aria-label={`${m.name} ${time(data.times[i])} ${c.label}`}
                      className={`h-8 min-w-7 rounded border ${CELL_STYLE[c.state]}`}
                    />
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
