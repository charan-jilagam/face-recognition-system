/* Phone and desktop alerts: a service worker plus a push subscription for this browser. */
import { api, get } from "./api";

export const pushSupported = () =>
  "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && window.isSecureContext;

const current = async () => (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription() ?? null;

const keyBytes = (key: string) =>
  Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (key.length % 4)) % 4)), (c) => c.charCodeAt(0));

export async function enablePush(): Promise<void> {
  if ((await Notification.requestPermission()) !== "granted") throw new Error("Notifications are blocked for this site in your browser settings.");
  await navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`);
  const registration = await navigator.serviceWorker.ready;
  const { key } = await get<{ key: string }>("/notifications/push-key");
  const subscription = (await registration.pushManager.getSubscription())
    ?? (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) }));
  await api.post("/notifications/subscribe", subscription.toJSON());
}

/** True when this browser already receives alerts; also hands it to whoever is signed in now. */
export async function syncPush(): Promise<boolean> {
  if (!pushSupported() || Notification.permission !== "granted") return false;
  const subscription = await current();
  if (!subscription) return false;
  await api.post("/notifications/subscribe", subscription.toJSON());
  return true;
}

/** Called before signing out, so a shared device stops showing the previous person's alerts. */
export async function disablePush(): Promise<void> {
  if (!pushSupported()) return;
  const subscription = await current();
  if (!subscription) return;
  await api.post("/notifications/unsubscribe", { endpoint: subscription.endpoint }).catch(() => {});
  await subscription.unsubscribe();
}
