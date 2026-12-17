import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import { loadGoogleMaps, onMapsRejected } from "@/lib/maps";

export interface Spot { latitude: number; longitude: number; label: string; tone?: "good" | "bad" | "brand" }

interface Props {
  circle?: { latitude: number; longitude: number; radius: number; dashed?: boolean } | null;
  spots?: Spot[];
  line?: boolean;
  /** Makes the map editable: click it, or drag the first spot. */
  onPick?: (latitude: number, longitude: number) => void;
  className?: string;
}

const COLORS = { good: "#0f9d6e", bad: "#e11d48", brand: "#2456e6" };
const INDIA = { lat: 20.5937, lng: 78.9629 };

function GoogleSurface({ circle, spots = [], line, onPick, className }: Props) {
  const holder = useRef<HTMLDivElement>(null);
  const map = useRef<any>(null);
  const drawn = useRef<any[]>([]);
  const framed = useRef("");
  const pick = useRef(onPick);
  pick.current = onPick;

  useEffect(() => {
    const g = window.google.maps;
    map.current = new g.Map(holder.current, { center: INDIA, zoom: 4, streetViewControl: false, fullscreenControl: false });
    const click = map.current.addListener("click", (e: any) => pick.current?.(e.latLng.lat(), e.latLng.lng()));
    return () => click.remove();
  }, []);

  useEffect(() => {
    const g = window.google.maps;
    drawn.current.forEach((item) => item.setMap(null));
    drawn.current = [];
    const bounds = new g.LatLngBounds();
    const path = spots.map((s) => ({ lat: s.latitude, lng: s.longitude }));
    if (circle) {
      const ring = new g.Circle({ map: map.current, center: { lat: circle.latitude, lng: circle.longitude }, radius: circle.radius, clickable: false,
        strokeColor: COLORS.brand, strokeWeight: 2, strokeOpacity: circle.dashed ? 0.4 : 0.9, fillColor: COLORS.brand, fillOpacity: 0.1 });
      drawn.current.push(ring);
      bounds.union(ring.getBounds());
    }
    spots.forEach((spot, i) => {
      const marker = new g.Marker({ map: map.current, position: path[i], title: spot.label, draggable: Boolean(onPick) && i === 0,
        ...(onPick ? {} : { icon: { path: g.SymbolPath.CIRCLE, scale: 7, fillColor: COLORS[spot.tone ?? "brand"], fillOpacity: 1, strokeColor: "#fff", strokeWeight: 2 } }) });
      if (onPick) marker.addListener("dragend", (e: any) => pick.current?.(e.latLng.lat(), e.latLng.lng()));
      drawn.current.push(marker);
      bounds.extend(path[i]);
    });
    if (line && path.length > 1) drawn.current.push(new g.Polyline({ map: map.current, path, strokeColor: COLORS.brand, strokeWeight: 3 }));
    // While editing, only reframe when the chosen point leaves the view.
    const key = JSON.stringify(onPick ? [] : [path, circle]);
    const hidden = map.current.getBounds?.() && path[0] && !map.current.getBounds().contains(path[0]);
    if (!bounds.isEmpty() && (framed.current !== key || hidden)) {
      framed.current = key;
      map.current.fitBounds(bounds, 32);
    }
  }, [circle, spots, line, onPick]);

  return <div ref={holder} className={className} />;
}

function LeafletSurface({ circle, spots = [], line, onPick, className }: Props) {
  const holder = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layer = useRef<L.LayerGroup | null>(null);
  const framed = useRef("");
  const pick = useRef(onPick);
  pick.current = onPick;

  useEffect(() => {
    const instance = L.map(holder.current!).setView(INDIA, 4);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap contributors" }).addTo(instance);
    instance.on("click", (e) => pick.current?.(e.latlng.lat, e.latlng.lng));
    map.current = instance;
    layer.current = L.layerGroup().addTo(instance);
    return () => { instance.remove(); map.current = layer.current = null; };
  }, []);

  useEffect(() => {
    if (!map.current || !layer.current) return;
    layer.current.clearLayers();
    const points = spots.map((s) => L.latLng(s.latitude, s.longitude));
    const bounds = L.latLngBounds(points);
    if (circle) {
      const centre = L.latLng(circle.latitude, circle.longitude);
      L.circle(centre, { radius: circle.radius, color: COLORS.brand, fillOpacity: 0.1, dashArray: circle.dashed ? "6 6" : undefined, interactive: false }).addTo(layer.current);
      bounds.extend(centre.toBounds(circle.radius * 2));
    }
    if (line && points.length > 1) L.polyline(points, { color: COLORS.brand, weight: 3 }).addTo(layer.current);
    spots.forEach((spot, i) => {
      const tooltip = document.createElement("span");
      tooltip.textContent = spot.label; // names are user data: never pass them as HTML
      if (onPick && i === 0) {
        const marker = L.marker(points[i], { draggable: true, title: spot.label,
          icon: L.divIcon({ className: "", iconSize: [22, 22], iconAnchor: [11, 11], html: '<span style="display:block;width:22px;height:22px;border-radius:50%;background:#2456e6;border:4px solid #fff;box-shadow:0 2px 8px rgb(0 0 0 / .4)"></span>' }) });
        marker.on("dragend", () => { const p = marker.getLatLng(); pick.current?.(p.lat, p.lng); });
        marker.addTo(layer.current!);
      } else {
        L.circleMarker(points[i], { radius: 7, color: "#fff", weight: 2, fillOpacity: 1, fillColor: COLORS[spot.tone ?? "brand"] }).bindTooltip(tooltip).addTo(layer.current!);
      }
    });
    const key = JSON.stringify(onPick ? [] : [spots, circle]);
    const hidden = points[0] && framed.current !== "" && !map.current.getBounds().contains(points[0]);
    if (bounds.isValid() && (framed.current !== key || hidden)) {
      framed.current = key;
      map.current.fitBounds(bounds.pad(0.1), { maxZoom: 17 });
    }
  }, [circle, spots, line, onPick]);

  return <div ref={holder} className={className} />;
}

export function MapView({ className = "h-80", ...props }: Props) {
  const [google, setGoogle] = useState<boolean | null>(null);
  useEffect(() => {
    let alive = true;
    const off = onMapsRejected(() => setGoogle(false));
    void loadGoogleMaps().then((ok) => alive && setGoogle(ok));
    return () => { alive = false; off(); };
  }, []);
  const size = `w-full overflow-hidden rounded-2xl ${className}`;
  return (
    <div role="region" aria-label="Map">
      {google === null ? <div className={`${size} animate-pulse bg-slate-100`} /> : google ? <GoogleSurface {...props} className={size} /> : <LeafletSurface {...props} className={size} />}
    </div>
  );
}
