const scope = self.registration.scope;
const prefix = 'agora:' + scope + ':';
const version = prefix + '27';
const assets = ['index.html','notes.js','notes.css','fonts.css','serif-tc.woff2','serif-latin.woff2','serif-marks.woff2','style.css','runtime.js','reader-data.js','search.js','device.js','vault.js','portrait.js','portraits.webp','history.js','memory.js','app.js',
  'desk.html','desk.css','desk.js','desk-core.js','reader.html','reader.css','reader.js','marcus.png','manifest.webmanifest','icon-192.png','icon-512.png']
  .map(file => new URL(file, scope).href);
self.oninstall = event => event.waitUntil((async () => {
  const cache = await caches.open(version);
  await cache.addAll(assets.map(url => new Request(url,{cache:'reload'})));
  // Versions before 17 have no update button and forget everything on reload, so replace them at once.
  const old = (await caches.keys()).filter(key => key.startsWith(prefix)).map(key => Number(key.slice(prefix.length)));
  if (old.some(number => number < 17)) await self.skipWaiting();
})());
self.onmessage = event => { if (event.data === 'update') self.skipWaiting(); };
self.onactivate = event => event.waitUntil((async () => {
  for (const key of await caches.keys()) {
    if (key.startsWith(prefix) && key !== version) await caches.delete(key);
  }
  await self.clients.claim();
})());
self.onfetch = event => {
  const request = event.request;
  // A link to one passage carries a fragment, which is not part of the file name.
  const [address] = request.url.split('#');
  const url = address === scope ? assets[0] : address;
  if (request.method === 'GET' && assets.includes(url)) {
    event.respondWith(caches.open(version).then(async cache => (await cache.match(url)) || fetch(request)));
  }
};
