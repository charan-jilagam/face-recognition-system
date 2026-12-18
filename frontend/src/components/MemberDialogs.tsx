import { zodResolver } from "@hookform/resolvers/zod";
import { Copy, Download, Upload } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button, buttonClass, Field, Input, Modal, Select } from "@/components/ui";
import { api, errorMessage, get, apiBase } from "@/lib/api";
import { useDepartments } from "@/lib/options";
import type { Member } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { downloadText } from "@/lib/utils";

export type Kind = "students" | "faculty" | "staff";

export const memberSchema = (kind: Kind) =>
  z.object({
    code: z.string().trim().regex(/^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$/, "Letters, digits, - and _ only"),
    name: z.string().trim().min(1, "Name is required").max(120),
    email: z.string().trim().email("Enter a valid email"),
    phone: z.string().trim().regex(/^(\+?[0-9 -]{7,18})?$/, "Enter a valid phone number"),
    department_id: z.string(),
    joining_date: z.string(),
    roll_number: kind === "students" ? z.string().trim().min(1, "Roll number is required") : z.string(),
    course: z.string().max(80),
    year: z.string(),
    section: z.string().max(10),
    academic_year_id: z.string(),
    designation: z.string().max(80),
  });

type Values = z.infer<ReturnType<typeof memberSchema>>;

export function MemberForm({ kind, member, onDone, onClose }: { kind: Kind; member: Member | null; onDone: (saved: Member) => void; onClose: () => void }) {
  const departments = useDepartments();
  const years = useQuery(() => get<{ id: number; name: string }[]>("/academic-years"), []);
  const text = (value: unknown) => (value == null ? "" : String(value));
  const form = useForm<Values>({
    resolver: zodResolver(memberSchema(kind)),
    defaultValues: {
      code: text(member?.code), name: text(member?.name), email: text(member?.email), phone: text(member?.phone),
      department_id: text(member?.department_id), joining_date: text(member?.joining_date),
      roll_number: text(member?.roll_number), course: text(member?.course), year: text(member?.year),
      section: text(member?.section), academic_year_id: text(member?.academic_year_id), designation: text(member?.designation),
    },
  });
  const errors = form.formState.errors;
  const students = kind === "students";

  const submit = form.handleSubmit(async (v) => {
    const number = (value: string) => (value ? Number(value) : null);
    const body = {
      name: v.name, email: v.email, phone: v.phone, department_id: number(v.department_id), joining_date: v.joining_date || null,
      ...(students
        ? { roll_number: v.roll_number, course: v.course, year: number(v.year), section: v.section, academic_year_id: number(v.academic_year_id) }
        : { designation: v.designation }),
    };
    try {
      const { data } = member ? await api.put<Member>(`/${kind}/${member.id}`, body) : await api.post<Member>(`/${kind}`, { ...body, code: v.code });
      onDone(data);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  });

  // Options load asynchronously, so selects are keyed to re-apply their value.
  return (
    <Modal open wide onClose={onClose} title={member ? `Edit ${member.name}` : students ? "Add student" : kind === "faculty" ? "Add faculty" : "Add staff member"}
      description={member ? undefined : "A temporary password is generated and shown once."}>
      <form onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-2">
        <Field label={students ? "Student ID" : "Employee ID"} error={errors.code?.message}><Input disabled={Boolean(member)} {...form.register("code")} /></Field>
        <Field label="Full name" error={errors.name?.message}><Input {...form.register("name")} /></Field>
        <Field label="Email" error={errors.email?.message}><Input type="email" {...form.register("email")} /></Field>
        <Field label="Phone" error={errors.phone?.message}><Input type="tel" {...form.register("phone")} /></Field>
        <Field label="Department">
          <Select key={departments.data?.length ?? 0} {...form.register("department_id")}>
            <option value="">Unassigned</option>
            {departments.data?.filter((d) => d.is_active || d.id === member?.department_id).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
        </Field>
        <Field label="Date of joining"><Input type="date" {...form.register("joining_date")} /></Field>
        {students ? (
          <>
            <Field label="Roll number" error={errors.roll_number?.message}><Input {...form.register("roll_number")} /></Field>
            <Field label="Course" error={errors.course?.message}><Input placeholder="B.Tech" {...form.register("course")} /></Field>
            <Field label="Year"><Select {...form.register("year")}><option value="">—</option>{[1, 2, 3, 4, 5, 6].map((y) => <option key={y} value={y}>{y}</option>)}</Select></Field>
            <Field label="Section" error={errors.section?.message}><Input {...form.register("section")} /></Field>
            <Field label="Academic year">
              <Select key={years.data?.length ?? 0} {...form.register("academic_year_id")}>
                <option value="">—</option>
                {years.data?.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}
              </Select>
            </Field>
          </>
        ) : (
          <Field label="Designation" error={errors.designation?.message}><Input {...form.register("designation")} /></Field>
        )}
        <div className="flex justify-end gap-2 sm:col-span-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={form.formState.isSubmitting}>{member ? "Save changes" : "Create"}</Button>
        </div>
      </form>
    </Modal>
  );
}

/** Temporary passwords and reset links are shown exactly once. */
export function SecretDialog({ title, note, value, onClose }: { title: string; note: string; value: string; onClose: () => void }) {
  return (
    <Modal open onClose={onClose} title={title} description={note}>
      <p className="break-all rounded-xl bg-slate-100 p-4 font-mono text-sm font-bold">{value}</p>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigator.clipboard?.writeText(value).then(() => toast.success("Copied"))}><Copy className="h-4 w-4" />Copy</Button>
        <Button onClick={onClose}>Done</Button>
      </div>
    </Modal>
  );
}

interface ImportResult { created: { code: string; name: string; temporary_password: string }[]; errors: { line: number; message: string }[] }

export function ImportDialog({ kind, onDone, onClose }: { kind: Kind; onDone: () => void; onClose: () => void }) {
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const upload = async (file?: File) => {
    if (!file) return;
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const { data } = await api.post<ImportResult>(`/${kind}/import`, form);
      setResult(data);
      onDone();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const csvCell = (v: string) => `"${(/^[=+\-@]/.test(v) ? `'${v}` : v).replace(/"/g, '""')}"`;

  return (
    <Modal open onClose={onClose} title="Import from CSV" description="Use the template. department_code must match an existing department.">
      {!result ? (
        <div className="space-y-3">
          <a className={buttonClass({ variant: "outline" })} href={`${apiBase}/${kind}/import-template`}><Download className="h-4 w-4" />Download template</a>
          <label className="flex cursor-pointer flex-col items-center gap-2 rounded-2xl border-2 border-dashed border-slate-200 p-8 text-sm font-semibold text-slate-600 hover:border-brand-500">
            <Upload className="h-7 w-7 text-brand-600" />{busy ? "Importing…" : "Choose a CSV file (1 MB max)"}
            <input type="file" accept=".csv,text/csv" className="sr-only" disabled={busy} onChange={(e) => upload(e.target.files?.[0])} />
          </label>
        </div>
      ) : (
        <div className="space-y-3 text-sm">
          <p><b>{result.created.length}</b> created, <b>{result.errors.length}</b> skipped.</p>
          {result.errors.length > 0 && <ul className="max-h-40 overflow-y-auto rounded-xl bg-rose-50 p-3 text-rose-700">{result.errors.map((e) => <li key={e.line}>Line {e.line}: {e.message}</li>)}</ul>}
          {result.created.length > 0 && (
            <Button onClick={() => downloadText(`${kind}-temporary-passwords.csv`, ["code,name,temporary_password", ...result.created.map((c) => [c.code, c.name, c.temporary_password].map(csvCell).join(","))].join("\n"))}>
              <Download className="h-4 w-4" />Download temporary passwords (only chance)
            </Button>
          )}
        </div>
      )}
    </Modal>
  );
}
