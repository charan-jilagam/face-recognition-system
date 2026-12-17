import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Badge, Button, Card, ErrorState, Field, Input, PageHeader, PageSkeleton } from "@/components/ui";
import { api, errorMessage, get } from "@/lib/api";
import { useQuery } from "@/lib/useQuery";
import { formatDate } from "@/lib/utils";

interface Policy {
  opens_at: string; late_after: string; closes_at: string; weekly_off: number[]; max_gps_accuracy_m: number;
  similarity_threshold: number | null; face_retention_days: number; attempt_retention_days: number; track_employee_location: boolean; allow_outside_campus: boolean;
}

export const policySchema = z
  .object({
    opens_at: z.string().min(1), late_after: z.string().min(1), closes_at: z.string().min(1),
    weekly_off: z.array(z.string()).max(6),
    max_gps_accuracy_m: z.coerce.number().min(10, "10 m or more").max(500, "500 m or less"),
    similarity_threshold: z.string().refine((v) => v === "" || (Number(v) >= 0.35 && Number(v) <= 0.8), "Between 0.35 and 0.80"),
    face_retention_days: z.coerce.number().int().min(0).max(3650),
    attempt_retention_days: z.coerce.number().int().min(30, "30 days or more").max(3650),
    track_employee_location: z.boolean().default(true),
    allow_outside_campus: z.boolean().default(true),
  })
  .refine((v) => v.opens_at <= v.late_after && v.late_after <= v.closes_at, { path: ["late_after"], message: "Must fall between opening and closing" });

function PolicyForm({ policy }: { policy: Policy }) {
  const form = useForm<z.input<typeof policySchema>, unknown, z.output<typeof policySchema>>({
    resolver: zodResolver(policySchema),
    defaultValues: { ...policy, weekly_off: policy.weekly_off.map(String), similarity_threshold: policy.similarity_threshold?.toString() ?? "" },
  });
  const errors = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    try {
      await api.put("/settings", { ...v, weekly_off: v.weekly_off.map(Number), similarity_threshold: v.similarity_threshold ? Number(v.similarity_threshold) : null });
      toast.success("Policy saved");
    } catch (e) {
      toast.error(errorMessage(e));
    }
  });
  return (
    <Card className="lg:col-span-2">
      <h2 className="mb-4 font-extrabold">Attendance policy</h2>
      <form onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-3">
        <Field label="Opens at"><Input type="time" {...form.register("opens_at")} /></Field>
        <Field label="Late after" error={errors.late_after?.message}><Input type="time" {...form.register("late_after")} /></Field>
        <Field label="Closes at"><Input type="time" {...form.register("closes_at")} /></Field>
        <fieldset className="sm:col-span-3">
          <legend className="mb-1.5 text-sm font-semibold text-slate-700">Weekly off days</legend>
          <div className="flex flex-wrap gap-2">
            {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => (
              <label key={d} className="cursor-pointer">
                <input type="checkbox" value={String(i)} className="peer sr-only" {...form.register("weekly_off")} />
                <span className="inline-block rounded-xl border border-slate-200 px-4 py-2 text-sm font-bold text-slate-500 peer-checked:border-brand-600 peer-checked:bg-brand-600 peer-checked:text-white peer-focus-visible:ring-4">{d}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <Field label="Worst GPS accuracy (m)" error={errors.max_gps_accuracy_m?.message}><Input type="number" {...form.register("max_gps_accuracy_m")} /></Field>
        <Field label="Face match threshold" hint="Blank uses 0.50" error={errors.similarity_threshold?.message}><Input inputMode="decimal" {...form.register("similarity_threshold")} /></Field>
        <div />
        <Field label="Delete face data after (days inactive)" error={errors.face_retention_days?.message}><Input type="number" {...form.register("face_retention_days")} /></Field>
        <Field label="Keep attempt logs (days)" error={errors.attempt_retention_days?.message}><Input type="number" {...form.register("attempt_retention_days")} /></Field>
        <label className="flex items-center gap-3 text-sm font-semibold sm:col-span-3">
          <input type="checkbox" role="switch" {...form.register("allow_outside_campus")} />
          Accept attendance from outside campus, flagged for review with a retake option
        </label>
        <label className="flex items-center gap-3 text-sm font-semibold sm:col-span-3">
          <input type="checkbox" role="switch" {...form.register("track_employee_location")} />
          Track faculty and staff location between login and logout (with their consent)
        </label>
        <div className="flex flex-wrap items-end gap-2 sm:col-span-3">
          <Button type="submit" loading={form.formState.isSubmitting}>Save policy</Button>
          <Button variant="outline" onClick={async () => {
            try {
              const { data } = await api.post("/settings/run-retention");
              toast.success(`Erased ${data.face_profiles_erased} face profiles and ${data.attempts_deleted} old attempts`);
            } catch (e) { toast.error(errorMessage(e)); }
          }}>Apply retention now</Button>
        </div>
      </form>
    </Card>
  );
}

interface EmailStatus { configured: boolean; recent: { id: number; at: string; recipient: string; subject: string; status: string; error: string }[] }

function EmailPanel() {
  const email = useQuery(() => get<EmailStatus>("/email"), []);
  const test = async () => {
    try {
      const { data } = await api.post<{ message: string }>("/email/test");
      toast.success(data.message);
      setTimeout(() => void email.reload(), 2500);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };
  return (
    <Card className="lg:col-span-2">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-extrabold">Email delivery</h2>
          <p className="text-sm text-slate-500">{email.data?.configured ? "Brevo is connected." : "Not connected. Add BREVO_API_KEY and EMAIL_FROM to .env, then restart."}</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => void email.reload()}>Refresh</Button>
          <Button size="sm" disabled={!email.data?.configured} onClick={test}>Send test email</Button>
        </div>
      </div>
      <ul className="mt-3 max-h-64 divide-y divide-slate-100 overflow-y-auto text-sm">
        {email.data?.recent.length === 0 && <li className="py-4 text-slate-500">No messages yet.</li>}
        {email.data?.recent.map((m) => (
          <li key={m.id} className="flex items-start justify-between gap-3 py-2">
            <span className="min-w-0"><b className="block truncate">{m.subject}</b><span className="block truncate text-xs text-slate-500">{m.recipient}{m.error && `: ${m.error}`}</span></span>
            <Badge tone={m.status === "SENT" ? "green" : m.status === "FAILED" ? "red" : "grey"}>{m.status.toLowerCase()}</Badge>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export default function SettingsPage() {
  const policy = useQuery(() => get<Policy>("/settings"), []);
  const holidays = useQuery(() => get<{ day: string; name: string }[]>("/holidays"), []);
  const years = useQuery(() => get<{ id: number; name: string; start_date: string; end_date: string; is_current: boolean }[]>("/academic-years"), []);
  const [holiday, setHoliday] = useState({ day: "", name: "" });
  const [year, setYear] = useState({ name: "", start_date: "", end_date: "" });

  const run = async (work: () => Promise<unknown>, reload: () => void) => {
    try {
      await work();
      reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  if (policy.error) return <ErrorState message={policy.error} onRetry={policy.reload} />;
  if (!policy.data) return <PageSkeleton />;

  return (
    <>
      <PageHeader title="Settings" subtitle="Hours, holidays, academic years and data retention" />
      <div className="grid gap-4 lg:grid-cols-2">
        <PolicyForm policy={policy.data} />
        <EmailPanel />
        <Card>
          <h2 className="font-extrabold">Holidays</h2>
          <form className="my-3 grid gap-2 sm:grid-cols-[10rem_1fr_auto]" onSubmit={(e) => { e.preventDefault(); void run(async () => { await api.post("/holidays", holiday); setHoliday({ day: "", name: "" }); }, holidays.reload); }}>
            <Input type="date" required aria-label="Holiday date" value={holiday.day} onChange={(e) => setHoliday({ ...holiday, day: e.target.value })} />
            <Input required aria-label="Holiday name" placeholder="Name" value={holiday.name} onChange={(e) => setHoliday({ ...holiday, name: e.target.value })} />
            <Button type="submit"><Plus className="h-4 w-4" />Add</Button>
          </form>
          <ul className="max-h-64 divide-y divide-slate-100 overflow-y-auto text-sm">
            {holidays.data?.length === 0 && <li className="py-4 text-slate-500">No holidays added.</li>}
            {holidays.data?.map((h) => (
              <li key={h.day} className="flex items-center justify-between py-1.5">
                <span><b>{formatDate(h.day)}</b> · {h.name}</span>
                <Button variant="ghost" size="icon" aria-label={`Remove ${h.name}`} onClick={() => run(() => api.delete(`/holidays/${h.day}`), holidays.reload)}><Trash2 className="h-4 w-4 text-rose-600" /></Button>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <h2 className="font-extrabold">Academic years</h2>
          <form className="my-3 grid grid-cols-2 gap-2" onSubmit={(e) => { e.preventDefault(); void run(async () => { await api.post("/academic-years", { ...year, is_current: !years.data?.length }); setYear({ name: "", start_date: "", end_date: "" }); }, years.reload); }}>
            <Input required aria-label="Academic year name" placeholder="2026-27" value={year.name} onChange={(e) => setYear({ ...year, name: e.target.value })} className="col-span-2" />
            <Input type="date" required aria-label="Start date" value={year.start_date} onChange={(e) => setYear({ ...year, start_date: e.target.value })} />
            <Input type="date" required aria-label="End date" value={year.end_date} onChange={(e) => setYear({ ...year, end_date: e.target.value })} />
            <Button type="submit" className="col-span-2">Add academic year</Button>
          </form>
          <ul className="divide-y divide-slate-100 text-sm">
            {years.data?.map((y) => (
              <li key={y.id} className="flex items-center justify-between gap-2 py-2">
                <span><b>{y.name}</b><span className="block text-xs text-slate-500">{formatDate(y.start_date)} – {formatDate(y.end_date)}</span></span>
                {y.is_current ? <Badge tone="green">Current</Badge> : <Button variant="outline" size="sm" onClick={() => run(() => api.put(`/academic-years/${y.id}/current`), years.reload)}>Make current</Button>}
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
