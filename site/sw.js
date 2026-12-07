// Service worker: najpierw sieć, a gdy jej nie ma – ostatnia zapisana wersja.
const CACHE = "pociagi-konin-v10";
const PLIKI = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png",
  "icon-maskable-512.png", "apple-touch-icon.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(PLIKI)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((klucze) => Promise.all(klucze.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  // status.json zapisujemy pod jednym kluczem, bez parametru ?t=
  const url = new URL(req.url);
  const klucz = url.pathname.endsWith("/status.json") ? url.origin + url.pathname : req;
  e.respondWith(
    fetch(req, { cache: "no-store" })
      .then((odp) => {
        if (odp.ok) {
          const kopia = odp.clone();
          caches.open(CACHE).then((c) => c.put(klucz, kopia));
        }
        return odp;
      })
      .catch(() => caches.match(klucz, { ignoreSearch: true }))
  );
});
