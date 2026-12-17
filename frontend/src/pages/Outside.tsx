import { MapPinOff } from "lucide-react";
import { useState } from "react";
import { Avatar, Badge, Card, EmptyState, ErrorState, Field, Input, PageHeader, PageSkeleton } from "@/components/ui";
import { get } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AttendanceRecord } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDate, formatTime, titleCase, todayIST } from "@/lib/utils";

type Row = AttendanceRecord & { user_id: number; name: string; code: string; role: string; department: string | null; position?: [number, number] };

const metres = (value: number | null | undefined) =>
  value == null ? "distance unknown" : value < 1000 ? `${Math.round(value)} m from college` : `${(value / 1000).toFixed(1)} km from college`;

export default function OutsideCampus() {
  const admin = useAuth().user!.role === "ADMIN";
  const [from, setFrom] = useState(todayIST());
  const [to, setTo] = useState(todayIST());
  const { data, error, loading, reload } = useQuery(() => get<Row[]>("/attendance/outside", { from, to }), [from, to]);

  return (
    <>
      <PageHeader title="Outside campus" subtitle={admin ? "Attendance taken away from college, still waiting for a retake or correction" : "Students of your department whose attendance was taken away from college"} />
      <div className="mb-4 grid grid-cols-2 gap-3 sm:w-fit">
        <Field label="From"><Input type="date" max={to} value={from} onChange={(e) => e.target.value && setFrom(e.target.value)} /></Field>
        <Field label="To"><Input type="date" min={from} value={to} onChange={(e) => e.target.value && setTo(e.target.value)} /></Field>
      </div>
      {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <PageSkeleton /> : !data?.length ? (
        <Card><EmptyState title="Everyone was on campus">No attendance from outside in these dates.</EmptyState></Card>
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {data.map((row) => (
            <li key={`${row.user_id}-${row.date}`} className="panel rounded-2xl p-4 text-sm">
              <div className="flex items-start gap-3">
                <Avatar name={row.name} />
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-navy">{row.name}</p>
                  <p className="text-xs text-slate-500">{row.code}, {titleCase(row.role)}{row.department ? `, ${row.department}` : ""}</p>
                </div>
                <Badge tone="amber">{formatDate(row.date)}</Badge>
              </div>
              <ul className="mt-3 space-y-1.5">
                {row.outside_campus && <li className="flex items-center gap-2"><MapPinOff className="h-4 w-4 shrink-0 text-amber-600" />Check-in {formatTime(row.check_in_at)}, {metres(row.distance_m)}</li>}
                {row.check_out_outside && <li className="flex items-center gap-2"><MapPinOff className="h-4 w-4 shrink-0 text-amber-600" />Check-out {formatTime(row.check_out_at)}, outside campus</li>}
              </ul>
              {row.position?.[0] != null && <a className="mt-2 inline-block font-semibold text-brand-600" target="_blank" rel="noreferrer" href={`https://www.google.com/maps?q=${row.position[0]},${row.position[1]}`}>Open position in Google Maps</a>}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
