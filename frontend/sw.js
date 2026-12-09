"use strict";
/* Offline shell. Served from /sw.js (scope "/").

   What it does, and nothing more:
   - keeps a copy of the app shell (the two pages, their scripts and styles) so the app opens with no signal;
   - keeps the last answer of the read-only result endpoints (plan, At my stop rows, findings, operator tables), so the
     last results you looked at can be shown again offline;
   - always asks the network first. A saved answer is used only when the network fails, or is very slow and a saved answer exists, and it is then
     stamped (X-Served-Offline, X-Saved-At) so the screens can say "Offline - showing saved results" and how old it is.
   It never saves rider reports (POST is not touched), nor "stops near me" (that URL carries your position), and it does
   not keep map tiles. Open any page with ?nosw=1 to switch it off and clear what it saved. */

const VERSION = "v1";
const SHELL = "crowd-shell-" + VERSION;
const RESULTS = "crowd-results-" + VERSION;
const RESULT_MAX = 60;           // newest saved answers kept
const NETWORK_WAIT_MS = 8000;    // a saved copy replaces a network answer that takes longer than this
const SHELL_FILES = [
  "/", "/operator",
  "/static/config.js", "/static/data.js", "/static/common.js", "/static/app.js", "/static/stop.js",
  "/static/operator.js", "/static/app.css", "/static/stop.css", "/static/operator.css",
];
// read-only endpoints whose last answer may be kept; "/v1/stops/near" is left out on purpose (it carries a position)
const API_KEEP = [/^\/v1\/plan$/, /^\/v1\/stops\/search$/, /^\/v1\/stops\/[^/]+\/next$/, /^\/v1\/findings(\/cells)?$/,
  /^\/v1\/operator\/trips$/, /^\/v1\/corridors$/, /^\/v1\/crowding(\/stretch)?$/, /^\/v1\/health$/];

// "shell" | "api" | null for a same-origin GET path
function classify(pathname) {
  if (pathname === "/" || pathname === "/operator" || pathname.startsWith("/static/")) return "shell";
  if (API_KEEP.some((re) => re.test(pathname))) return "api";
  return null;
}

// pages are saved under their bare path, so /?from=A&to=B#/plan finds the saved "/"
function cacheKey(url, kind) {
  return kind === "shell" ? url.origin + url.pathname : url.origin + url.pathname + url.search;
}

async function stamped(res, extra) {
  const headers = new Headers(res.headers);
  for (const [k, v] of Object.entries(extra)) headers.set(k, v);
  return new Response(await res.blob(), { status: res.status, statusText: res.statusText, headers });
}

async function trim(cache) {
  const keys = await cache.keys();
  for (const k of keys.slice(0, Math.max(0, keys.length - RESULT_MAX))) await cache.delete(k);
}

async function networkFirst(request, kind) {
  const url = new URL(request.url);
  const key = cacheKey(url, kind);
  const cache = await caches.open(kind === "api" ? RESULTS : SHELL);
  const saved = await cache.match(key).catch(() => undefined);
  // The timer only races the network when there is a saved copy to fall back on. With none, a slow answer (a waking
  // server, slow mobile data, a big file) is waited for instead of being turned into an error.
  const ctl = saved && typeof AbortController === "function" ? new AbortController() : null;
  const timer = ctl ? setTimeout(() => ctl.abort(), NETWORK_WAIT_MS) : null;
  try {
    const res = await fetch(request, ctl ? { signal: ctl.signal } : undefined);
    if (timer) clearTimeout(timer);
    if (res && res.ok && res.status === 200) {
      // saving is best effort: a full disk or private mode must never fail a request that succeeded
      try {
        const copy = await stamped(res.clone(), { "X-Saved-At": String(Date.now()) });
        await cache.put(key, copy);
        if (kind === "api") await trim(cache);
      } catch (e) { /* not saved */ }
    }
    return res;
  } catch (err) {
    if (timer) clearTimeout(timer);
    if (!saved) throw err;
    return kind === "api" ? stamped(saved, { "X-Served-Offline": "1" }) : saved;
  }
}

if (typeof self !== "undefined" && typeof self.addEventListener === "function" && typeof window === "undefined") {
  self.addEventListener("install", (event) => {
    event.waitUntil((async () => {
      const cache = await caches.open(SHELL);
      await Promise.allSettled(SHELL_FILES.map((f) => cache.add(f)));
      await self.skipWaiting();
    })());
  });

  self.addEventListener("activate", (event) => {
    event.waitUntil((async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith("crowd-") && name !== SHELL && name !== RESULTS) await caches.delete(name);
      }
      await self.clients.claim();
    })());
  });

  self.addEventListener("fetch", (event) => {
    const req = event.request;
    if (req.method !== "GET") return;
    const url = new URL(req.url);
    if (url.origin !== self.location.origin) return;
    const kind = classify(url.pathname);
    if (!kind) return;
    event.respondWith(networkFirst(req, kind));
  });
}

if (typeof module !== "undefined" && module.exports) module.exports = { classify, cacheKey, networkFirst, API_KEEP, RESULT_MAX, VERSION };
