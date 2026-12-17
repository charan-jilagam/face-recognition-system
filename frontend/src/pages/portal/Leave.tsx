import { useState } from "react";
import { toast } from "sonner";
import { Button, Card, EmptyState, ErrorState, Field, Input, PageHeader, PageSkeleton, Select } from "@/components/ui";
import { LeaveBadge, leaveDates } from "@/components/leave";
import { api, errorMessage, get } from "@/lib/api";
import type { Leave } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { titleCase, todayIST } from "@/lib/utils";

export default function LeavePage() {
  const { data, error, reload } = useQuery(() => get<Leave[]>("/leaves"), []);
  const blank = { leave_type: "CASUAL", from: todayIST(), to: todayIST(), reason: "" };
  const [form, setForm] = useState(blank);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<typeof form>) => setForm({ ...form, ...patch });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/leaves", form);
      toast.success("Request sent to the administrator");
      setForm(blank);
      void reload();
    } catch (problem) {
      toast.error(errorMessage(problem));
    } finally {
      setBusy(false);
    }
  };
  const cancel = async (id: number) => {
    try {
      await api.post(`/leaves/${id}/cancel`);
      void reload();
    } catch (problem) {
      toast.error(errorMessage(problem));
    }
  };

  return (
    <>
      <PageHeader title="Leave" subtitle="Approved days don't count against your attendance" />
      <div className="grid items-start gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <h2 className="mb-4 text-lg font-bold text-navy">Apply for leave</h2>
          <form onSubmit={submit} className="space-y-3">
            <Field label="Type">
              <Select value={form.leave_type} onChange={(e) => set({ leave_type: e.target.value })}>
                <option value="CASUAL">Casual</option><option value="SICK">Sick</option><option value="ON_DUTY">On duty</option><option value="OTHER">Other</option>
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="From"><Input type="date" required value={form.from} onChange={(e) => set({ from: e.target.value, to: e.target.value > form.to ? e.target.value : form.to })} /></Field>
              <Field label="To"><Input type="date" required min={form.from} value={form.to} onChange={(e) => set({ to: e.target.value })} /></Field>
            </div>
            <Field label="Reason">
              <textarea required minLength={5} maxLength={500} className="min-h-24 w-full rounded-xl border border-slate-200 bg-surface p-3 text-base sm:text-sm" value={form.reason} onChange={(e) => set({ reason: e.target.value })} />
            </Field>
            <Button type="submit" size="lg" className="w-full" loading={busy}>Send request</Button>
          </form>
        </Card>
        <Card className="lg:col-span-3">
          <h2 className="mb-2 text-lg font-bold text-navy">My requests</h2>
          {error ? <ErrorState message={error} onRetry={reload} /> : !data ? <PageSkeleton /> : data.length === 0 ? <EmptyState title="No leave requests yet" /> : (
            <ul className="divide-y divide-slate-100">
              {data.map((leave) => (
                <li key={leave.id} className="flex items-start justify-between gap-3 py-3 text-sm">
                  <div className="min-w-0">
                    <p className="font-semibold text-navy">{titleCase(leave.leave_type)}, {leaveDates(leave)}</p>
                    <p className="break-words text-slate-500">{leave.reason}</p>
                    {leave.decision_note && <p className="text-slate-500">Note: {leave.decision_note}</p>}
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-2">
                    <LeaveBadge status={leave.status} />
                    {leave.status === "PENDING" && <Button size="sm" variant="ghost" onClick={() => cancel(leave.id)}>Cancel request</Button>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
