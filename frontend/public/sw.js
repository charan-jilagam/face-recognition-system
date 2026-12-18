/* Shows alerts while the app is closed. It deliberately caches nothing. */
self.addEventListener("push", (event) => {
  let message = {};
  try { message = event.data.json(); } catch { /* a push with no readable body */ }
  event.waitUntil(self.registration.showNotification(message.title || "CampusPresence", {
    body: message.body || "", icon: "icon-192.png", data: { url: message.url || "/" },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL("." + (event.notification.data?.url || "/"), self.registration.scope).href;
  event.waitUntil(clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (open) => {
    const window = open[0];
    if (!window) return clients.openWindow(url);
    await window.focus();
    return window.navigate(url).catch(() => clients.openWindow(url));
  }));
});
