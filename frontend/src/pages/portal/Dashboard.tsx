import { motion } from "framer-motion";
import { CheckCircle2, ScanFace } from "lucide-react";
import { Link } from "react-router-dom";
import { RetakeNotice } from "@/components/outside";
import { buttonClass, Card, EmptyState, ErrorState, PageSkeleton, StatusBadge } from "@/components/ui";
import { CalendarGrid, DayWindow, Figure, Ring } from "@/components/ui/widgets";
import { get } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AttendanceRecord, DayEntry, History, Summary } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { cn, firstName, formatDate, formatDuration, formatTime, percent } from "@/lib/utils";

interface Data {
  today: DayEntry;
  month: History;
  overall: Summary;
  last_check_in: string | null;
  recent: AttendanceRecord[];
  hours: { opens_at: string; late_after: string; closes_at: string };
}

export default function PortalDashboard() {
  const { user } = useAuth();
  const student = user!.role === "STUDENT";
  const base = `/${user!.role.toLowerCase()}`;
  const { data, error, reload } = useQuery(() => get<Data>(`/dashboard/${student ? "student" : "employee"}`), [student]);

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;

  const hour = Number(new Date().toLocaleString("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: "Asia/Kolkata" }));
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const month = data.month.summary;
  const marked = data.today.record;
  const canMark = data.today.status === "PENDING";

  const leaving = Boolean(marked?.check_in_at && !marked.check_out_at);
  const day = new Date(`${data.today.date}T00:00:00Z`);
  const part = (options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("en-IN", { ...options, timeZone: "UTC" }).format(day);
  const headline = marked?.check_out_at ? "You're done for today"
    : marked?.check_in_at ? "You're checked in"
    : data.today.status === "LEAVE" ? "You're on leave"
    : canMark ? "Check in for today"
    : data.today.status === "HOLIDAY" ? `Holiday: ${data.today.holiday}`
    : data.today.status === "WEEKEND" ? "Weekly off"
    : "No check-in recorded";

  return (
    <>
      <div className="mb-5">
        <h1 className="text-[1.75rem] font-bold leading-tight text-navy sm:text-4xl">{greeting}, {firstName(user!.name)}</h1>
        {user!.department && <p className="mt-1 text-slate-500">{user!.department}</p>}
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <motion.section aria-label="Today" className="overflow-hidden rounded-3xl bg-surface shadow-float lg:col-span-3" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
          <div className="flex items-center gap-4 bg-brand-700 p-5 text-white sm:p-6">
            <div className="grid h-20 w-[4.5rem] shrink-0 place-content-center rounded-2xl bg-white text-center text-ink">
              <span className="font-display text-4xl font-bold leading-none">{day.getUTCDate()}</span>
              <span className="text-xs font-semibold text-slate-500">{part({ month: "short" })}</span>
            </div>
            <div className="min-w-0">
              <p className="text-sm text-brand-100">{part({ weekday: "long" })}</p>
              <h2 className="text-2xl font-bold leading-tight">{headline}</h2>
              {marked?.check_in_at && <p className="mt-0.5 flex items-center gap-1.5 text-brand-100"><CheckCircle2 className="h-4 w-4 text-emerald-300" />in {formatTime(marked.check_in_at)}{marked.check_out_at && `, out ${formatTime(marked.check_out_at)} (${formatDuration(marked.worked_minutes)})`}</p>}
            </div>
          </div>
          <div className="space-y-5 p-5 sm:p-6">
            <DayWindow opens={data.hours.opens_at} late={data.hours.late_after} closes={data.hours.closes_at} />
            {(!marked && canMark) || leaving ? (
              <Link to={`${base}/attendance`} className={cn(buttonClass({ size: "lg" }), "w-full")}><ScanFace className="h-6 w-6" />{leaving ? "Check out" : "Mark attendance"}</Link>
            ) : (
              <div className="flex items-center justify-between text-sm text-slate-500">Status today<StatusBadge status={data.today.status} /></div>
            )}
            {marked && <RetakeNotice record={marked} base={base} />}
          </div>
        </motion.section>

        <Card className="lg:col-span-2">
          <h2 className="text-lg font-bold text-navy">This month</h2>
          <div className="my-4 flex items-center gap-5">
            <Ring value={month.percentage} label="attendance" size={132} />
            <dl className="text-sm">
              <dt className="text-slate-500">All year</dt>
              <dd className="mb-3 font-display text-2xl font-bold text-navy">{percent(data.overall.percentage)}</dd>
              <dt className="text-slate-500">Last check-in</dt>
              <dd className="font-semibold text-navy">{data.last_check_in ? `${formatDate(data.last_check_in)}, ${formatTime(data.last_check_in)}` : "None yet"}</dd>
            </dl>
          </div>
          <dl className="grid grid-cols-4 gap-2 border-t border-slate-100 pt-4 [&_dd]:text-2xl [&_dt]:text-xs">
            <Figure label="Working" value={month.working_days} />
            <Figure label="Present" value={month.present_days} />
            <Figure label="Absent" value={month.absent_days} />
            <Figure label="Late" value={month.late_days} />
          </dl>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-bold text-navy">Register</h2><Link to={`${base}/calendar`} className="text-sm font-semibold text-brand-600">Open calendar</Link></div>
          <CalendarGrid days={data.month.days} />
        </Card>
        <Card>
          <div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-bold text-navy">Recent check-ins</h2><Link to={`${base}/history`} className="text-sm font-semibold text-brand-600">View all</Link></div>
          {data.recent.length === 0 ? <EmptyState title="No check-ins yet">Your attendance will appear here.</EmptyState> : (
            <ul className="divide-y divide-slate-100">
              {data.recent.map((r) => (
                <li key={r.date} className="flex items-center justify-between gap-3 py-3 text-sm">
                  <div><p className="font-semibold text-navy">{formatDate(r.date)}</p><p className="tabular-nums text-slate-500">{formatTime(r.check_in_at)}{r.check_out_at && ` to ${formatTime(r.check_out_at)}`}</p></div>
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
