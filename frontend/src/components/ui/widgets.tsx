import { motion } from "framer-motion";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn, formatDuration, formatTime, todayIST } from "@/lib/utils";
import type { DayEntry, Status } from "@/lib/types";
import { StatusBadge } from ".";

const minutes = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));

/** Today's check-in window: on time, then late, with a marker for the current time. */
export function DayWindow({ opens, late, closes, inverted }: { opens: string; late: string; closes: string; inverted?: boolean }) {
  const now = minutes(new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hourCycle: "h23" }));
  const span = Math.max(1, minutes(closes) - minutes(opens));
  const at = (m: number) => Math.min(100, Math.max(0, ((m - minutes(opens)) / span) * 100));
  return (
    <div>
      <div className="relative py-1.5" aria-hidden>
        <div className="flex h-2 gap-0.5 overflow-hidden rounded-full">
          <span className="bg-emerald-400" style={{ width: `${at(minutes(late))}%` }} />
          <span className="flex-1 bg-marigold" />
        </div>
        <span className="absolute top-0 h-5 w-5 -translate-x-1/2 rounded-full border-[5px] border-white bg-navy shadow-md" style={{ left: `${at(now)}%` }} />
      </div>
      <dl className={cn("mt-1 grid grid-cols-3 text-xs", inverted ? "text-brand-100" : "text-slate-500")}>
        {([["Opens", opens, "text-left"], ["Late after", late, "text-center"], ["Closes", closes, "text-right"]] as const).map(([label, value, align]) => (
          <div key={label} className={align}><dt>{label}</dt><dd className={cn("text-sm font-semibold tabular-nums", inverted ? "text-white" : "text-navy")}>{value}</dd></div>
        ))}
      </dl>
    </div>
  );
}

/** A figure in a row or grid of figures; the panel around them does the framing. */
export function Figure({ label, value, note, dot }: { label: string; value: string | number; note?: string; dot?: string }) {
  return (
    <div className="min-w-0">
      <dt className="flex items-center gap-2 text-sm text-slate-500">{dot && <span className={cn("h-2 w-2 shrink-0 rounded-full", dot)} />}{label}</dt>
      <dd className="mt-1 font-display text-3xl font-bold tabular-nums text-navy">{value}</dd>
      {note && <dd className="text-xs text-slate-500">{note}</dd>}
    </div>
  );
}

export function Ring({ value, label, size = 148 }: { value: number | null; label: string; size?: number }) {
  const radius = 42;
  const length = 2 * Math.PI * radius;
  const color = value == null ? "#cbd5e1" : value >= 75 ? "#0f9d6e" : value >= 60 ? "#d97706" : "#e11d48";
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${value ?? "no data"}${value == null ? "" : " percent"}`}>
      <svg viewBox="0 0 100 100" className="-rotate-90">
        <circle cx="50" cy="50" r={radius} fill="none" stroke="var(--color-slate-100)" strokeWidth="9" />
        <motion.circle cx="50" cy="50" r={radius} fill="none" stroke={color} strokeWidth="9" strokeLinecap="round"
          strokeDasharray={length} initial={{ strokeDashoffset: length }} animate={{ strokeDashoffset: length * (1 - (value ?? 0) / 100) }} transition={{ duration: 0.9, ease: "easeOut" }} />
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        <span className="font-display text-3xl font-bold text-navy">{value == null ? "—" : `${value}%`}</span>
        <span className="text-xs text-slate-500">{label}</span>
      </div>
    </div>
  );
}

export function MonthPicker({ month, onChange }: { month: string; onChange: (month: string) => void }) {
  const shift = (by: number) => {
    const [y, m] = month.split("-").map(Number);
    onChange(new Date(Date.UTC(y, m - 1 + by, 1)).toISOString().slice(0, 7));
  };
  const label = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${month}-01T00:00:00Z`));
  return (
    <div className="flex items-center gap-1 rounded-xl border border-slate-200 bg-surface p-1">
      <button className="rounded-lg p-2 hover:bg-slate-100" aria-label="Previous month" onClick={() => shift(-1)}><ChevronLeft className="h-4 w-4" /></button>
      <span className="min-w-36 text-center text-sm font-bold">{label}</span>
      <button className="rounded-lg p-2 hover:bg-slate-100 disabled:opacity-30" aria-label="Next month" disabled={month >= todayIST().slice(0, 7)} onClick={() => shift(1)}><ChevronRight className="h-4 w-4" /></button>
    </div>
  );
}

const CELL: Partial<Record<Status, { style: string; mark: string }>> = {
  PRESENT: { style: "bg-emerald-100 text-emerald-800", mark: "P" },
  LATE: { style: "bg-amber-100 text-amber-900", mark: "L" },
  ABSENT: { style: "bg-rose-100 text-rose-800", mark: "A" },
  REJECTED: { style: "bg-rose-100 text-rose-800", mark: "R" },
  HOLIDAY: { style: "bg-brand-100 text-brand-700", mark: "H" },
  LEAVE: { style: "bg-sky-500/20 text-sky-700 dark:text-sky-300", mark: "Lv" },
  WEEKEND: { style: "bg-slate-50 text-slate-400", mark: "" },
  PENDING: { style: "bg-surface text-navy ring-2 ring-marigold", mark: "•" },
};

/** Status is shown by letter as well as colour. */
export function CalendarGrid({ days, selected, onSelect }: { days: DayEntry[]; selected?: string; onSelect?: (day: DayEntry) => void }) {
  const lead = days.length ? (new Date(`${days[0].date}T00:00:00Z`).getUTCDay() + 6) % 7 : 0;
  return (
    <div>
      <div className="mb-1 grid grid-cols-7 text-center text-xs font-semibold text-slate-400">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <span key={d}>{d}</span>)}
      </div>
      <div className="grid grid-cols-7 gap-1 sm:gap-1.5">
        {Array.from({ length: lead }, (_, i) => <span key={i} />)}
        {days.map((day) => {
          const cell = CELL[day.status];
          return (
            <button key={day.date} type="button" onClick={() => onSelect?.(day)}
              aria-label={`${day.date}: ${day.status}`} aria-pressed={selected === day.date}
              className={cn("mx-auto flex aspect-square w-full max-w-12 flex-col items-center justify-center rounded-full text-sm font-semibold", cell?.style ?? "text-slate-400", selected === day.date && "outline-2 outline-brand-600")}>
              {Number(day.date.slice(8))}
              <span className="text-[10px] font-extrabold leading-none">{cell?.mark}</span>
            </button>
          );
        })}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        {(["PRESENT", "LATE", "ABSENT", "LEAVE", "HOLIDAY"] as Status[]).map((s) => <StatusBadge key={s} status={s} />)}
      </div>
    </div>
  );
}

export const DayDetail = ({ day }: { day: DayEntry }) => (
  <div className="flex flex-wrap items-center gap-3 rounded-xl bg-slate-50 p-4 text-sm">
    <StatusBadge status={day.status} />
    {day.holiday && <span>{day.holiday}</span>}
    {day.record?.check_in_at && <span>In <b>{formatTime(day.record.check_in_at)}</b></span>}
    {day.record?.check_out_at && <span>Out <b>{formatTime(day.record.check_out_at)}</b>, total <b>{formatDuration(day.record.worked_minutes)}</b></span>}
    {day.record?.distance_m != null && <span className="text-slate-500">{Math.round(day.record.distance_m)} m from college</span>}
    {day.record?.method === "MANUAL" && <span className="text-slate-500">Corrected by admin</span>}
  </div>
);
