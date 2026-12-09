/* Service worker do Mapa de Risco de Inundação — Americana-SP.
   App shell local (Leaflet e fontes hospedados no próprio site, sem CDN).
   Estratégia: stale-while-revalidate para app.js e data.js (responde o
   cache e atualiza em segundo plano, para ninguém ficar com dados
   velhos) e para o restante do app shell; navegação tenta a rede e
   cai para o index.html em cache quando offline. Tiles do
   OpenStreetMap ficam em cache de execução com limite.
   A VERSION é gerada por site-build/build_sw_version.py (hash do
   conteúdo do app shell) — rode o script antes de cada deploy. */
'use strict';

var VERSION = 'inundacao-americana-3cad60ef07f1';
var TILE_CACHE = 'inundacao-americana-tiles-v1';
var MAX_TILES = 120;

var APP_SHELL = [
  '/',
  '/index.html',
  '/assets/app.js',
  '/assets/style.css',
  '/assets/data.js',
  '/assets/manifest.json',
  '/assets/logo-prefeitura.png',
  '/assets/foto-capa.jpg',
  '/assets/icons/icon-192.png',
  '/assets/icons/icon-512.png',
  '/assets/icons/icon-512-maskable.png',
  '/assets/vendor/leaflet.js',
  '/assets/vendor/leaflet.css',
  '/assets/fonts/ibm-plex-sans-400.woff2',
  '/assets/fonts/ibm-plex-sans-500.woff2',
  '/assets/fonts/ibm-plex-sans-600.woff2',
  '/assets/fonts/ibm-plex-sans-700.woff2'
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
        return k !== VERSION && k !== TILE_CACHE;
      }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

// O app pede para ativar o service worker novo quando o usuário toca
// em "Atualizar" no aviso de nova versão.
self.addEventListener('message', function (event) {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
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

// Responde o cache (se houver) e busca a rede em segundo plano para
// atualizar o cache; sem cache, espera a rede.
function staleWhileRevalidate(request, cacheName) {
  return caches.open(cacheName).then(function (cache) {
    return cache.match(request).then(function (cached) {
      var network = fetch(request).then(function (resp) {
        if (resp && resp.status === 200) {
          cache.put(request, resp.clone());
        }
        return resp;
      }).catch(function () { return cached; });
      return cached || network;
    });
  });
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') { return; }
  var url = new URL(req.url);

  // Navegação: tenta a rede; offline, volta para o index.html em cache.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).then(function (resp) {
        if (resp && resp.status === 200) {
          var copy = resp.clone();
          caches.open(VERSION).then(function (cache) { cache.put('/index.html', copy); });
        }
        return resp;
      }).catch(function () { return caches.match('/index.html'); })
    );
    return;
  }

  // App shell (mesma origem): stale-while-revalidate — nunca serve
  // dados velhos por mais de uma visita.
  if (url.origin === self.location.origin) {
    event.respondWith(
      staleWhileRevalidate(req, VERSION).catch(function () { return caches.match('/index.html'); })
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
});
