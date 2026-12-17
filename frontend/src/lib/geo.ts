import { useCallback, useEffect, useRef, useState } from "react";

export interface Fix { latitude: number; longitude: number; accuracy: number; at: number }

const GEO_ERRORS: Record<number, string> = {
  1: "Location permission denied. Allow location access for this site.",
  2: "Your position is unavailable. Turn on location services.",
  3: "Finding your location is taking too long. Move near a window.",
};

/** A reading this close needs no further waiting. */
const GOOD_M = 25;
const SETTLE_MS = 12000;

/**
 * Watches GPS and keeps the most accurate recent fix. The first reading is often
 * a rough network estimate, so `settled` waits for a good one or a few seconds.
 */
export function useLocationFix() {
  const [fix, setFix] = useState<Fix | null>(null);
  const [error, setError] = useState("");
  const watch = useRef<number | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [waited, setWaited] = useState(false);

  const stop = useCallback(() => {
    if (watch.current !== null) navigator.geolocation?.clearWatch(watch.current);
    watch.current = null;
    if (timer.current !== null) clearTimeout(timer.current);
    timer.current = null;
  }, []);

  const start = useCallback(() => {
    stop();
    setError("");
    setFix(null);
    setWaited(false);
    if (!navigator.geolocation) return setError("This browser cannot report a location.");
    watch.current = navigator.geolocation.watchPosition(
      ({ coords }) => {
        const next = { latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy, at: Date.now() };
        setError("");
        timer.current ??= setTimeout(() => setWaited(true), SETTLE_MS);
        setFix((best) => (!best || next.accuracy <= best.accuracy || next.at - best.at > 15000 ? next : best));
      },
      (e) => setError(GEO_ERRORS[e.code] ?? "Location could not be read."),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 },
    );
  }, [stop]);

  useEffect(() => stop, [stop]);

  const settled = Boolean(fix && (fix.accuracy <= GOOD_M || waited));
  return { fix, settled, error, start, stop };
}
