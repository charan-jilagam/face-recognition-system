import { zodResolver } from "@hookform/resolvers/zod";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorState, Field, Input, Modal, PageHeader, PageSkeleton } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { useDepartments } from "@/lib/options";
import type { Department } from "@/lib/types";

const schema = z.object({ code: z.string().trim().min(1, "Required").max(20), name: z.string().trim().min(1, "Required").max(120), is_active: z.boolean() });

function DepartmentForm({ row, onClose, onSaved }: { row: Department | null; onClose: () => void; onSaved: () => void }) {
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { code: row?.code ?? "", name: row?.name ?? "", is_active: row?.is_active ?? true } });
  const submit = form.handleSubmit(async (values) => {
    try {
      if (row) await api.put(`/departments/${row.id}`, values);
      else await api.post("/departments", values);
      onSaved();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  });
  return (
    <Modal open onClose={onClose} title={row ? "Edit department" : "Add department"}>
      <form onSubmit={submit} noValidate className="space-y-4">
        <Field label="Code" error={form.formState.errors.code?.message}><Input placeholder="CSE" {...form.register("code")} /></Field>
        <Field label="Name" error={form.formState.errors.name?.message}><Input {...form.register("name")} /></Field>
        <label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" className="h-5 w-5 accent-brand-600" {...form.register("is_active")} />Active</label>
        <Button type="submit" className="w-full" loading={form.formState.isSubmitting}>Save</Button>
      </form>
    </Modal>
  );
}

export default function Departments() {
  const { data, error, reload } = useDepartments();
  const [editing, setEditing] = useState<Department | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<Department | null>(null);
  const remove = async () => {
    try {
      await api.delete(`/departments/${deleting!.id}`);
      toast.success("Department deleted");
      void reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
    setDeleting(null);
  };
  return (
    <>
      <PageHeader title="Departments" actions={<Button onClick={() => setEditing(null)}><Plus className="h-4 w-4" />Add department</Button>} />
      {error ? <ErrorState message={error} onRetry={reload} /> : !data ? <PageSkeleton /> : data.length === 0 ? (
        <Card><EmptyState title="No departments yet">Add departments before adding members.</EmptyState></Card>
      ) : (
        <Card className="max-w-3xl p-0 sm:p-0">
          <ul className="divide-y divide-slate-100">
            {data.map((d) => (
              <li key={d.id} className="flex items-center gap-4 px-4 py-4 sm:px-6">
                <span className="w-14 shrink-0 font-display text-sm font-bold text-brand-600">{d.code}</span>
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-navy">{d.name}</p>
                  <p className="text-sm text-slate-500">{d.members} member{d.members === 1 ? "" : "s"}</p>
                </div>
                {!d.is_active && <Badge>Inactive</Badge>}
                <div className="flex">
                  <Button variant="ghost" size="icon" aria-label={`Edit ${d.name}`} onClick={() => setEditing(d)}><Pencil className="h-4 w-4" /></Button>
                  <Button variant="ghost" size="icon" aria-label={`Delete ${d.name}`} onClick={() => setDeleting(d)}><Trash2 className="h-4 w-4 text-rose-600" /></Button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {editing !== undefined && <DepartmentForm row={editing} onClose={() => setEditing(undefined)} onSaved={() => { setEditing(undefined); toast.success("Saved"); void reload(); }} />}
      <ConfirmDialog open={Boolean(deleting)} danger title="Delete department?" message={`${deleting?.name ?? ""} can only be deleted when no members belong to it.`} confirmLabel="Delete" onClose={() => setDeleting(null)} onConfirm={remove} />
    </>
  );
}
