// Keeps Hanasu working offline. Page first from the network, cached copy when offline.
// Only real answers are stored: a Cloudflare Access login redirect never replaces a cached file.
// Only this site's own files and Google Fonts are cached; /api/ (the Claude partner) never is.
const CACHE='hanasu-v7';
const FILES=['./','index.html','core.js','icon-180.png','manifest.webmanifest','img/batsu.jpg','img/beer.jpg','img/bow.jpg','img/bridge.jpg','img/bug.jpg','img/building.jpg','img/candy.jpg','img/child.jpg','img/chopsticks.jpg','img/coffee.jpg','img/dog.jpg','img/give.jpg','img/grandma.jpg','img/hand.jpg','img/hot.jpg','img/house.jpg','img/ice.jpg','img/maru.jpg','img/onigiri.jpg','img/please.jpg','img/rain.jpg','img/sea.jpg','img/shoe.jpg','img/staff.jpg','img/station.jpg','img/tea.jpg','img/tree.jpg','img/umbrella.jpg','img/water.jpg','img/wave.jpg','img/woman.jpg','img/yum.jpg','img/credits.json','snd/index.json'];
// the voice clips are listed in snd/index.json, so new lines are cached without editing this file
const clipUrls=j=>Object.values(j.clips||{}).flatMap(([k,vs])=>vs.map(v=>'snd/'+k+'-'+v+'.m4a'));
self.addEventListener('install',e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES).then(()=>fetch('snd/index.json')).then(r=>r.json()).then(j=>c.addAll(clipUrls(j)))))});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('hanasu-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;
 const u=new URL(r.url);const font=u.hostname==='fonts.googleapis.com'||u.hostname==='fonts.gstatic.com';
 if((u.origin!==location.origin&&!font)||u.pathname.startsWith('/api/')||r.headers.has('range'))return; // ranged (audio) requests go straight to the network
 if(font){e.respondWith(caches.match(r).then(m=>m||fetch(r).then(res=>{const c=res.clone();caches.open(CACHE).then(x=>x.put(r,c));return res})));return;}
 e.respondWith(fetch(r).then(res=>{if(res.status===200&&!res.redirected&&res.type==='basic'){const c=res.clone();caches.open(CACHE).then(x=>x.put(r,c))}return res}).catch(()=>caches.match(r).then(m=>m||caches.match('./'))));});
