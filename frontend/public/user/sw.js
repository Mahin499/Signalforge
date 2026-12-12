const offline = new Response(
  '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AquaVision</title><main style="font:18px system-ui;padding:2rem"><h1>AquaVision</h1><p>The station is offline. Connect to the station network and reopen the app.</p><p lang="ml">സ്റ്റേഷനുമായി ബന്ധമില്ല. നെറ്റ്‌വർക്കിൽ ചേർന്ന ശേഷം വീണ്ടും തുറക്കുക.</p><a href="/user/">Reconnect · വീണ്ടും ബന്ധിപ്പിക്കുക</a></main></html>',
  { headers: { "Content-Type": "text/html; charset=utf-8" } },
);
self.addEventListener("install", (event) =>
  event.waitUntil(self.skipWaiting()),
);
self.addEventListener("activate", (event) =>
  event.waitUntil(self.clients.claim()),
);
self.addEventListener("fetch", (event) => {
  if (
    event.request.mode === "navigate" &&
    new URL(event.request.url).pathname.startsWith("/user/")
  ) {
    event.respondWith(fetch(event.request).catch(() => offline.clone()));
  }
});
self.addEventListener("push", (event) => {
  if (!event.data) return;
  const note = event.data.json();
  const { id } = note;
  event.waitUntil(
    (async () => {
      const cache = await caches.open("av-phone-binding");
      const saved = await cache.match("/user/binding");
      if (!saved || (await saved.text()) !== note.binding) return;
      await self.registration.showNotification(note.title, {
        body: note.message,
        tag: "av-" + id,
        icon: "/user/icon-192.png",
      });
      // A phone outside the station network can display the encrypted payload.
      // Without its acknowledgement the server retains the provider's "Sent" status.
      await fetch("/api/user/notifications/" + id + "/push-received", {
        method: "POST",
      }).catch(() => {});
    })(),
  );
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true,
      });
      const phone = windows.find((w) =>
        new URL(w.url).pathname.startsWith("/user/"),
      );
      if (phone) return phone.focus();
      return self.clients.openWindow("/user/");
    })(),
  );
});
