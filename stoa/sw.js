// Keeps Stoa working offline. Page first from the network, cached copy when offline.
// Only real answers are stored: a Cloudflare Access login redirect never replaces a cached file.
// Only this site's own files and Google Fonts are cached; /api/ (the Claude coaches) never is.
const CACHE='stoa-v1';
const FILES=['./','index.html','core.js','icon-180.png','manifest.webmanifest'];
self.addEventListener('install',e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)))});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('stoa-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;
 const u=new URL(r.url);const font=u.hostname==='fonts.googleapis.com'||u.hostname==='fonts.gstatic.com';
 if((u.origin!==location.origin&&!font)||u.pathname.startsWith('/api/'))return;
 if(font){e.respondWith(caches.match(r).then(m=>m||fetch(r).then(res=>{const c=res.clone();caches.open(CACHE).then(x=>x.put(r,c));return res})));return;}
 e.respondWith(fetch(r).then(res=>{if(res.status===200&&!res.redirected&&res.type==='basic'){const c=res.clone();caches.open(CACHE).then(x=>x.put(r,c))}return res}).catch(()=>caches.match(r).then(m=>m||caches.match('./'))));});
