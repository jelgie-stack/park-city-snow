/* Park City Pow: keeps the page and the last forecast on the device,
   so the app still opens with no signal (e.g. on the mountain).
   - Page and data.json: network first, saved copy when offline.
   - Icons and manifest: saved copy first (they rarely change).
   Bump VERSION when a static file or this list changes. */
var VERSION = 'pcsnow-v5';
var STATIC = [
  './',
  'index.html',
  'manifest.webmanifest',
  'icons/icon.svg',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'icons/icon-maskable-512.png',
  'icons/apple-touch-icon.png',
  'icons/favicon-32.png',
  'fonts/barlow-400.woff2',
  'fonts/barlow-600.woff2',
  'fonts/barlow-700.woff2',
  'fonts/barlow-condensed-700.woff2',
  'fonts/barlow-condensed-800.woff2'
];

self.addEventListener('install', function (e) {
  e.waitUntil(
    caches.open(VERSION)
      .then(function (c) { return c.addAll(STATIC.map(function (u) { return new Request(u, { cache: 'reload' }); })).then(function () { return c.add('data.json').catch(function () {}); }); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (e) {
  e.waitUntil(
    caches.keys()
      .then(function (keys) { return Promise.all(keys.filter(function (k) { return k !== VERSION; }).map(function (k) { return caches.delete(k); })); })
      .then(function () { return self.clients.claim(); })
  );
});

function networkFirst(req, key, markCached) {
  // no-cache: check with the server, or an update can stay hidden for the 10 minutes browsers may reuse a page
  return fetch(req, { cache: 'no-cache' }).then(function (res) {
    if (res && res.ok) {
      var copy = res.clone();
      caches.open(VERSION).then(function (c) { c.put(key, copy); });
    }
    return res;
  }).catch(function () {
    return caches.match(key).then(function (hit) {
      if (!hit) throw new Error('offline and not saved');
      if (!markCached) return hit;
      // Tell the page this is the saved copy so it can say so.
      return hit.blob().then(function (body) {
        var h = new Headers(hit.headers); h.set('X-From-Cache', '1');
        return new Response(body, { status: 200, headers: h });
      });
    });
  });
}

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Pages in their own folder (el-nino/) keep their own saved copies, or they would replace the home page's.
  var inside = url.pathname.slice(new URL(self.registration.scope).pathname.length);
  if (inside.indexOf('/') > 0 && (req.mode === 'navigate' || url.pathname.endsWith('/data.json'))) {
    e.respondWith(networkFirst(req, url.origin + url.pathname, false));
    return;
  }
  if (req.mode === 'navigate') {
    e.respondWith(networkFirst(req, 'index.html', false));
    return;
  }
  if (url.pathname.endsWith('/data.json')) {
    e.respondWith(networkFirst(req, 'data.json', true));
    return;
  }
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(function (hit) { return hit || fetch(req); }));
});
