/* Service worker : l'appli et ses données marchent sans réseau.
   - fichiers de l'appli : réseau d'abord (4 s max), sinon cache ; librairies CDN : cache puis mise à jour
   - tuiles de carte : cache d'abord (zones enregistrées + tuiles déjà vues)
   - Supabase : toujours réseau (la synchro gère le hors-ligne elle-même) */
const APP = 'app-v5';
const SHELL = [
  './', 'index.html', 'config.js', 'sync.js', 'offline.js', 'prep.js', 'manifest.webmanifest',
  'data/index.js', 'data/FR-34.js', 'icons/icon-192.png',
  'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css',
  'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js',
  'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.49.4/dist/umd/supabase.min.js',
];
const TILE_HOSTS = ['data.geopf.fr', 'tile.opentopomap.org', 'tile.openstreetmap.org'];
const RECENT_MAX = 3000;

self.addEventListener('install', e => {
  e.waitUntil(caches.open(APP).then(c => Promise.allSettled(SHELL.map(u => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('app-') && k !== APP).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function trim() {
  const c = await caches.open('tiles-recent'), keys = await c.keys();
  for (let i = 0; i < keys.length - RECENT_MAX; i++) await c.delete(keys[i]);
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.hostname.endsWith('supabase.co')) return;

  if (TILE_HOSTS.some(h => url.hostname.endsWith(h))) {
    e.respondWith((async () => {
      const hit = await caches.match(req.url);
      if (hit) return hit;
      try {
        const r = await fetch(req);
        if (r.ok || r.type === 'opaque') {
          const c = await caches.open('tiles-recent');
          c.put(req.url, r.clone()).then(() => Math.random() < 0.02 && trim());
        }
        return r;
      } catch {
        return new Response('', { status: 504 });
      }
    })());
    return;
  }

  // Fichiers de l'appli (même origine) : réseau d'abord (max 4 s) pour avoir la dernière version, sinon cache
  if (url.origin === location.origin) {
    e.respondWith((async () => {
      const c = await caches.open(APP);
      // no-cache : revalide auprès du serveur (304 si inchangé) au lieu du cache HTTP de 10 min de GitHub Pages
      const net = fetch(req.url, { cache: 'no-cache', credentials: 'same-origin' }).then(r => { if (r.ok) c.put(req.url, r.clone()); return r; });
      const timeout = new Promise(res => setTimeout(res, 4000, null));
      const r = await Promise.race([net.catch(() => null), timeout]);
      if (r) return r;
      const hit = await c.match(req, { ignoreSearch: true }) || (req.mode === 'navigate' && await c.match('index.html'));
      return hit || net.catch(() => new Response('Hors-ligne', { status: 503 }));
    })());
    return;
  }

  // Librairies et polices (CDN) : stale-while-revalidate
  e.respondWith((async () => {
    const c = await caches.open(APP);
    const hit = await c.match(req, { ignoreSearch: url.origin === location.origin });
    const net = fetch(req).then(r => { if (r.ok || r.type === 'opaque') c.put(req, r.clone()); return r; }).catch(() => null);
    if (hit) { e.waitUntil(net); return hit; }
    const r = await net;
    if (r) return r;
    if (req.mode === 'navigate') return (await c.match('index.html')) || new Response('Hors-ligne', { status: 503 });
    return new Response('', { status: 504 });
  })());
});
