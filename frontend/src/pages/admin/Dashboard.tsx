import { motion } from "framer-motion";
import { CalendarOff, ClipboardCheck, MapPinOff, Radio } from "lucide-react";
import { Link } from "react-router-dom";
import { useState, type ReactElement, type ReactNode } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Avatar, Card, EmptyState, ErrorState, PageHeader, PageSkeleton, StatusBadge } from "@/components/ui";
import { Figure } from "@/components/ui/widgets";
import { get } from "@/lib/api";
import type { AttendanceRecord } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDate, formatTime, percent, titleCase } from "@/lib/utils";

type RoleCount = { total: number; present: number; absent_or_pending: number };
type Point = { label: string; rate: number | null; students: number | null; employees: number | null; faculty: number | null; staff: number | null };
interface Data {
  date: string;
  is_working_day: boolean;
  today: Record<"STUDENT" | "FACULTY" | "STAFF", RoleCount>;
  late_today: number;
  overall_rate: number | null;
  departments: { department: string; members: number; present_today: number; rate: number | null }[];
  daily: Point[];
  weekly: Point[];
  monthly: Point[];
  recent: AttendanceRecord[];
}

const INK = "#2456e6";
const axis = { tick: { fontSize: 12, fill: "#64748b" }, axisLine: false, tickLine: false } as const;
const tooltip = { formatter: (v: unknown) => `${v}%`, contentStyle: { borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 13 } };
const grid = <CartesianGrid stroke="#e9eefa" vertical={false} />;
const yAxis = <YAxis {...axis} domain={[0, 100]} unit="%" width={44} />;

function Chart({ title, note, data, children, className, action }: { title: string; note: string; data: unknown[]; children: ReactElement; className?: string; action?: ReactNode }) {
  return (
    <Card className={className}>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div><h2 className="text-lg font-bold text-navy">{title}</h2><p className="text-sm text-slate-500">{note}</p></div>
        {action}
      </div>
      {data.length === 0 ? <EmptyState title="No data yet">Charts fill in as attendance is recorded.</EmptyState> : (
        <div className="h-64"><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>
      )}
    </Card>
  );
}

const ROLES = [["Students", "STUDENT"], ["Faculty", "FACULTY"], ["Non-teaching staff", "STAFF"]] as const;

export default function AdminDashboard() {
  const { data, error, reload } = useQuery(() => get<Data>("/dashboard/admin"), []);
  const [range, setRange] = useState<"daily" | "weekly" | "monthly">("daily");
  const leaves = useQuery(() => get<unknown[]>("/leaves", { status: "PENDING" }), []);
  const away = useQuery(() => get<unknown[]>("/attendance/outside"), []);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;
  const trend = data[range];
  const present = ROLES.reduce((sum, [, key]) => sum + data.today[key].present, 0);
  const total = ROLES.reduce((sum, [, key]) => sum + data.today[key].total, 0);

  const pending = leaves.data?.length || "";
  const outside = away.data?.length || "";

  const ranges = (
    <div className="flex rounded-[0.7rem] bg-slate-100 p-1">
      {(["daily", "weekly", "monthly"] as const).map((key) => (
        <button key={key} onClick={() => setRange(key)} aria-pressed={range === key}
          className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${range === key ? "bg-surface text-navy shadow-sm" : "text-slate-500"}`}>{titleCase(key)}</button>
      ))}
    </div>
  );

  return (
    <>
      <PageHeader title="Dashboard" subtitle={`${formatDate(data.date)}${data.is_working_day ? "" : ", not a working day"}`} />

      <motion.section aria-label="Today" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="grid overflow-hidden rounded-3xl bg-surface shadow-float lg:grid-cols-[18rem_1fr_14rem]">
        <div className="bg-brand-700 p-6 text-white">
          <p className="text-brand-100">Present today</p>
          <p className="mt-2 font-display text-6xl font-bold leading-none tabular-nums">{present}<span className="text-2xl text-brand-200"> / {total}</span></p>
          <p className="mt-3 text-sm text-brand-100">members have checked in</p>
        </div>
        <ul className="space-y-4 p-6">
          {ROLES.map(([label, key]) => {
            const role = data.today[key];
            return (
              <li key={key}>
                <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
                  <span className="font-semibold text-navy">{label}</span>
                  <span className="tabular-nums text-slate-500"><b className="text-navy">{role.present}</b> present, {role.absent_or_pending} not in</span>
                </div>
                <div className="h-2.5 overflow-hidden rounded-full bg-brand-50" aria-hidden>
                  <motion.div className="h-full rounded-full bg-brand-600" initial={{ width: 0 }} animate={{ width: `${role.total ? (role.present / role.total) * 100 : 0}%` }} transition={{ duration: 0.8, ease: "easeOut" }} />
                </div>
              </li>
            );
          })}
        </ul>
        <dl className="grid grid-cols-2 gap-4 border-t border-slate-100 p-6 lg:grid-cols-1 lg:border-l lg:border-t-0">
          <Figure label="This month" value={percent(data.overall_rate)} note="average attendance" />
          <Figure label="Late today" value={data.late_today} dot="bg-marigold" />
        </dl>
      </motion.section>

      <nav aria-label="Shortcuts" className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {([["attendance?manual=1", "Add attendance", ClipboardCheck, ""], ["leaves", "Leave requests", CalendarOff, pending], ["outside", "Outside campus today", MapPinOff, outside], ["live", "Live location", Radio, ""]] as const).map(([to, label, Icon, count]) => (
          <Link key={to} to={`/admin/${to}`} className="panel flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-semibold text-navy hover:border-brand-500">
            <Icon className="h-5 w-5 shrink-0 text-brand-600" aria-hidden /><span className="min-w-0 flex-1">{label}</span>
            {count ? <span className="rounded-full bg-marigold px-2 py-0.5 text-xs font-bold text-ink">{count}</span> : null}
          </Link>
        ))}
      </nav>

      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Chart className="xl:col-span-3" title="Attendance trend" note="Share of expected members who attended" data={trend} action={ranges}>
          {range === "daily" ? (
            <AreaChart data={trend}>{grid}<XAxis dataKey="label" {...axis} />{yAxis}<Tooltip {...tooltip} />
              <Area type="linear" dataKey="rate" name="Attendance" stroke={INK} strokeWidth={2.5} fill={INK} fillOpacity={0.1} /></AreaChart>
          ) : (
            <BarChart data={trend}>{grid}<XAxis dataKey="label" {...axis} />{yAxis}<Tooltip {...tooltip} />
              <Bar dataKey="rate" name="Attendance" fill={INK} radius={[4, 4, 0, 0]} maxBarSize={36} /></BarChart>
          )}
        </Chart>
        <Card className="xl:col-span-2">
          <h2 className="text-lg font-bold text-navy">Departments</h2>
          <p className="mb-4 text-sm text-slate-500">Attendance this month</p>
          {data.departments.length === 0 ? <EmptyState title="No departments yet" /> : (
            <ul className="space-y-4">
              {data.departments.map((d) => (
                <li key={d.department}>
                  <div className="mb-1.5 flex justify-between gap-3 text-sm"><span className="truncate font-medium text-navy">{d.department}</span><span className="font-semibold tabular-nums">{percent(d.rate)}</span></div>
                  <div className="h-2 rounded-full bg-slate-100" aria-hidden><div className="h-full rounded-full bg-brand-600" style={{ width: `${d.rate ?? 0}%` }} /></div>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Chart className="xl:col-span-3" title="Students, faculty and staff" note="Weekly average attendance rate" data={data.weekly}>
          <LineChart data={data.weekly}>{grid}<XAxis dataKey="label" {...axis} />{yAxis}<Tooltip {...tooltip} /><Legend iconType="plainline" formatter={(value: string) => <span style={{ color: "#475569" }}>{value}</span>} />
            <Line type="linear" dataKey="students" name="Students" stroke={INK} strokeWidth={2} dot={{ r: 3 }} />
            <Line type="linear" dataKey="faculty" name="Faculty" stroke="#eb6834" strokeWidth={2} strokeDasharray="6 3" dot={{ r: 3 }} />
            <Line type="linear" dataKey="staff" name="Staff" stroke="#0f9d6e" strokeWidth={2} strokeDasharray="2 3" dot={{ r: 3 }} />
          </LineChart>
        </Chart>
        <Card className="xl:col-span-2">
          <h2 className="mb-2 text-lg font-bold text-navy">Recent check-ins</h2>
          {data.recent.length === 0 ? <EmptyState title="No check-ins yet" /> : (
            <ul className="divide-y divide-slate-100">
              {data.recent.slice(0, 6).map((r) => (
                <li key={r.id} className="flex items-center gap-3 py-2.5 text-sm">
                  <Avatar name={r.name ?? ""} />
                  <div className="min-w-0 flex-1"><p className="truncate font-semibold text-navy">{r.name}</p><p className="truncate text-xs text-slate-500">{formatDate(r.date)}, {formatTime(r.check_in_at)}</p></div>
                  <StatusBadge status={r.status} />
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
