/* FreeShape's service worker.
   1. The two headers the page needs (its Python waits for your clicks through shared memory, which browsers only
      allow when the page says it's isolated): hosts that can't send them, GitHub Pages among them, get them from
      here. Every file of this site that passes through is given them.
   2. A copy of the site's own files, so FreeShape still starts without a connection (the big downloads — Python,
      OpenCascade — are kept by worker.js). Newest first: the network when there is one, the copy when not. */
"use strict";
const CACHE = "freeshape-site";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

function isolated(resp) {
  if (!resp || resp.status === 0 || resp.type === "opaque" || resp.type === "opaqueredirect") return resp;
  const h = new Headers(resp.headers);
  h.set("Cross-Origin-Opener-Policy", "same-origin");
  h.set("Cross-Origin-Embedder-Policy", "credentialless");
  return new Response(resp.body, { status: resp.status, statusText: resp.statusText, headers: h });
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;            // other sites: as the browser does
  if (req.cache === "only-if-cached" && req.mode !== "same-origin") return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const resp = await fetch(req);
      if (resp.ok && resp.type === "basic") cache.put(req, resp.clone()).catch(() => {});
      return isolated(resp);
    } catch (err) {
      const hit = await cache.match(req, { ignoreSearch: true });
      if (hit) return isolated(hit);
      throw err;
    }
  })());
});
