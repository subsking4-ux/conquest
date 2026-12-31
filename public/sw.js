// Keeps Conquest playable with no signal, and makes it launch like an app
// from the home screen.
//
// A service worker sits in front of every request this site makes and is
// remembered by the browser long after the tab is closed, so a careless one
// can serve a stale game to someone who has already loaded the new one, or
// keep serving a broken page that no refresh will shift. Two rules avoid
// that: the page itself is always fetched from the network first, so a
// deploy is picked up the moment there is signal; and the cache is named
// after a version that changes with every release, so the old one is deleted
// outright rather than half-used.
//
// BUMP THIS on any release that changes a cached file.
const VERSION = 'conquest-37e064a20d46';

// Everything needed to play a match alone. three.js is the heavy one, and it
// is what makes the difference between a working game and a blank screen on
// the underground.
const CORE = [
  '/',
  '/vendor/three.min.js',
  '/vendor/fonts/dm-mono-400.woff2',
  '/vendor/fonts/dm-mono-500.woff2',
  // The four faces the start page is set in. Files rather than a CDN link,
  // for the reason everything else here is a file: the game has to work in
  // aeroplane mode, and tests/offline fails on any outside fetch.
  // Keep apostrophes out of this block. The list is harvested by matching
  // single quotes, so one inside a comment reads as the start of a path
  // and the stamper goes looking for a file that was never named.
  '/vendor/fonts/press-start-2p.woff2',
  '/vendor/fonts/silkscreen.woff2',
  '/vendor/fonts/eb-garamond.woff2',
  '/vendor/fonts/eb-garamond-italic.woff2',
  '/manifest.webmanifest',
  '/icon-192.png',
  '/icon-512.png',
  '/apple-touch-icon.png'
];

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(VERSION);
    // One miss must not sink the whole install, or a single renamed file
    // leaves the site with no worker at all.
    await Promise.all(CORE.map(url =>
      cache.add(new Request(url, { cache: 'reload' })).catch(() => {})));
    self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name !== VERSION) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;   // not ours to answer
  if (url.pathname.startsWith('/room/')) return;     // the room is live or nothing
  // Never the account. /api/me is a GET, and a cached one would answer with
  // whoever was signed in last -- including after they signed out. Account
  // traffic is between the page and the keep, with nothing in between.
  if (url.pathname.startsWith('/api/')) return;

  // The page: network first. Someone with signal always gets the current
  // game; someone without gets the last one that loaded.
  if (request.mode === 'navigate') {
    event.respondWith((async () => {
      try {
        const fresh = await fetch(request);
        (await caches.open(VERSION)).put('/', fresh.clone());
        return fresh;
      } catch (err) {
        return (await caches.match('/')) || Response.error();
      }
    })());
    return;
  }

  // Everything else: serve from the cache if it is there, and refill it in
  // the background so the next load is current.
  event.respondWith((async () => {
    const hit = await caches.match(request);
    const live = fetch(request).then(async res => {
      if (res && res.ok) (await caches.open(VERSION)).put(request, res.clone());
      return res;
    }).catch(() => null);
    return hit || (await live) || Response.error();
  })());
});
