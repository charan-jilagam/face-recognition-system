import { RotateCcw, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";
import type { AttendanceRecord } from "@/lib/types";

/** Shown to a member whose check-in or check-out was recorded off campus today. */
export function RetakeNotice({ record, base }: { record: AttendanceRecord; base: string }) {
  if (!record.can_retake_check_in && !record.can_retake_check_out) return null;
  const which = record.can_retake_check_out ? "out" : "in";
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-left">
      <p className="flex items-start gap-2 text-sm font-semibold text-amber-800">
        <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        Your check-{which} was recorded outside campus. Retake it once you're inside.
      </p>
      <Link to={`${base}/attendance?retake=${which}`} className="mt-3 flex h-11 items-center justify-center gap-2 rounded-xl border border-amber-200 bg-surface text-sm font-semibold text-navy">
        <RotateCcw className="h-4 w-4" aria-hidden />Retake check-{which}
      </Link>
    </div>
  );
}
