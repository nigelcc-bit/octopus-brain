// Registers the service worker (app shell only). No data logic lives here:
// pages are pre-rendered and bots read /api/*.json directly.
if ("serviceWorker" in navigator) {
  const s = document.querySelector('link[rel="manifest"]');
  const base = s ? new URL(".", s.href) : new URL("./", location.href);
  navigator.serviceWorker.register(new URL("sw.js", base), { scope: base.pathname }).catch(() => {});
}
