/* Loads Google Maps when the server has a key; callers fall back to OpenStreetMap otherwise. */
import { get } from "./api";

declare global {
  interface Window { google?: any; __mapsReady?: () => void; gm_authFailure?: () => void }
}

let loading: Promise<boolean> | null = null;
let rejected = false;
const failures = new Set<() => void>();

/** Runs `listener` if Google rejects the key after the script has loaded. */
export function onMapsRejected(listener: () => void) {
  failures.add(listener);
  return () => void failures.delete(listener);
}

export function loadGoogleMaps(): Promise<boolean> {
  if (rejected) return Promise.resolve(false);
  loading ??= get<{ google_maps_api_key: string }>("/config").then(({ google_maps_api_key: key }) => {
    if (!key) return false;
    return new Promise<boolean>((resolve) => {
      window.__mapsReady = () => resolve(true);
      window.gm_authFailure = () => {
        rejected = true;
        resolve(false);
        failures.forEach((listener) => listener());
      };
      const script = document.createElement("script");
      script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&loading=async&callback=__mapsReady`;
      script.async = true;
      script.onerror = () => resolve(false);
      document.head.append(script);
    });
  }).catch(() => { loading = null; return false; });
  return loading;
}
