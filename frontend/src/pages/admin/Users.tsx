import type { ColumnDef } from "@tanstack/react-table";
import { KeyRound, ShieldPlus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { SecretDialog } from "@/components/MemberDialogs";
import { Avatar, Badge, Button, ConfirmDialog, ErrorState, Field, Input, Modal, PageHeader, Select } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { api, errorMessage, get } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Member, Page } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDate, formatTime, titleCase } from "@/lib/utils";
import { resetLink } from "./People";

export default function Users() {
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const [admin, setAdmin] = useState({ code: "", name: "", email: "" });
  const [toggling, setToggling] = useState<Member | null>(null);
  const [secret, setSecret] = useState<{ title: string; note: string; value: string } | null>(null);
  const { data, error, loading, reload } = useQuery(() => get<Page<Member>>("/users", { q: q || undefined, role: role || undefined, page }), [q, role, page]);

  const run = async (work: () => Promise<void>) => {
    try {
      await work();
      void reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };
  const reset = (m: Member) => run(async () => {
    const { data } = await api.post<{ reset_token: string }>(`/users/${m.id}/reset-password`);
    setSecret({ title: `Reset link for ${m.name}`, note: "Share privately. Works once, for 30 minutes.", value: resetLink(data.reset_token) });
  });

  const columns: ColumnDef<Member, any>[] = [
    { accessorKey: "name", header: "User", cell: (c) => <div className="flex items-center gap-3"><Avatar name={c.row.original.name} /><div className="min-w-0"><span className="block font-semibold text-navy">{c.row.original.name}</span><span className="block break-all text-xs text-slate-500">{c.row.original.code}, {c.row.original.email}</span></div></div> },
    { accessorKey: "role", header: "Role", cell: (c) => <Badge tone="blue">{titleCase(c.getValue<string>())}</Badge> },
    { accessorKey: "last_login_at", header: "Last sign-in", cell: (c) => (c.getValue() ? `${formatDate(c.getValue<string>())} ${formatTime(c.getValue<string>())}` : "Never") },
    { accessorKey: "is_active", header: "Active", cell: (c) => (
      <input type="checkbox" role="switch" aria-label={`${c.row.original.name} active`} className="h-5 w-5 accent-brand-600" checked={c.row.original.is_active} disabled={c.row.original.id === user!.id} onChange={() => setToggling(c.row.original)} />
    ) },
    { id: "actions", header: "Password", enableSorting: false, cell: (c) => <Button variant="outline" size="sm" onClick={() => reset(c.row.original)}><KeyRound className="h-4 w-4" />Reset</Button> },
  ];

  return (
    <>
      <PageHeader title="User management" subtitle="Accounts, activation and password resets" actions={<Button onClick={() => setAdding(true)}><ShieldPlus className="h-4 w-4" />Add admin</Button>} />
      <div className="mb-4 grid gap-2 sm:grid-cols-2">
        <Input placeholder="Search" aria-label="Search" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select aria-label="Role" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }}><option value="">All roles</option>{["ADMIN", "FACULTY", "STAFF", "STUDENT"].map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</Select>
      </div>
      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <DataTable columns={columns} data={data?.items} loading={loading} pagination={data && { page, pageSize: data.page_size, total: data.total, onPage: setPage }} />
      )}
      <Modal open={adding} onClose={() => setAdding(false)} title="Add administrator">
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            const { data } = await api.post<Member>("/users", admin);
            setAdding(false);
            setAdmin({ code: "", name: "", email: "" });
            setSecret({ title: `${data.name} created`, note: "Temporary password, shown once.", value: data.temporary_password! });
          });
        }}>
          <Field label="ID"><Input required value={admin.code} onChange={(e) => setAdmin({ ...admin, code: e.target.value })} /></Field>
          <Field label="Full name"><Input required value={admin.name} onChange={(e) => setAdmin({ ...admin, name: e.target.value })} /></Field>
          <Field label="Email"><Input required type="email" value={admin.email} onChange={(e) => setAdmin({ ...admin, email: e.target.value })} /></Field>
          <Button type="submit" className="w-full">Create</Button>
        </form>
      </Modal>
      <ConfirmDialog open={Boolean(toggling)} danger={toggling?.is_active} title={toggling?.is_active ? "Deactivate account?" : "Activate account?"} message={toggling?.name ?? ""}
        onClose={() => setToggling(null)} onConfirm={() => { const m = toggling!; setToggling(null); void run(async () => { await api.put(`/users/${m.id}/status`, { is_active: !m.is_active }); }); }} />
      {secret && <SecretDialog {...secret} onClose={() => setSecret(null)} />}
    </>
  );
}
