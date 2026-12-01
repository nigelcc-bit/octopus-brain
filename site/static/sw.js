// Octopus Brain service worker.
// - App shell (CSS, JS, icons, manifest): cache-first, versioned.
// - Everything else (HTML, chart PNGs, /api/*.json): network-first. A cached copy
//   is used offline only if it is less than one day old, so data is never served
//   more than 24 hours stale.
const SHELL = "ob-shell-v1";
const DATA = "ob-data-v1";
const MAX_AGE_MS = 24 * 60 * 60 * 1000;
const SHELL_FILES = ["style.css", "app.js", "icon.svg", "icon-192.png", "icon-512.png", "manifest.webmanifest"];

self.addEventListener("install", (ev) => {
  ev.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== DATA).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function isShell(url) {
  return SHELL_FILES.some((f) => url.pathname.endsWith("/" + f));
}

async function networkFirst(req) {
  const cache = await caches.open(DATA);
  try {
    const res = await fetch(req);
    if (res.ok) {
      const headers = new Headers(res.headers);
      headers.set("sw-fetched-at", String(Date.now()));
      const body = await res.clone().blob();
      await cache.put(req, new Response(body, { status: res.status, headers }));
    }
    return res;
  } catch (err) {
    const hit = await cache.match(req);
    if (hit && Date.now() - Number(hit.headers.get("sw-fetched-at") || 0) < MAX_AGE_MS) return hit;
    if (hit) await cache.delete(req);
    throw err;
  }
}

self.addEventListener("fetch", (ev) => {
  const url = new URL(ev.request.url);
  if (ev.request.method !== "GET" || url.origin !== location.origin) return;
  if (isShell(url)) {
    ev.respondWith(caches.match(ev.request).then((hit) => hit || fetch(ev.request)));
  } else {
    ev.respondWith(networkFirst(ev.request));
  }
});
