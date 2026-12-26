const scope = self.registration.scope;
const prefix = 'agora:' + scope + ':';
const version = prefix + '13';
const assets = ['index.html','notes.js','notes.css','style.css','runtime.js','reader-data.js','search.js','device.js','vault.js','portrait.js','portraits.webp','memory.js','app.js',
  'desk.html','desk.css','desk.js','desk-core.js','reader.html','reader.css','reader.js','marcus.png','manifest.webmanifest','icon-192.png','icon-512.png']
  .map(file => new URL(file, scope).href);
self.oninstall = event => event.waitUntil(caches.open(version).then(cache => cache.addAll(assets)));
self.onactivate = event => event.waitUntil((async () => {
  for (const key of await caches.keys()) {
    if (key.startsWith(prefix) && key !== version) await caches.delete(key);
  }
  await self.clients.claim();
})());
self.onfetch = event => {
  const request = event.request;
  const url = request.url === scope ? assets[0] : request.url;
  if (request.method === 'GET' && assets.includes(url)) {
    event.respondWith(caches.open(version).then(async cache => (await cache.match(url)) || fetch(request)));
  }
};
