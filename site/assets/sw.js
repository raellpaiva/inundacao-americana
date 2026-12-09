/* Service worker do Mapa de Risco de Inundação — Americana-SP.
   Cache-first para o app shell; cache de execução para tiles do
   OpenStreetMap e Google Fonts; fallback offline para o index.html. */
'use strict';

var VERSION = 'inundacao-americana-v3';
var TILE_CACHE = 'inundacao-americana-tiles-v1';
var FONT_CACHE = 'inundacao-americana-fonts-v1';
var MAX_TILES = 120;
var MAX_FONTS = 30;

var APP_SHELL = [
  '/',
 '/index.html',
  '/assets/app.js',
  '/assets/style.css',
  '/assets/data.js',
  '/assets/manifest.json',
  '/assets/logo-prefeitura.png',
  '/assets/icons/icon-192.png',
  '/assets/icons/icon-512.png'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(VERSION)
      .then(function (cache) { return cache.addAll(APP_SHELL); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) {
        return k !== VERSION && k !== TILE_CACHE && k !== FONT_CACHE;
      }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

function trimCache(cacheName, maxEntries) {
  return caches.open(cacheName).then(function (cache) {
    return cache.keys().then(function (keys) {
      if (keys.length <= maxEntries) { return; }
      return cache.delete(keys[0]).then(function () { return trimCache(cacheName, maxEntries); });
    });
  });
}

function cacheFirst(request, cacheName) {
  return caches.match(request).then(function (cached) {
    if (cached) { return cached; }
    return fetch(request).then(function (resp) {
      if (resp && (resp.status === 200 || resp.type === 'opaque')) {
        var copy = resp.clone();
        caches.open(cacheName).then(function (cache) { cache.put(request, copy); });
      }
      return resp;
    });
  });
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') { return; }
  var url = new URL(req.url);

  // Navegação: cache-first no app shell; offline volta para o index.html.
  if (req.mode === 'navigate') {
    event.respondWith(
      caches.match('/index.html').then(function (cached) {
        if (cached) { return cached; }
        return fetch(req).then(function (resp) { return resp; })
          .catch(function () { return caches.match('/index.html'); });
      })
    );
    return;
  }

  // App shell (mesma origem): cache-first.
  if (url.origin === self.location.origin) {
    event.respondWith(
      cacheFirst(req, VERSION).catch(function () { return caches.match('/index.html'); })
    );
    return;
  }

  // Tiles do OpenStreetMap: cache de execução com limite.
  if (url.hostname === 'tile.openstreetmap.org') {
    event.respondWith(
      cacheFirst(req, TILE_CACHE).then(function (resp) {
        trimCache(TILE_CACHE, MAX_TILES);
        return resp;
      }).catch(function () { return fetch(req); })
    );
    return;
  }

  // Google Fonts (CSS e arquivos): cache de execução com limite.
  if (url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com') {
    event.respondWith(
      cacheFirst(req, FONT_CACHE).then(function (resp) {
        trimCache(FONT_CACHE, MAX_FONTS);
        return resp;
      }).catch(function () { return fetch(req); })
    );
    return;
  }
});
