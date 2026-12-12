// Keeps Hanasu working offline. Page first from the network, cached copy when offline.
// Only this site's own files and Google Fonts are cached; /api/ (the Claude partner) never is.
const CACHE='hanasu-v1';
const FILES=['./','index.html','core.js','icon-180.png','manifest.webmanifest','img/beer_mug.svg','img/bridge_at_night.svg','img/bug.svg','img/candy.svg','img/child.svg','img/chopsticks.svg','img/closed_umbrella.svg','img/cross_mark.svg','img/deciduous_tree.svg','img/dog_face.svg','img/droplet.svg','img/face_savoring_food.svg','img/fire.svg','img/folded_hands.svg','img/glass_of_milk.svg','img/hollow_red_circle.svg','img/hot_beverage.svg','img/hot_springs.svg','img/house.svg','img/ice.svg','img/office_building.svg','img/old_woman.svg','img/palms_up_together.svg','img/person_bowing.svg','img/person_gesturing_no.svg','img/person_raising_hand.svg','img/person_tipping_hand.svg','img/rice_ball.svg','img/running_shoe.svg','img/snowflake.svg','img/speech_balloon.svg','img/station.svg','img/teacup_without_handle.svg','img/umbrella_with_rain_drops.svg','img/water_wave.svg','img/waving_hand.svg','img/woman.svg'];
self.addEventListener('install',e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)))});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('hanasu-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;
 const u=new URL(r.url);const font=u.hostname==='fonts.googleapis.com'||u.hostname==='fonts.gstatic.com';
 if((u.origin!==location.origin&&!font)||u.pathname.startsWith('/api/'))return;
 if(font){e.respondWith(caches.match(r).then(m=>m||fetch(r).then(res=>{const c=res.clone();caches.open(CACHE).then(x=>x.put(r,c));return res})));return;}
 e.respondWith(fetch(r).then(res=>{const c=res.clone();caches.open(CACHE).then(x=>x.put(r,c));return res}).catch(()=>caches.match(r).then(m=>m||caches.match('./'))));});
