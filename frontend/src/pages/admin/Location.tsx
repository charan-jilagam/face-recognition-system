import { LocateFixed, Save } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { MapView } from "@/components/MapView";
import { Button, Card, ErrorState, Field, Input, PageHeader, PageSkeleton } from "@/components/ui";
import { useLocationFix } from "@/lib/geo";
import { api, errorMessage, get } from "@/lib/api";
import type { CampusLocation } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";

export default function LocationPage() {
  const loaded = useQuery(() => get<CampusLocation>("/location"), []);
  const [form, setForm] = useState<{ name: string; address: string; latitude: string; longitude: string; radius_m: number; is_enabled: boolean }>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const d = loaded.data;
    if (d) setForm({ name: d.name, address: d.address, latitude: d.latitude?.toString() ?? "", longitude: d.longitude?.toString() ?? "", radius_m: d.radius_m, is_enabled: d.is_enabled });
  }, [loaded.data]);

  const lat = form && form.latitude.trim() !== "" ? Number(form.latitude) : NaN;
  const lon = form && form.longitude.trim() !== "" ? Number(form.longitude) : NaN;
  const radius = form?.radius_m ?? 0;
  const dashed = !form?.is_enabled;
  const chosen = Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
  const circle = useMemo(() => (chosen ? { latitude: lat, longitude: lon, radius, dashed } : null), [chosen, lat, lon, radius, dashed]);
  const spots = useMemo(() => (chosen ? [{ latitude: lat, longitude: lon, label: "College location" }] : []), [chosen, lat, lon]);
  const place = useCallback((latitude: number, longitude: number) => setForm((f) => f && { ...f, latitude: latitude.toFixed(6), longitude: longitude.toFixed(6) }), []);

  // Sample until the fix is sharp: a rough college point would flag everyone as outside.
  const gps = useLocationFix();
  const { fix, settled, error: gpsError, stop } = gps;
  const [locating, setLocating] = useState(false);
  useEffect(() => {
    if (!locating) return;
    if (gpsError && !fix) { toast.error(gpsError); setLocating(false); stop(); }
    else if (fix && settled) {
      if (fix.accuracy <= 100) { place(fix.latitude, fix.longitude); toast.success(`Position set, accurate to ${Math.round(fix.accuracy)} m`); }
      else toast.error(`Only accurate to ${Math.round(fix.accuracy)} m. Use a phone at the college, or click the map.`);
      setLocating(false);
      stop();
    }
  }, [locating, fix, settled, gpsError, stop, place]);

  if (loaded.error) return <ErrorState message={loaded.error} onRetry={loaded.reload} />;
  if (!form) return <PageSkeleton />;

  const latitude = Number(form.latitude);
  const longitude = Number(form.longitude);
  const valid = form.latitude.trim() !== "" && form.longitude.trim() !== "" && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
  const set = (patch: Partial<typeof form>) => setForm({ ...form, ...patch });

  const save = async () => {
    setBusy(true);
    try {
      await api.put("/location", { ...form, latitude, longitude });
      toast.success("Geofence saved. It applies to the next check-in.");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Location & geofence" subtitle="Click the map or drag the marker to set the college" />
      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <Card className="space-y-4">
          <Field label="College name"><Input value={form.name} maxLength={160} onChange={(e) => set({ name: e.target.value })} /></Field>
          <Field label="Address"><Input value={form.address} maxLength={400} onChange={(e) => set({ address: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Latitude"><Input inputMode="decimal" value={form.latitude} onChange={(e) => set({ latitude: e.target.value })} /></Field>
            <Field label="Longitude"><Input inputMode="decimal" value={form.longitude} onChange={(e) => set({ longitude: e.target.value })} /></Field>
          </div>
          <Button variant="outline" className="w-full" loading={locating} onClick={() => { setLocating(true); gps.start(); }}><LocateFixed className="h-4 w-4" />{locating ? (fix ? `Improving, ±${Math.round(fix.accuracy)} m` : "Finding you…") : "Use my current location"}</Button>
          <Field label={`Allowed radius: ${form.radius_m} m`}>
            <input type="range" min={20} max={2000} step={10} value={Math.min(form.radius_m, 2000)} className="w-full accent-brand-600" onChange={(e) => set({ radius_m: Number(e.target.value) })} />
            <Input type="number" min={20} max={5000} aria-label="Radius in metres" value={form.radius_m} onChange={(e) => set({ radius_m: Number(e.target.value) })} />
          </Field>
          <label className="flex items-center gap-3 rounded-xl border border-slate-200 bg-surface p-3 text-sm font-semibold">
            <input type="checkbox" role="switch" className="h-5 w-5 accent-brand-600" checked={form.is_enabled} onChange={(e) => set({ is_enabled: e.target.checked })} />
            Restrict attendance to this area
          </label>
          {!form.is_enabled && <p className="text-xs font-medium text-amber-700">Anyone can mark attendance from anywhere while this is off.</p>}
          <Button className="w-full" loading={busy} disabled={!valid || form.radius_m < 20 || form.radius_m > 5000} onClick={save}><Save className="h-4 w-4" />Save location</Button>
        </Card>
        <Card className="p-2 sm:p-2"><MapView circle={circle} spots={spots} onPick={place} className="h-[22rem] lg:h-[34rem]" /></Card>
      </div>
    </>
  );
}
