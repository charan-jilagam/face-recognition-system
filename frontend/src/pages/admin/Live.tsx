import { RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { TrailDialog } from "@/components/TrailDialog";
import { TrailMap, type Pin } from "@/components/TrailMap";
import { Avatar, Badge, Button, Card, EmptyState, ErrorState, PageHeader, PageSkeleton } from "@/components/ui";
import { get } from "@/lib/api";
import type { CampusLocation, Ping } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatTime, titleCase } from "@/lib/utils";

interface OnDuty { user_id: number; name: string; code: string; role: string; attendance_id: number; check_in_at: string; sharing: boolean; last: Ping | null }

export default function LiveLocation() {
  const live = useQuery(() => get<OnDuty[]>("/attendance/live"), []);
  const campus = useQuery(() => get<CampusLocation>("/location"), []);
  const [trail, setTrail] = useState<{ id: number; name: string } | null>(null);
  const reload = live.reload;
  useEffect(() => {
    const timer = setInterval(() => void reload(), 60000);
    return () => clearInterval(timer);
  }, [reload]);
  const pins = useMemo<Pin[]>(() => (live.data ?? []).flatMap((p) => (p.last ? [{ ...p.last, label: p.name }] : [])), [live.data]);

  return (
    <>
      <PageHeader title="Live location" subtitle="Faculty and staff who are checked in right now"
        actions={<Button variant="outline" onClick={() => void reload()}><RefreshCw className="h-4 w-4" />Refresh</Button>} />
      {live.error ? <ErrorState message={live.error} onRetry={reload} /> : !live.data ? <PageSkeleton /> : (
        <div className="grid items-start gap-4 lg:grid-cols-5">
          <Card className="p-2 sm:p-2 lg:col-span-3"><TrailMap campus={campus.data} pins={pins} className="h-80 lg:h-[32rem]" /></Card>
          <Card className="lg:col-span-2">
            {live.data.length === 0 ? <EmptyState title="Nobody is on duty">People appear here after they check in.</EmptyState> : (
              <ul className="divide-y divide-slate-100">
                {live.data.map((p) => (
                  <li key={p.user_id} className="flex items-center gap-3 py-3 text-sm">
                    <Avatar name={p.name} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold text-navy">{p.name}</p>
                      <p className="text-xs text-slate-500">{titleCase(p.role)}, in {formatTime(p.check_in_at)}{p.last ? `, seen ${formatTime(p.last.at)}` : ""}</p>
                      <div className="mt-1">
                        {!p.last ? <Badge>{p.sharing ? "Waiting for position" : "Not sharing"}</Badge>
                          : <Badge tone={p.last.inside === false ? "red" : "green"}>{p.last.inside === false ? "Outside campus" : "On campus"}</Badge>}
                      </div>
                    </div>
                    <Button size="sm" variant="outline" onClick={() => setTrail({ id: p.attendance_id, name: p.name })}>Trail</Button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
      {trail && <TrailDialog {...trail} onClose={() => setTrail(null)} />}
    </>
  );
}
