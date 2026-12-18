import type { ColumnDef } from "@tanstack/react-table";
import { Download, FileBarChart, Printer } from "lucide-react";
import { useMemo, useState } from "react";
import { Button, buttonClass, Card, EmptyState, ErrorState, Field, Input, PageHeader, Select } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { get, apiBase } from "@/lib/api";
import { useDepartments } from "@/lib/options";
import { useQuery } from "@/lib/useQuery";
import { formatDuration, formatDate, formatTime, titleCase, todayIST } from "@/lib/utils";

interface Report { type: string; from: string; to: string; columns: string[]; rows: Record<string, unknown>[]; total: number }

const TYPES = { summary: "Attendance percentage", detail: "Day-by-day records", department: "Department-wise", absent: "Absentees", late: "Late arrivals", rejected: "Rejected attempts" };
const daysAgo = (n: number) => new Date(Date.parse(todayIST()) - n * 86400000).toISOString().slice(0, 10);

function show(key: string, value: unknown) {
  if (value == null || value === "") return "—";
  if (key === "worked_minutes") return formatDuration(Number(value));
  if (key === "date") return formatDate(String(value));
  if (key.endsWith("_at")) return `${key === "attempted_at" ? `${formatDate(String(value))} ` : ""}${formatTime(String(value))}`;
  if (["role", "status", "code_reason", "method"].includes(key)) return titleCase(String(value));
  if (key === "percentage") return `${value}%`;
  return String(value);
}

export default function Reports() {
  const departments = useDepartments();
  const [form, setForm] = useState({ type: "summary", from: todayIST(), to: todayIST(), role: "", department_id: "", q: "" });
  const [applied, setApplied] = useState<typeof form | null>(null);
  const params = useMemo(() => applied && Object.fromEntries(Object.entries(applied).filter(([, v]) => v)), [applied]);
  const report = useQuery(() => (params ? get<Report>("/attendance/reports", params) : Promise.resolve(undefined)), [params]);
  const set = (patch: Partial<typeof form>) => setForm({ ...form, ...patch });

  const columns = useMemo<ColumnDef<Record<string, unknown>, any>[]>(
    () => (report.data?.columns ?? []).map((key) => ({ accessorKey: key, header: key === "worked_minutes" ? "Total time" : key === "check_in_at" ? "Login" : key === "check_out_at" ? "Logout" : titleCase(key), cell: (c) => show(key, c.getValue()) })),
    [report.data],
  );
  // "Name" reads best as the first column in the stacked phone layout.
  const ordered = useMemo(() => [...columns].sort((a, b) => Number((b as any).accessorKey === "name") - Number((a as any).accessorKey === "name")), [columns]);

  return (
    <>
      <PageHeader title="Reports" subtitle={applied ? `${TYPES[applied.type as keyof typeof TYPES]}, ${formatDate(applied.from)} to ${formatDate(applied.to)}` : "Daily, weekly, monthly or any range"}
        actions={report.data && params && <>
          <a className={buttonClass({ variant: "outline" })} href={`${apiBase}/attendance/reports?${new URLSearchParams({ ...params, format: "csv" })}`}><Download className="h-4 w-4" />CSV</a>
          <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />Print</Button>
        </>} />
      <Card className="no-print mb-4">
        <div className="mb-4 flex gap-1 overflow-x-auto rounded-xl bg-slate-100 p-1" role="group" aria-label="Report type">
          {Object.entries(TYPES).map(([key, label]) => (
            <button key={key} type="button" aria-pressed={form.type === key} onClick={() => set({ type: key })}
              className={`whitespace-nowrap rounded-lg px-3.5 py-2 text-sm font-semibold transition ${form.type === key ? "bg-brand-600 text-white" : "text-slate-500 hover:text-navy"}`}>{label}</button>
          ))}
        </div>
        <div className="mb-3 flex flex-wrap gap-2">
          {([["Daily", 0], ["Weekly", 6], ["Monthly", 29]] as const).map(([label, back]) => (
            <Button key={label} size="sm" variant="outline" onClick={() => set({ from: daysAgo(back), to: todayIST() })}>{label}</Button>
          ))}
        </div>
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e) => { e.preventDefault(); setApplied({ ...form }); }}>
          <Field label="From"><Input type="date" required value={form.from} max={form.to} onChange={(e) => set({ from: e.target.value })} /></Field>
          <Field label="To"><Input type="date" required value={form.to} min={form.from} onChange={(e) => set({ to: e.target.value })} /></Field>
          <Field label="Who"><Select value={form.role} onChange={(e) => set({ role: e.target.value })}><option value="">Everyone</option><option value="STUDENT">Students</option><option value="FACULTY">Faculty</option><option value="STAFF">Non-teaching</option></Select></Field>
          <Field label="Department"><Select value={form.department_id} onChange={(e) => set({ department_id: e.target.value })}><option value="">All</option>{departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
          <Field label="Individual (ID or name)"><Input value={form.q} onChange={(e) => set({ q: e.target.value })} /></Field>
          <div className="flex items-end"><Button type="submit" className="w-full" loading={report.loading && Boolean(params)}><FileBarChart className="h-4 w-4" />Generate</Button></div>
        </form>
      </Card>
      {report.error ? <ErrorState message={report.error} /> : !report.data ? (
        <Card><EmptyState title="Choose filters and generate">Results can be exported as CSV or printed.</EmptyState></Card>
      ) : (
        <>
          {report.data.total > report.data.rows.length && <p className="mb-2 text-sm text-amber-700">Showing {report.data.rows.length} of {report.data.total}. Download the CSV for everything.</p>}
          <DataTable columns={ordered} data={report.data.rows} empty="No data for this range" />
        </>
      )}
    </>
  );
}
