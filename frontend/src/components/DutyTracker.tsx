import { MapPin, Radio } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { toast } from "sonner";
import { api, errorMessage, get } from "@/lib/api";
import type { Tracking } from "@/lib/types";
import { Button } from "./ui";

export const TRACKING_EVENT = "attendance-changed";
const EVERY_MS = 2 * 60 * 1000;

/**
 * Faculty and staff only: between check-in and check-out, sends a position every
 * two minutes while this page is open. Nothing is sent without consent.
 */
export function DutyTracker() {
  const [state, setState] = useState<Tracking | null>(null);
  const [problem, setProblem] = useState("");
  const { pathname } = useLocation();

  const refresh = useCallback(() => {
    get<{ tracking?: Tracking }>("/attendance/today").then((d) => setState(d.tracking ?? null)).catch(() => {});
  }, []);
  useEffect(refresh, [refresh, pathname]);
  useEffect(() => {
    window.addEventListener(TRACKING_EVENT, refresh);
    return () => window.removeEventListener(TRACKING_EVENT, refresh);
  }, [refresh]);

  const sharing = Boolean(state?.active && state.consented);
  useEffect(() => {
    if (!sharing) return;
    const send = () => navigator.geolocation?.getCurrentPosition(
      ({ coords }) => {
        // A very rough network estimate would draw a false trip away from campus.
        if (coords.accuracy > 500) return setProblem("Waiting for a more precise position.");
        setProblem("");
        api.post("/attendance/ping", { latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy })
          .catch(() => refresh());
      },
      () => setProblem("Location is blocked, so nothing is being shared."),
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 30000 },
    );
    send();
    const timer = setInterval(send, EVERY_MS);
    const visible = () => document.visibilityState === "visible" && send();
    document.addEventListener("visibilitychange", visible);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", visible); };
  }, [sharing, refresh]);

  const consent = async (value: boolean) => {
    try {
      await api.post("/attendance/location-consent", { consent: value });
      refresh();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  if (!state?.active) return null;
  return (
    <div className="panel no-print mb-4 flex flex-wrap items-center gap-3 rounded-2xl p-3 text-sm" role="status">
      {sharing ? <Radio className="h-5 w-5 shrink-0 text-emerald-600" /> : <MapPin className="h-5 w-5 shrink-0 text-brand-600" />}
      <p className="min-w-0 flex-1 basis-52">
        <b className="text-navy">{sharing ? "Sharing your location while on duty" : "Share your location while on duty?"}</b>
        <span className="block text-slate-500">{problem || (sharing ? "Stops when you check out. Keep this app open." : "The administrator sees it until you check out.")}</span>
      </p>
      <Button size="sm" variant={sharing ? "outline" : "primary"} onClick={() => consent(!sharing)}>{sharing ? "Stop sharing" : "Allow"}</Button>
    </div>
  );
}
