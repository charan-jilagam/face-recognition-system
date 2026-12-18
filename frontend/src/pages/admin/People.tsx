import type { ColumnDef } from "@tanstack/react-table";
import { Download, KeyRound, Pencil, Plus, ScanFace, Search, Upload, UserCheck, UserX } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { ImportDialog, MemberForm, SecretDialog, type Kind } from "@/components/MemberDialogs";
import { Avatar, Badge, Button, buttonClass, ConfirmDialog, ErrorState, Input, Modal, PageHeader, Select } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { api, errorMessage, get, apiBase } from "@/lib/api";
import { useDepartments } from "@/lib/options";
import type { Member, Page } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDate } from "@/lib/utils";

const TITLES: Record<Kind, string> = { students: "Students", faculty: "Faculty", staff: "Non-Teaching Staff" };

export const resetLink = (token: string) => `${window.location.origin}${import.meta.env.BASE_URL.replace(/\/$/, "")}/reset-password#${token}`;

export default function People({ kind }: { kind: Kind }) {
  const [q, setQ] = useState("");
  const [department, setDepartment] = useState("");
  const [active, setActive] = useState("true");
  const [face, setFace] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Member | null | undefined>(undefined);
  const [viewing, setViewing] = useState<Member | null>(null);
  const [toggling, setToggling] = useState<Member | null>(null);
  const [importing, setImporting] = useState(false);
  const [secret, setSecret] = useState<{ title: string; note: string; value: string } | null>(null);
  const departments = useDepartments();

  const filters = { q: q || undefined, department_id: department || undefined, active: active || undefined, face: face || undefined };
  const { data, error, loading, reload } = useQuery(() => get<Page<Member>>(`/${kind}`, { ...filters, page }), [kind, q, department, active, face, page]);
  const filter = (set: (v: string) => void) => (e: { target: { value: string } }) => { set(e.target.value); setPage(1); };

  const toggle = async () => {
    const m = toggling!;
    try {
      if (m.is_active) await api.delete(`/${kind}/${m.id}`);
      else await api.put(`/${kind}/${m.id}`, { is_active: true });
      toast.success(m.is_active ? "Account deactivated" : "Account activated");
      setToggling(null);
      void reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  const reset = async (m: Member) => {
    try {
      const { data } = await api.post<{ reset_token: string }>(`/users/${m.id}/reset-password`);
      setSecret({ title: `Reset link for ${m.name}`, note: "Share privately. Works once, for 30 minutes.", value: resetLink(data.reset_token) });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  const columns: ColumnDef<Member, any>[] = [
    { accessorKey: "name", header: "Name", cell: (c) => (
      <button className="flex items-center gap-3 text-left" onClick={() => setViewing(c.row.original)}>
        <Avatar name={c.row.original.name} />
        <span className="min-w-0">
          <span className="block font-semibold text-navy hover:text-brand-600">{c.row.original.name}</span>
          <span className="block break-all text-xs text-slate-500">{c.row.original.code}, {c.row.original.email}</span>
        </span>
      </button>
    ) },
    ...(kind === "students"
      ? [{ accessorKey: "roll_number", header: "Roll no." } as ColumnDef<Member>]
      : [{ accessorKey: "designation", header: "Designation", cell: (c: any) => c.getValue() || "—" } as ColumnDef<Member>]),
    { accessorKey: "department", header: "Department", cell: (c) => c.getValue() || "—" },
    { accessorKey: "face_enrolled", header: "Face", cell: (c) => (c.getValue() ? <Badge tone="green">Enrolled</Badge> : <Badge tone="amber">Pending</Badge>) },
    { accessorKey: "is_active", header: "Status", cell: (c) => (c.getValue() ? <Badge tone="blue">Active</Badge> : <Badge>Inactive</Badge>) },
    { id: "actions", header: "Actions", enableSorting: false, cell: (c) => {
      const m = c.row.original;
      return (
        <div className="flex justify-end gap-1">
          <Button variant="ghost" size="icon" aria-label={`Edit ${m.name}`} onClick={() => setEditing(m)}><Pencil className="h-4 w-4" /></Button>
          <Link className={buttonClass({ variant: "ghost", size: "icon" })} aria-label={`Enrol face for ${m.name}`} to={`/admin/enrollment?user=${m.id}&kind=${kind}`}><ScanFace className="h-4 w-4" /></Link>
          <Button variant="ghost" size="icon" aria-label={`Reset password for ${m.name}`} onClick={() => reset(m)}><KeyRound className="h-4 w-4" /></Button>
          <Button variant="ghost" size="icon" aria-label={`${m.is_active ? "Deactivate" : "Activate"} ${m.name}`} onClick={() => setToggling(m)}>
            {m.is_active ? <UserX className="h-4 w-4 text-rose-600" /> : <UserCheck className="h-4 w-4 text-emerald-600" />}
          </Button>
        </div>
      );
    } },
  ];

  const exportParams = new URLSearchParams(Object.entries(filters).filter(([k, v]) => v && k !== "face") as [string, string][]);

  return (
    <>
      <PageHeader title={TITLES[kind]} subtitle="Search, manage and enrol members" actions={<>
        <Button variant="outline" onClick={() => setImporting(true)}><Upload className="h-4 w-4" />Import</Button>
        <a className={buttonClass({ variant: "outline" })} href={`${apiBase}/${kind}/export?${exportParams}`}><Download className="h-4 w-4" />Export</a>
        <Button onClick={() => setEditing(null)}><Plus className="h-4 w-4" />Add</Button>
      </>} />
      <div className="mb-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <div className="relative">
          <Search className="absolute left-3 top-3.5 h-4 w-4 text-slate-400" aria-hidden />
          <Input className="pl-9" placeholder="Search name, ID or email" aria-label="Search" value={q} onChange={filter(setQ)} />
        </div>
        <Select aria-label="Department" value={department} onChange={filter(setDepartment)}>
          <option value="">All departments</option>
          {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </Select>
        <Select aria-label="Account status" value={active} onChange={filter(setActive)}><option value="">Any status</option><option value="true">Active</option><option value="false">Inactive</option></Select>
        <Select aria-label="Face enrollment" value={face} onChange={filter(setFace)}><option value="">Any face status</option><option value="true">Enrolled</option><option value="false">Not enrolled</option></Select>
      </div>
      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <DataTable columns={columns} data={data?.items} loading={loading} empty="No records match"
          pagination={data && { page, pageSize: data.page_size, total: data.total, onPage: setPage }} />
      )}

      {editing !== undefined && (
        <MemberForm kind={kind} member={editing} onClose={() => setEditing(undefined)} onDone={(saved) => {
          setEditing(undefined);
          toast.success("Saved");
          if (saved.temporary_password) setSecret({ title: `${saved.name} created`, note: "Temporary password (shown once). It must be changed at first sign-in.", value: saved.temporary_password });
          void reload();
        }} />
      )}
      {viewing && (
        <Modal open onClose={() => setViewing(null)} title={viewing.name} description={viewing.code}>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            {Object.entries({
              Email: viewing.email, Phone: viewing.phone, Department: viewing.department, "Roll number": viewing.roll_number,
              Course: viewing.course, Year: viewing.year, Section: viewing.section, Designation: viewing.designation,
              "Joining date": viewing.joining_date && formatDate(viewing.joining_date), "Face images": viewing.face_images,
            }).filter(([, v]) => v !== undefined).map(([k, v]) => (
              <div key={k}><dt className="text-[13px] text-slate-500">{k}</dt><dd className="break-words font-semibold">{v || "—"}</dd></div>
            ))}
          </dl>
          <Link to={`/admin/attendance?user=${viewing.id}&name=${encodeURIComponent(viewing.name)}`} className={buttonClass({ variant: "outline" }) + " mt-5 w-full"}>Attendance history</Link>
        </Modal>
      )}
      {importing && <ImportDialog kind={kind} onClose={() => setImporting(false)} onDone={reload} />}
      {secret && <SecretDialog {...secret} onClose={() => setSecret(null)} />}
      <ConfirmDialog open={Boolean(toggling)} danger={toggling?.is_active} title={toggling?.is_active ? "Deactivate account?" : "Activate account?"}
        message={toggling?.is_active ? `${toggling?.name} will be signed out and cannot mark attendance. History is kept.` : `${toggling?.name} will be able to sign in again.`}
        confirmLabel={toggling?.is_active ? "Deactivate" : "Activate"} onClose={() => setToggling(null)} onConfirm={toggle} />
    </>
  );
}
