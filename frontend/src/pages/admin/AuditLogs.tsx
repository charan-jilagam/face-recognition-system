import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { Badge, ErrorState, PageHeader, Select } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { get } from "@/lib/api";
import type { Page } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDate, formatTime } from "@/lib/utils";

interface Entry { id: number; at: string; actor: string; action: string; entity: string; entity_id: string; old: object | null; new: object | null; reason: string; ip: string }

const columns: ColumnDef<Entry, any>[] = [
  { accessorKey: "action", header: "Action", cell: (c) => <Badge tone="blue">{c.getValue<string>()}</Badge> },
  { accessorKey: "at", header: "When", cell: (c) => `${formatDate(c.row.original.at)} ${formatTime(c.row.original.at)}` },
  { accessorKey: "actor", header: "By" },
  { id: "target", header: "Record", accessorFn: (e) => (e.entity ? `${e.entity} #${e.entity_id}` : "—") },
  { id: "changes", header: "Details", enableSorting: false, cell: (c) => {
    const e = c.row.original;
    if (!e.old && !e.new && !e.reason) return "—";
    return (
      <details className="max-w-md text-left">
        <summary className="cursor-pointer font-semibold text-brand-600">View</summary>
        {e.reason && <p className="mt-1">Reason: {e.reason}</p>}
        {e.old && <pre className="mt-1 whitespace-pre-wrap break-all rounded-lg bg-rose-50 p-2 text-xs">{JSON.stringify(e.old, null, 1)}</pre>}
        {e.new && <pre className="mt-1 whitespace-pre-wrap break-all rounded-lg bg-emerald-50 p-2 text-xs">{JSON.stringify(e.new, null, 1)}</pre>}
      </details>
    );
  } },
];

export default function AuditLogs() {
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useQuery(() => get<Page<Entry>>("/audit-logs", { action: action || undefined, page }), [action, page]);
  return (
    <>
      <PageHeader title="Audit logs" subtitle="Who changed what, and when" actions={
        <Select aria-label="Filter by action" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}>
          <option value="">All actions</option>
          {["auth", "user", "face", "attendance", "location", "settings", "department", "holiday", "academic_year", "retention"].map((a) => <option key={a} value={a}>{a.replace("_", " ")}</option>)}
        </Select>} />
      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <DataTable columns={columns} data={data?.items} loading={loading} empty="No entries" pagination={data && { page, pageSize: data.page_size, total: data.total, onPage: setPage }} />
      )}
    </>
  );
}
