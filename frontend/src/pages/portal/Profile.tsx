import { KeyRound, ScanFace } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Avatar, Badge, Button, buttonClass, Card, ConfirmDialog, PageHeader } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Member } from "@/lib/types";
import { formatDate, titleCase } from "@/lib/utils";

export default function Profile() {
  const { user, setUser } = useAuth();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const me = user!;

  const details: [string, string | number | null | undefined][] = [
    [me.role === "STUDENT" ? "Student ID" : "Employee ID", me.code],
    ["Email", me.email], ["Phone", me.phone], ["Department", me.department],
    ...(me.role === "STUDENT"
      ? ([["Roll number", me.roll_number], ["Course", me.course], ["Year", me.year], ["Section", me.section]] as [string, string | number | null | undefined][])
      : ([["Designation", me.designation]] as [string, string | undefined][])),
    ["Date of joining", me.joining_date ? formatDate(me.joining_date) : null],
  ];

  const withdraw = async () => {
    setBusy(true);
    try {
      await api.delete(`/face/${me.id}`);
      setUser((await api.get<Member>("/auth/me")).data);
      toast.success("Your face data has been deleted.");
      setConfirm(false);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="My profile" actions={<Link to="/change-password" className={buttonClass({ variant: "outline" })}><KeyRound className="h-4 w-4" />Change password</Link>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center gap-4">
            <Avatar name={me.name} className="h-16 w-16 text-xl" />
            <div><p className="text-lg font-extrabold">{me.name}</p><Badge tone="blue">{titleCase(me.role)}</Badge></div>
          </div>
          <dl className="grid gap-4 sm:grid-cols-2">
            {details.map(([label, value]) => (
              <div key={label}><dt className="text-[13px] text-slate-500">{label}</dt><dd className="break-words font-semibold">{value || "—"}</dd></div>
            ))}
          </dl>
        </Card>
        <Card>
          <ScanFace className="h-8 w-8 text-brand-600" />
          <h2 className="mt-3 font-extrabold">Face data</h2>
          <div className="my-2">{me.face_enrolled ? <Badge tone="green">Enrolled</Badge> : <Badge tone="amber">Not enrolled</Badge>}</div>
          <p className="text-sm text-slate-500">
            {me.face_enrolled
              ? "Numeric face templates are stored to verify your attendance. Enrolment photos are not kept."
              : "Ask the administrator to enrol your face before marking attendance."}
          </p>
          {me.consent_at && <p className="mt-2 text-xs text-slate-400">Consent recorded {formatDate(me.consent_at)}</p>}
          {me.face_enrolled && <Button variant="outline" className="mt-4 w-full text-rose-600" onClick={() => setConfirm(true)}>Withdraw consent and delete</Button>}
        </Card>
      </div>
      <ConfirmDialog open={confirm} danger busy={busy} title="Delete your face data?" confirmLabel="Delete face data"
        message="You will not be able to mark attendance until the administrator enrols you again."
        onClose={() => setConfirm(false)} onConfirm={withdraw} />
    </>
  );
}
