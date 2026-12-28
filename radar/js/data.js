// Data files written by the daily and hourly Claude tasks: interests, feed, taste and things (the Do
// tab). They are committed encrypted as data/<name>.enc.json (see vault.js); this opens them, falls
// back to the last good copy on this phone when offline, and holds the travel-focus rules.
import { d, today, km } from "./util.js";
import { get, set, KEYS, S } from "./store.js";
import { open, unlocked } from "./vault.js";

export const Q = { q: "" }; // the Discover search, shared by Go and Read & listen
export const D = { config: null, feed: null, taste: { learned: [], more: [], less: [] }, things: { ideas: [] }, gear: { ads: [] }, byId: {}, source: null };

// Tiny event bus so modules can redraw after reactions, saves or new data.
const bus = new EventTarget();
export const on = (name, fn) => bus.addEventListener(name, (e) => fn(e.detail));
export const emit = (name, detail) => bus.dispatchEvent(new CustomEvent(name, { detail }));

async function fetchData(name) {
  const r = await fetch("data/" + name + ".enc.json?v=" + Date.now(), { cache: "no-store" });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return JSON.parse(await open(await r.json(), name));
}

function adopt(config, feed, taste, things, gear) {
  D.gear = gear && Array.isArray(gear.ads) ? gear : { updated: null, ads: [] };
  D.config = config;
  D.feed = feed && Array.isArray(feed.items) ? feed : { updated: null, items: [] };
  D.taste = taste || { learned: [] };
  D.things = things && Array.isArray(things.ideas) ? things : { updated: null, ideas: [] };
  D.baseIdeas = D.things.ideas.slice();
  mergePicks();
}

// --- One list of things to go to ---------------------------------------------------------------
// Discover › Go shows everything you could go to in one list: the Do ideas from things.json, plus the
// feed's concerts, exhibitions and restaurants (and a trip's instant picks), turned into ideas so they can
// be answered yes or no like the rest. Read & listen keeps releases, stories and news.
export const GO_KINDS = { concert: "music", exhibition: "art", restaurant: "food" };
const GO_FIT = { concert: 5, exhibition: 4, restaurant: 3 }; // artist and museum research is a strong match
function feedIdea(it) {
  return {
    id: "f-" + it.id, from: it.id, cat: GO_KINDS[it.kind] || "odd", title: it.title, venue: it.place, city: it.city,
    start: it.start, end: it.end, summary: it.summary, why: it.why, url: it.url, lat: it.lat, lon: it.lon,
    flags: it.flags, found: it.found, fit: GO_FIT[it.kind] || 3,
    trip: isTravelRegion(it.region) || !!it.picked, // trip picks show while the stay lasts, wherever they are
  };
}
function mergeIdeas() {
  const base = (D.baseIdeas || []).filter((x) => x && x.id && x.title);
  const seen = new Set(base.map((x) => String(x.title).toLowerCase()));
  const add = (x) => { const k = String(x.title).toLowerCase(); if (seen.has(k)) return; seen.add(k); base.push(x); };
  const M = get(KEYS.more, null);
  (M && Array.isArray(M.items) ? M.items : []).filter((x) => x && x.title && !past(x)).forEach(add);
  D.feed.items.filter((it) => isGo(it) && visible(it)).forEach((it) => add(feedIdea(it)));
  D.things.ideas = base;
}
// Claude's instant picks for a trip live on the phone until the daily task has them in the feed,
// and only while the stay lasts.
// One show per artist: when the feed holds several tour dates of an artist you follow, only the nearest upcoming
// one shows (anywhere in the app); the others come back one by one as dates pass.
const nameOf = (x) => String(typeof x === "string" ? x : (x && (x.name || x.artist)) || "").trim();
function oneShowPerArtist(items) {
  const C = D.config || {}, names = (Array.isArray(C.artists) ? C.artists : [])
    .concat((C.concertAlerts && Array.isArray(C.concertAlerts.artists)) ? C.concertAlerts.artists : [])
    .map(nameOf).filter((n) => n.length > 1);
  const esc = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const rx = names.map((n) => [n.toLowerCase(), new RegExp("(^|[^\\p{L}\\p{N}])" + esc(n) + "($|[^\\p{L}\\p{N}])", "iu")]);
  const artistOf = (it) => {
    if (it.artist) return String(it.artist).toLowerCase();
    const hit = rx.find(([, r]) => r.test(it.title || "")) || rx.find(([, r]) => r.test(it.summary || ""));
    return hit ? hit[0] : null;
  };
  const best = {};
  items.forEach((it) => {
    if (it.kind !== "concert" || past(it)) return;
    const a = artistOf(it);
    if (!a) return;
    const t = (d(it.start) || d(it.end) || new Date(8.64e15)).getTime();
    if (!best[a] || t < best[a].t) best[a] = { t, id: it.id };
  });
  // a date you saved or said yes to stays, whatever its order
  const kept = (it) => (S.saved && S.saved[it.id]) || (S.do && S.do["f-" + it.id] && S.do["f-" + it.id].v === 1);
  return items.filter((it) => {
    if (it.kind !== "concert" || past(it) || kept(it)) return true;
    const a = artistOf(it);
    return !a || best[a].id === it.id;
  });
}
export function mergePicks() {
  const P = get(KEYS.picks, null), items = oneShowPerArtist(D.feed.items.filter((it) => !it.picked));
  const live = P && (!P.until || d(P.until) >= today()) ? P.items || [] : [];
  const titles = new Set(items.map((it) => String(it.title).toLowerCase()));
  D.feed.items = items.concat(live.filter((p) => !titles.has(String(p.title).toLowerCase())));
  D.byId = {};
  D.feed.items.forEach((it) => { D.byId[it.id] = it; });
  mergeIdeas();
}

// Returns "live", "cache", "locked" (no key on this phone) or null (nothing to show yet).
export async function loadData() {
  if (!unlocked()) { D.source = "locked"; return D.source; }
  try {
    const [c, f, t, x, g] = await Promise.all([
      fetchData("interests"),
      fetchData("feed"),
      fetchData("taste").catch(() => ({ learned: [] })),
      fetchData("things").catch(() => ({ ideas: [] })),
      fetchData("gear").catch(() => ({ ads: [] })),
    ]);
    adopt(c, f, t, x, g);
    set(KEYS.cache, { c, f, t, x, g });
    D.source = "live"; D.keyBad = false;
  } catch (e) {
    D.keyBad = !!(e && e.name === "OperationError"); // the passphrase changed since this phone unlocked
    const cached = get(KEYS.cache, null);
    if (cached && cached.c && !D.feed) adopt(cached.c, cached.f, cached.t, cached.x, cached.g);
    D.source = D.feed ? "cache" : null;
  }
  return D.source;
}

// --- Travel focus -------------------------------------------------------------
// interests.json `focus` = {place, until, since, region?}. Items in a travel region (only Japan
// today) show while the focus points there and focus.until hasn't passed; afterwards they hide.
const TRAVEL = { jp: /japan|tokyo|kyoto|osaka|nara|kanazawa|hiroshima|hokkaido|okinawa|naoshima/i };
export const REGION_NAME = { jp: "Japan" };

export function focusRegion() {
  const F = D.config && D.config.focus;
  if (!F || (F.until && d(F.until) < today())) return null;
  if (F.region && TRAVEL[F.region]) return F.region;
  return Object.keys(TRAVEL).find((k) => TRAVEL[k].test(F.place || "")) || null;
}
export const isTravelRegion = (r) => Object.prototype.hasOwnProperty.call(TRAVEL, r);

export function past(it) {
  const e = d(it.end) || (it.kind === "concert" || (it.kind === "roots" && it.sub === "event") ? d(it.start) : null);
  return !!(e && e < today());
}
export function visible(it) {
  if (past(it)) return false;
  // travel regions (Japan) only show while you're there, except work leads and Roots finds (stays anywhere in the
  // world, the owner's choice of 27 Dec): those matter wherever you are
  if (isTravelRegion(it.region) && focusRegion() !== it.region && !(it.kind === "work" || it.kind === "freelance" || it.kind === "roots")) return false;
  return true;
}
export const isWork = (it) => it.kind === "work" || it.kind === "freelance";
// Roots: communities, regenerative land and inner work, in its own tab and nowhere in Discover (roots.js). That's the
// `roots` task's finds plus what other tasks file under the same themes: meditation, and mind and land courses.
export const isRoots = (it) => !it.picked && (it.kind === "roots" || it.kind === "meditation" || (it.kind === "course" && (it.cat === "mind" || it.cat === "land")));
// Holiday homes for sale: only under You › Holiday homes (homes.js), nowhere in Discover.
export const isHome = (it) => it.kind === "home";
// Things to go to: concerts, exhibitions, food, and any instant city pick with a place on the map
// (quick research sometimes files a beach or a mural trail under "story").
export const isGo = (it) => !!GO_KINDS[it.kind] || (!!it.picked && it.lat != null && !isWork(it) && it.kind !== "bucket");

// After a request that a GitHub task answers (brainstorm, more ideas, a city), reload the data every 30 s for up
// to 8 minutes, until done() says the answer is in.
let polling = null;
export function refreshUntil(done, onData) {
  clearInterval(polling);
  let n = 0;
  polling = setInterval(async () => {
    n++;
    const src = await loadData().catch(() => null);
    if (src === "live") { mergePicks(); onData(); }
    if (done() || n >= 16) { clearInterval(polling); polling = null; }
  }, 30000);
}

// --- Trip mode -----------------------------------------------------------------------------------------------
// Away from home the app follows where you are: a place picked on Wind (Where I am / Search a place), or the last
// Look around more than 30 km from Den Haag in the past two days. "Back home" (Discover) switches it off until the
// next time you pick a place or look around somewhere new.
export const HOME = { lat: 52.0799, lon: 4.3113, name: "Den Haag" };
export function tripPoint() {
  const W = get(KEYS.windPlace, null), off = get(KEYS.settings, {}).tripOff || 0;
  const kept = W && W.mode === "saved" ? (get(KEYS.places, []) || []).find((x) => x.id === W.id) : null;
  if (kept && (W.t || 0) > off && km(HOME.lat, HOME.lon, kept.lat, kept.lon) > 30) return { lat: kept.lat, lon: kept.lon, name: kept.name };
  const H = get(KEYS.here, null);
  if (H && H.lat != null && (H.t || 0) > off && Date.now() - (H.t || 0) < 2 * 864e5 && km(HOME.lat, HOME.lon, H.lat, H.lon) > 30) {
    const A = get(KEYS.around, null);
    return { lat: H.lat, lon: H.lon, name: (A && A.place && A.place.city) || "where you are" };
  }
  return null;
}
export const nearTrip = (it, k = 50) => { const T = tripPoint(); return !!(T && it.lat != null && isFinite(it.lat) && km(T.lat, T.lon, +it.lat, +it.lon) <= k); };
