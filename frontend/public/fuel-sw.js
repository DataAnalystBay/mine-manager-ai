/*
 * Mine Manager AI — offline app shell (Fuel phone screens, Phase 5).
 *
 * Lets the app open with no signal after it has been opened once:
 *   - on install: the page and the files it names are stored
 *   - files the page loaded before this worker took over: sent by the page
 *   - page loads: network first, the last cached page when offline
 *   - built files under /assets/: cache first (their names change per build)
 *   - API calls and other origins: never cached
 * Fills saved offline live in the app's own queue, not here.
 */

const VERSION = "v1";
const SHELL = `mma-shell-${VERSION}`;
const ASSETS = `mma-assets-${VERSION}`;
const MAX_ASSETS = 80;

async function storeAssets(urls) {
  const cache = await caches.open(ASSETS);
  await Promise.all(urls.map((url) => cache.add(url).catch(() => undefined)));
  await trim(ASSETS, MAX_ASSETS);
}

async function storeShell() {
  const response = await fetch("/index.html", { cache: "no-cache" });
  if (!response.ok) return;
  const html = await response.clone().text();
  await (await caches.open(SHELL)).put("/index.html", response);
  await storeAssets([...new Set([...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((match) => match[1]))]);
}

self.addEventListener("install", (event) => {
  event.waitUntil(storeShell().catch(() => undefined).then(() => self.skipWaiting()));
});

// The page lists what it already loaded, which this worker never saw.
self.addEventListener("message", (event) => {
  if (event.data?.type !== "cache-assets" || !Array.isArray(event.data.urls)) return;
  const urls = event.data.urls.filter((url) => {
    try {
      const parsed = new URL(url, self.location.origin);
      return parsed.origin === self.location.origin && parsed.pathname.startsWith("/assets/");
    } catch {
      return false;
    }
  });
  event.waitUntil(storeAssets(urls));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key.startsWith("mma-") && key !== SHELL && key !== ASSETS).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

async function trim(cacheName, max) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  for (const request of keys.slice(0, Math.max(0, keys.length - max))) {
    await cache.delete(request);
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return; // the API lives elsewhere: never cached

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(SHELL).then((cache) => cache.put("/index.html", copy));
          }
          return response;
        })
        .catch(() => caches.open(SHELL).then((cache) => cache.match("/index.html", { ignoreVary: true })).then((cached) => cached || Response.error()))
    );
    return;
  }

  if (url.pathname.startsWith("/assets/")) {
    event.respondWith(
      caches.open(ASSETS).then((cache) =>
        // Names are unique per build, so request headers need not match.
        cache.match(request, { ignoreVary: true }).then(
          (cached) =>
            cached ||
            fetch(request).then((response) => {
              // A file gone after a deploy can come back as index.html:
              // never store a page as a built file.
              const isPage = (response.headers.get("content-type") || "").includes("text/html");
              if (response.ok && !isPage) {
                cache.put(request, response.clone());
                trim(ASSETS, MAX_ASSETS);
              }
              return response;
            })
        )
      )
    );
  }
});
