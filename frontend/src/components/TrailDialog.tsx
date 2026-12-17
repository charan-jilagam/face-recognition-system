import { useMemo } from "react";
import { get } from "@/lib/api";
import type { AttendanceRecord, CampusLocation, Ping } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDuration, formatTime } from "@/lib/utils";
import { TrailMap } from "./TrailMap";
import { EmptyState, ErrorState, Modal, PageSkeleton } from "./ui";

export function TrailDialog({ id, name, onClose }: { id: number; name: string; onClose: () => void }) {
  const trail = useQuery(() => get<{ record: AttendanceRecord; points: Ping[] }>(`/attendance/${id}/trail`), [id]);
  const campus = useQuery(() => get<CampusLocation>("/location"), []);
  const pins = useMemo(() => (trail.data?.points ?? []).map((p) => ({ ...p, label: formatTime(p.at) })), [trail.data]);
  const record = trail.data?.record;
  return (
    <Modal open wide onClose={onClose} title={name}
      description={record ? `In ${formatTime(record.check_in_at)}, out ${formatTime(record.check_out_at)}, total ${formatDuration(record.worked_minutes)}` : undefined}>
      {trail.error ? <ErrorState message={trail.error} /> : !trail.data ? <PageSkeleton /> : pins.length === 0 ? (
        <EmptyState title="No positions recorded">Positions appear when the person shares their location while on duty.</EmptyState>
      ) : (
        <div className="space-y-3">
          <TrailMap campus={campus.data} pins={pins} line />
          <ul className="max-h-48 divide-y divide-slate-100 overflow-y-auto text-sm">
            {trail.data.points.map((p) => (
              <li key={p.at} className="flex justify-between gap-3 py-2">
                <span className="font-semibold tabular-nums">{formatTime(p.at)}</span>
                <span className={p.inside === false ? "text-rose-700" : "text-slate-500"}>{p.inside === false ? "Outside" : "Inside"}{p.distance_m != null && `, ${Math.round(p.distance_m)} m from college`}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Modal>
  );
}
