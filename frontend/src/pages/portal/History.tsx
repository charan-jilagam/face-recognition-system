import type { ColumnDef } from "@tanstack/react-table";
import { Download, Printer } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge, Button, buttonClass, ErrorState, PageHeader, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { MonthPicker } from "@/components/ui/widgets";
import { get, apiBase } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { DayEntry, History } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDuration, formatDate, formatTime, percent, todayIST } from "@/lib/utils";

const columns: ColumnDef<DayEntry, any>[] = [
  { accessorKey: "date", header: "Date", cell: (c) => <b>{formatDate(c.getValue<string>())}</b> },
  { accessorKey: "status", header: "Status", cell: (c) => <StatusBadge status={c.row.original.status} /> },
  { id: "time", header: "Login", accessorFn: (d) => d.record?.check_in_at ?? "", cell: (c) => formatTime(c.row.original.record?.check_in_at) },
  { id: "out", header: "Logout", accessorFn: (d) => d.record?.check_out_at ?? "", cell: (c) => formatTime(c.row.original.record?.check_out_at) },
  { id: "total", header: "Total time", accessorFn: (d) => d.record?.worked_minutes ?? -1, cell: (c) => formatDuration(c.row.original.record?.worked_minutes) },
  { id: "distance", header: "Distance", accessorFn: (d) => d.record?.distance_m ?? -1, cell: (c) => (c.row.original.record?.distance_m != null ? `${Math.round(c.row.original.record.distance_m)} m` : "—") },
];

export default function HistoryPage() {
  const { user } = useAuth();
  const [month, setMonth] = useState(todayIST().slice(0, 7));
  const { data, error, loading, reload } = useQuery(() => get<History>("/attendance/history", { month }), [month]);
  const rows = useMemo(() => [...(data?.days ?? [])].reverse().filter((d) => !["UPCOMING", "NONE"].includes(d.status)), [data]);
  const summary = data?.summary;

  return (
    <>
      <PageHeader title="My attendance" subtitle={`${user!.name}, ${user!.code}`}
        actions={<>
          <MonthPicker month={month} onChange={setMonth} />
          <a className={buttonClass({ variant: "outline" })} href={`${apiBase}/attendance/history?month=${month}&format=csv`}><Download className="h-4 w-4" />CSV</a>
          <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />Print</Button>
        </>} />
      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <>
          <p className="mb-3 text-sm text-slate-600">
            <b>{percent(summary?.percentage)}</b> attendance: present {summary?.present_days ?? 0} of {summary?.working_days ?? 0} working days, late {summary?.late_days ?? 0}, on leave {summary?.leave_days ?? 0}.
          </p>
          <DataTable columns={columns} data={data ? rows : undefined} loading={loading} empty="No records in this month"
            mobileRow={(d) => (
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-navy">{formatDate(d.date)}</p>
                  <p className="text-sm tabular-nums text-slate-500">
                    {d.record?.check_in_at ? `In ${formatTime(d.record.check_in_at)}${d.record.check_out_at ? `, out ${formatTime(d.record.check_out_at)}` : ""}` : d.holiday ?? "No check-in time"}
                    {d.record?.distance_m != null && `, ${Math.round(d.record.distance_m)} m away`}
                  </p>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1"><StatusBadge status={d.status} />{(d.record?.outside_campus || d.record?.check_out_outside) && <Badge tone="amber">Outside campus</Badge>}</div>
              </div>
            )} />
        </>
      )}
    </>
  );
}
