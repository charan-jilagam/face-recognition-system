import type { ColumnDef } from "@tanstack/react-table";
import { Download, History as HistoryIcon, MapPin, PencilLine, Plus, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Avatar, Badge, Button, buttonClass, ErrorState, Field, Input, Modal, PageHeader, Select, StatusBadge } from "@/components/ui";
import { TrailDialog } from "@/components/TrailDialog";
import { DataTable } from "@/components/ui/DataTable";
import { CalendarGrid, DayDetail, MonthPicker } from "@/components/ui/widgets";
import { api, errorMessage, get, apiBase } from "@/lib/api";
import { useDepartments } from "@/lib/options";
import type { AttendanceRecord, History, Member, Page } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDate, formatDuration, formatTime, percent, titleCase, todayIST } from "@/lib/utils";

interface Attempt { id: number; attempted_at: string; code: string; name: string; code_reason: string; distance_m: number | null; similarity: number | null; flags: string }

function CorrectionDialog({ row, onClose, onSaved }: { row: AttendanceRecord; onClose: () => void; onSaved: () => void }) {
  const [status, setStatus] = useState(row.status === "ABSENT" ? "PRESENT" : row.status);
  const [reason, setReason] = useState("");
  const [checkIn, setCheckIn] = useState(row.check_in_at?.slice(11, 16) ?? "");
  const [checkOut, setCheckOut] = useState(row.check_out_at?.slice(11, 16) ?? "");
  const [busy, setBusy] = useState(false);
  const attended = status === "PRESENT" || status === "LATE";
  const save = async () => {
    setBusy(true);
    try {
      const times = attended ? { check_in: checkIn || undefined, check_out: checkOut || undefined } : {};
      if (row.id) await api.put(`/attendance/${row.id}/correct`, { status, reason, ...times });
      else await api.post("/attendance/manual", { user_id: row.user_id, date: row.date, status, reason, ...times });
      toast.success("Attendance updated and logged");
      onSaved();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open onClose={onClose} title="Correct attendance" description={`${row.name} · ${formatDate(row.date)} · currently ${titleCase(row.status)}`}>
      <div className="space-y-4">
        <Field label="New status">
          <Select value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
            {["PRESENT", "LATE", "ABSENT", "REJECTED"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
          </Select>
        </Field>
        {attended && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Login time"><Input type="time" value={checkIn} onChange={(e) => setCheckIn(e.target.value)} /></Field>
            <Field label="Logout time"><Input type="time" value={checkOut} onChange={(e) => setCheckOut(e.target.value)} /></Field>
          </div>
        )}
        <Field label="Reason (required)" hint="Stored in the audit log with the old and new values.">
          <textarea className="min-h-24 w-full rounded-xl border border-slate-200 bg-surface p-3 text-sm" maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button loading={busy} disabled={reason.trim().length < 5} onClick={save}>Save correction</Button>
        </div>
      </div>
    </Modal>
  );
}

function ManualDialog({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [q, setQ] = useState("");
  const [person, setPerson] = useState<Member | null>(null);
  const [form, setForm] = useState({ date: todayIST(), status: "PRESENT", check_in: "09:00", check_out: "", reason: "" });
  const [busy, setBusy] = useState(false);
  const found = useQuery(() => get<Page<Member>>("/users", { q, active: true, page_size: 8 }), [q]);
  const attended = form.status === "PRESENT" || form.status === "LATE";
  const set = (patch: Partial<typeof form>) => setForm({ ...form, ...patch });

  const save = async () => {
    setBusy(true);
    try {
      const { check_in, check_out, ...rest } = form;
      await api.post("/attendance/manual", { ...rest, user_id: person!.id, ...(attended ? { check_in: check_in || undefined, check_out: check_out || undefined } : {}) });
      toast.success("Attendance added. The member will be emailed.");
      onSaved();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open onClose={onClose} title="Add attendance" description="For a missed or failed check-in. Every entry is logged.">
      <div className="space-y-4">
        {person ? (
          <div className="flex items-center gap-3 rounded-xl bg-brand-50 p-3">
            <Avatar name={person.name} />
            <p className="min-w-0 flex-1 text-sm"><b className="block text-navy">{person.name}</b><span className="text-slate-500">{person.code}</span></p>
            <Button size="sm" variant="outline" onClick={() => setPerson(null)}>Change</Button>
          </div>
        ) : (
          <div>
            <Field label="Who"><Input autoFocus placeholder="Search name or ID" value={q} onChange={(e) => setQ(e.target.value)} /></Field>
            <ul className="mt-2 max-h-48 overflow-y-auto">
              {found.data?.items.filter((m) => m.role !== "ADMIN").map((m) => (
                <li key={m.id}><button type="button" onClick={() => setPerson(m)} className="flex w-full justify-between gap-3 rounded-xl px-3 py-2 text-left text-sm hover:bg-brand-50"><span className="font-semibold">{m.name}</span><span className="text-slate-500">{m.code}</span></button></li>
              ))}
            </ul>
          </div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Date"><Input type="date" max={todayIST()} value={form.date} onChange={(e) => set({ date: e.target.value })} /></Field>
          <Field label="Status"><Select value={form.status} onChange={(e) => set({ status: e.target.value })}>{["PRESENT", "LATE", "ABSENT"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select></Field>
          {attended && <>
            <Field label="Login time"><Input type="time" value={form.check_in} onChange={(e) => set({ check_in: e.target.value })} /></Field>
            <Field label="Logout time"><Input type="time" value={form.check_out} onChange={(e) => set({ check_out: e.target.value })} /></Field>
          </>}
        </div>
        <Field label="Reason (required)"><Input maxLength={500} value={form.reason} onChange={(e) => set({ reason: e.target.value })} /></Field>
        <Button size="lg" className="w-full" loading={busy} disabled={!person || form.reason.trim().length < 5} onClick={save}>Add attendance</Button>
      </div>
    </Modal>
  );
}

function HistoryDialog({ userId, name, onClose }: { userId: number; name: string; onClose: () => void }) {
  const [month, setMonth] = useState(todayIST().slice(0, 7));
  const [selected, setSelected] = useState("");
  const { data } = useQuery(() => get<History>("/attendance/history", { user_id: userId, month }), [userId, month]);
  const day = data?.days.find((d) => d.date === selected);
  return (
    <Modal open onClose={onClose} title={name} description={data ? `${percent(data.summary.percentage)} · ${data.summary.present_days} of ${data.summary.working_days} working days` : "Loading…"}>
      <div className="space-y-3">
        <div className="flex justify-center"><MonthPicker month={month} onChange={setMonth} /></div>
        {data && <CalendarGrid days={data.days} selected={selected} onSelect={(d) => setSelected(d.date)} />}
        {day && <DayDetail day={day} />}
      </div>
    </Modal>
  );
}

export default function AttendanceAdmin() {
  const [params, setParams] = useSearchParams();
  const userId = params.get("user");
  const [tab, setTab] = useState<"records" | "rejected">("records");
  const [from, setFrom] = useState(todayIST());
  const [to, setTo] = useState(todayIST());
  const [role, setRole] = useState("");
  const [department, setDepartment] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [correcting, setCorrecting] = useState<AttendanceRecord | null>(null);
  const [history, setHistory] = useState<{ userId: number; name: string } | null>(userId ? { userId: Number(userId), name: params.get("name") ?? "History" } : null);
  const departments = useDepartments();
  const [manual, setManual] = useState(params.get("manual") === "1");
  const [trail, setTrail] = useState<{ id: number; name: string } | null>(null);
  useEffect(() => { if (params.get("manual") === "1") setManual(true); }, [params]);

  const common = { from, to, role: role || undefined, department_id: department || undefined, q: q || undefined };
  const deps = [from, to, role, department, status, q, page, tab];
  const records = useQuery(() => (tab === "records" ? get<Page<AttendanceRecord>>("/attendance", { ...common, status: status || undefined, page }) : Promise.resolve(undefined)), deps);
  const attempts = useQuery(() => (tab === "rejected" ? get<{ rows: Attempt[] }>("/attendance/reports", { ...common, type: "rejected" }) : Promise.resolve(undefined)), deps);
  const set = (fn: (v: string) => void) => (e: { target: { value: string } }) => { fn(e.target.value); setPage(1); };

  const columns: ColumnDef<AttendanceRecord, any>[] = [
    { accessorKey: "name", header: "Member", cell: (c) => <div className="flex items-center gap-3"><Avatar name={c.row.original.name ?? ""} /><div><span className="block font-semibold text-navy">{c.row.original.name}</span><span className="text-xs text-slate-500">{c.row.original.code}, {titleCase(c.row.original.role ?? "")}</span></div></div> },
    { accessorKey: "date", header: "Date", cell: (c) => formatDate(c.getValue<string>()) },
    { accessorKey: "department", header: "Department", cell: (c) => c.getValue() || "—" },
    { accessorKey: "status", header: "Status", cell: (c) => <span className="inline-flex gap-1"><StatusBadge status={c.row.original.status} />{c.row.original.method === "MANUAL" && <Badge tone="blue">Manual</Badge>}</span> },
    { id: "where", header: "Where", cell: (c) => c.row.original.outside_campus || c.row.original.check_out_outside ? <Badge tone="amber">Outside</Badge> : c.row.original.location_verified ? <Badge tone="green">On campus</Badge> : "" },
    { accessorKey: "check_in_at", header: "Login", cell: (c) => formatTime(c.row.original.check_in_at) },
    { accessorKey: "check_out_at", header: "Logout", cell: (c) => formatTime(c.row.original.check_out_at) },
    { accessorKey: "worked_minutes", header: "Total", cell: (c) => formatDuration(c.row.original.worked_minutes) },
    { accessorKey: "distance_m", header: "Distance", cell: (c) => (c.row.original.distance_m != null ? `${Math.round(c.row.original.distance_m)} m` : "—") },
    { id: "actions", header: "Actions", enableSorting: false, cell: (c) => (
      <div className="flex justify-end gap-1">
        {c.row.original.role !== "STUDENT" && c.row.original.id && <Button variant="ghost" size="icon" aria-label="Location trail" onClick={() => setTrail({ id: c.row.original.id!, name: c.row.original.name! })}><MapPin className="h-4 w-4" /></Button>}
        <Button variant="ghost" size="icon" aria-label="View history" onClick={() => setHistory({ userId: c.row.original.user_id!, name: c.row.original.name! })}><HistoryIcon className="h-4 w-4" /></Button>
        <Button variant="ghost" size="icon" aria-label="Correct attendance" onClick={() => setCorrecting(c.row.original)}><PencilLine className="h-4 w-4" /></Button>
      </div>
    ) },
  ];
  const attemptColumns: ColumnDef<Attempt, any>[] = [
    { accessorKey: "name", header: "Member", cell: (c) => <div><b className="block">{c.row.original.name}</b><span className="text-xs text-slate-500">{c.row.original.code}</span></div> },
    { accessorKey: "attempted_at", header: "When", cell: (c) => `${formatDate(c.row.original.attempted_at)} ${formatTime(c.row.original.attempted_at)}` },
    { accessorKey: "code_reason", header: "Reason", cell: (c) => <Badge tone="red">{titleCase(c.getValue<string>())}</Badge> },
    { accessorKey: "distance_m", header: "Distance", cell: (c) => (c.getValue() != null ? `${Math.round(c.getValue<number>())} m` : "—") },
    { accessorKey: "similarity", header: "Similarity", cell: (c) => c.getValue() ?? "—" },
    { accessorKey: "flags", header: "Flags", cell: (c) => (c.getValue<string>() ? <Badge tone="amber">{c.getValue<string>().replace(/_/g, " ")}</Badge> : "—") },
  ];

  const csvParams = new URLSearchParams(Object.entries({ ...common, type: tab === "rejected" ? "rejected" : status === "ABSENT" ? "absent" : status === "LATE" ? "late" : "detail", format: "csv" }).filter(([, v]) => v) as [string, string][]);
  const error = records.error || attempts.error;

  return (
    <>
      <PageHeader title="Attendance management" subtitle="Records, absences, late arrivals and rejected attempts"
        actions={<>
          <a className={buttonClass({ variant: "outline" })} href={`${apiBase}/attendance/reports?${csvParams}`}><Download className="h-4 w-4" />Export CSV</a>
          <Button onClick={() => setManual(true)}><Plus className="h-4 w-4" />Add attendance</Button>
        </>} />
      <div className="mb-3 flex gap-1 rounded-xl panel p-1 sm:w-fit">
        {(["records", "rejected"] as const).map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)} className={`flex-auto whitespace-nowrap rounded-lg px-4 py-2 text-sm font-semibold ${tab === t ? "bg-brand-600 text-white" : "text-slate-500 hover:text-navy"}`}>
            {t === "records" ? "Records" : "Rejected attempts"}
          </button>
        ))}
      </div>
      <div className="mb-4 grid grid-cols-2 gap-2 lg:grid-cols-6">
        <Input type="date" aria-label="From date" value={from} max={to} onChange={set(setFrom)} />
        <Input type="date" aria-label="To date" value={to} min={from} onChange={set(setTo)} />
        <Select aria-label="User type" value={role} onChange={set(setRole)}><option value="">All users</option><option value="STUDENT">Students</option><option value="FACULTY">Faculty</option><option value="STAFF">Staff</option></Select>
        <Select aria-label="Department" value={department} onChange={set(setDepartment)}><option value="">All departments</option>{departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select>
        <Select aria-label="Status" value={status} disabled={tab === "rejected"} onChange={set(setStatus)}><option value="">Any status</option>{["PRESENT", "LATE", "ABSENT", "REJECTED"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
        <Input placeholder="Student / employee ID or name" aria-label="ID or name" value={q} onChange={set(setQ)} />
      </div>
      {history && userId && (
        <button className="mb-3 inline-flex items-center gap-1 text-sm font-bold text-brand-600" onClick={() => { setParams({}); setHistory(null); }}><X className="h-4 w-4" />Close history</button>
      )}
      {error ? <ErrorState message={error} onRetry={() => { void records.reload(); void attempts.reload(); }} /> : tab === "records" ? (
        <DataTable columns={columns} data={records.data?.items} loading={records.loading} empty="No attendance for these filters"
          pagination={records.data && { page, pageSize: records.data.page_size, total: records.data.total, onPage: setPage }} />
      ) : (
        <DataTable columns={attemptColumns} data={attempts.data?.rows} loading={attempts.loading} empty="No rejected attempts" />
      )}
      {correcting && <CorrectionDialog row={correcting} onClose={() => setCorrecting(null)} onSaved={() => { setCorrecting(null); void records.reload(); }} />}
      {history && <HistoryDialog {...history} onClose={() => setHistory(null)} />}
      {manual && <ManualDialog onClose={() => { setManual(false); setParams({}); }} onSaved={() => { setManual(false); setParams({}); void records.reload(); }} />}
      {trail && <TrailDialog {...trail} onClose={() => setTrail(null)} />}
    </>
  );
}
