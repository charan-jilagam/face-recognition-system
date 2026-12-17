import { Check, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Avatar, Button, Card, EmptyState, ErrorState, Field, Modal, PageHeader, PageSkeleton } from "@/components/ui";
import { LeaveBadge, leaveDates } from "@/components/leave";
import { api, errorMessage, get } from "@/lib/api";
import type { Leave } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { titleCase } from "@/lib/utils";

export default function LeaveRequests() {
  const [status, setStatus] = useState("PENDING");
  const { data, error, loading, reload } = useQuery(() => get<Leave[]>("/leaves", status ? { status } : undefined), [status]);
  const [deciding, setDeciding] = useState<{ leave: Leave; approve: boolean } | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const decide = async () => {
    setBusy(true);
    try {
      await api.post(`/leaves/${deciding!.leave.id}/decision`, { approve: deciding!.approve, note });
      toast.success(deciding!.approve ? "Leave approved" : "Leave rejected");
      setDeciding(null);
      void reload();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Leave requests" subtitle="The member gets an email with your decision" />
      <div className="panel mb-4 flex gap-1 overflow-x-auto rounded-xl p-1 sm:w-fit">
        {[["PENDING", "Waiting"], ["APPROVED", "Approved"], ["REJECTED", "Rejected"], ["", "All"]].map(([key, label]) => (
          <button key={key} aria-pressed={status === key} onClick={() => setStatus(key)} className={`flex-auto whitespace-nowrap rounded-lg px-4 py-2 text-sm font-semibold ${status === key ? "bg-brand-600 text-white" : "text-slate-500"}`}>{label}</button>
        ))}
      </div>
      {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <PageSkeleton /> : !data?.length ? (
        <Card><EmptyState title="No requests here">New requests appear as soon as they are sent.</EmptyState></Card>
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {data.map((leave) => (
            <li key={leave.id} className="panel rounded-2xl p-4">
              <div className="flex items-start gap-3">
                <Avatar name={leave.name ?? "?"} />
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-navy">{leave.name}</p>
                  <p className="text-xs text-slate-500">{leave.code}{leave.department ? `, ${leave.department}` : ""}</p>
                </div>
                <LeaveBadge status={leave.status} />
              </div>
              <p className="mt-3 text-sm font-semibold text-navy">{titleCase(leave.leave_type)} leave, {leaveDates(leave)}</p>
              <p className="mt-1 break-words text-sm text-slate-500">{leave.reason}</p>
              {leave.decision_note && <p className="mt-1 text-sm text-slate-500">Note: {leave.decision_note}</p>}
              {leave.status === "PENDING" && (
                <div className="mt-3 flex gap-2">
                  <Button size="sm" className="flex-1" onClick={() => { setNote(""); setDeciding({ leave, approve: true }); }}><Check className="h-4 w-4" />Approve</Button>
                  <Button size="sm" variant="outline" className="flex-1" onClick={() => { setNote(""); setDeciding({ leave, approve: false }); }}><X className="h-4 w-4" />Reject</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {deciding && (
        <Modal open onClose={() => setDeciding(null)} title={`${deciding.approve ? "Approve" : "Reject"} leave`} description={`${deciding.leave.name}, ${leaveDates(deciding.leave)}`}>
          <Field label="Note to the member (optional)">
            <textarea className="min-h-24 w-full rounded-xl border border-slate-200 bg-surface p-3 text-sm" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setDeciding(null)}>Cancel</Button>
            <Button variant={deciding.approve ? "primary" : "danger"} loading={busy} onClick={decide}>{deciding.approve ? "Approve" : "Reject"}</Button>
          </div>
        </Modal>
      )}
    </>
  );
}
