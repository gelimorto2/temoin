// Témoin: keeps the app's own files on the phone so it still opens (and can record) with no network or a dead server.
// Network first, so a deploy is picked up at once; the copy is only used when the network or the server fails.
// Never caches /api, videos or originals.
const CACHE = "temoin-shell-v75";
const SHELL = ["./", "tg.js", "app.js", "style.css", "vendor/leaflet/leaflet.css", "vendor/leaflet/leaflet.js",
  "vendor/markercluster/MarkerCluster.css", "vendor/markercluster/leaflet.markercluster.js", "vendor/leaflet-heat.js", "vendor/qrcode.js",
  "fonts/barlow-condensed-600.woff2", "fonts/barlow-condensed-700.woff2", "icons/favicon.svg", "icons/icon-192.png"];
const PATHS = new Set(SHELL.map(p => new URL(p, self.registration.scope).pathname));

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => Promise.all(SHELL.map(p => c.add(new Request(p, {cache: "reload"})).catch(() => {})))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || !PATHS.has(u.pathname)) return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const saved = () => cache.match(u.pathname, {ignoreSearch: true});
    const net = fetch(e.request).then(r => { if (r.ok) cache.put(u.pathname, r.clone()); return r; });
    try {
      const r = await Promise.race([net, new Promise((ok, ko) => setTimeout(() => ko(new Error("slow")), 5000))]);
      return r.status >= 500 ? (await saved()) || r : r;
    } catch {
      return (await saved()) || net;
    }
  })());
});
