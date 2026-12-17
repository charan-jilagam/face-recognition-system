import { flexRender, getCoreRowModel, getSortedRowModel, useReactTable, type ColumnDef, type SortingState } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Card, EmptyState, Skeleton } from ".";

interface Props<T> {
  columns: ColumnDef<T, any>[];
  data?: T[];
  loading?: boolean;
  empty?: string;
  /** A purpose-built row for phones, when stacking every column would be noise. */
  mobileRow?: (row: T) => ReactNode;
  pagination?: { page: number; pageSize: number; total: number; onPage: (page: number) => void };
}

/** A table on wide screens; the same columns stack into cards on phones. */
export function DataTable<T>({ columns, data, loading, empty = "Nothing here yet", mobileRow, pagination }: Props<T>) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const table = useReactTable({
    data: data ?? [], columns, state: { sorting }, onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(),
  });
  const rows = table.getRowModel().rows;
  const pages = pagination ? Math.max(1, Math.ceil(pagination.total / pagination.pageSize)) : 1;

  return (
    <Card className="print-full overflow-hidden p-0">
      {loading && !data ? (
        <div className="space-y-3 p-5">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-10" />)}</div>
      ) : rows.length === 0 ? (
        <EmptyState title={empty} />
      ) : (
        <>
          <div className="hidden overflow-x-auto md:block print:block">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200/70 bg-slate-50/70 text-[13px] text-slate-500">
                {table.getHeaderGroups().map((group) => (
                  <tr key={group.id}>
                    {group.headers.map((header) => (
                      <th key={header.id} scope="col" className="px-5 py-3 font-semibold">
                        {header.column.getCanSort() ? (
                          <button className="inline-flex items-center gap-1" onClick={header.column.getToggleSortingHandler()}>
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            {header.column.getIsSorted() === "asc" && <ArrowUp className="h-3 w-3" />}
                            {header.column.getIsSorted() === "desc" && <ArrowDown className="h-3 w-3" />}
                          </button>
                        ) : flexRender(header.column.columnDef.header, header.getContext())}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((row) => (
                  <tr key={row.id} className="hover:bg-brand-50/40">
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-5 py-3.5">{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="divide-y divide-slate-100 md:hidden print:hidden">
            {rows.map((row) => mobileRow ? <li key={row.id} className="p-4">{mobileRow(row.original)}</li> : (
              <li key={row.id} className="space-y-1.5 p-4">
                {row.getVisibleCells().map((cell, index) => {
                  const header = cell.column.columnDef.header;
                  return (
                    <div key={cell.id} className={index === 0 ? "" : "flex items-center justify-between gap-3 text-sm"}>
                      {index > 0 && <span className="text-slate-500">{typeof header === "string" ? header : ""}</span>}
                      <div className="min-w-0 text-right first:text-left">{flexRender(cell.column.columnDef.cell, cell.getContext())}</div>
                    </div>
                  );
                })}
              </li>
            ))}
          </ul>
        </>
      )}
      {pagination && pagination.total > 0 && (
        <div className="no-print flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-500">
          <span>{pagination.total} record{pagination.total === 1 ? "" : "s"}</span>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" aria-label="Previous page" disabled={pagination.page <= 1} onClick={() => pagination.onPage(pagination.page - 1)}><ChevronLeft className="h-4 w-4" /></Button>
            <span>{pagination.page} / {pages}</span>
            <Button variant="outline" size="sm" aria-label="Next page" disabled={pagination.page >= pages} onClick={() => pagination.onPage(pagination.page + 1)}><ChevronRight className="h-4 w-4" /></Button>
          </div>
        </div>
      )}
    </Card>
  );
}
