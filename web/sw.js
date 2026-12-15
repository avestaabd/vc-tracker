/* Offline shell for the Hamkelasi web app: the app files are served from cache (refreshed in the background);
   requests to VC always go to the network. BUILD is replaced by make_web.py so each release refreshes the cache. */
const CACHE = 'hamkelasi-BUILD';
const SHELL = ['./', 'index.html', 'shim.js', 'intro.js', 'loader.js', 'universities.js', 'exams.js', 'calendar.js', 'theme.js',
  'fonts/Vazirmatn-Regular.ttf', 'fonts/Vazirmatn-SemiBold.ttf', 'fonts/Vazirmatn-ExtraBold.ttf', 'icon-192.png', 'manifest.webmanifest'];
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;           // VC traffic: straight to the network
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then(hit => {
    const net = fetch(e.request).then(r => { if (r.ok) caches.open(CACHE).then(c => c.put(e.request, r.clone())); return r; }).catch(() => hit);
    return hit || net;
  }));
});
