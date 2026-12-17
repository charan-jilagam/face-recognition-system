import { useMemo } from "react";
import type { CampusLocation } from "@/lib/types";
import { MapView } from "./MapView";

export interface Pin { latitude: number; longitude: number; label: string; inside: boolean | null }

/** Campus circle plus positions; `line` joins them into a trail. */
export function TrailMap({ campus, pins, line, className }: { campus?: CampusLocation; pins: Pin[]; line?: boolean; className?: string }) {
  const circle = useMemo(
    () => (campus?.latitude != null && campus.longitude != null ? { latitude: campus.latitude, longitude: campus.longitude, radius: campus.radius_m } : null),
    [campus],
  );
  const spots = useMemo(() => pins.map((p) => ({ latitude: p.latitude, longitude: p.longitude, label: p.label, tone: p.inside === false ? ("bad" as const) : ("good" as const) })), [pins]);
  return <MapView circle={circle} spots={spots} line={line} className={className} />;
}
