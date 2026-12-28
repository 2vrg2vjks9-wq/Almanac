// New finds, everywhere: one "New" mark per thing found in the last 7 days that you haven't seen yet.
// Lists tag their rows with data-fresh="<key>" data-found="<YYYY-MM-DD>" data-fk="<kind>" (feed items f:, Go ideas do:,
// ads ad:, watched items w:). This module adds the "New" label, counts unseen new things per tab (Today excluded: it
// repeats other tabs), puts dots on You's jump buttons, and writes the line in Today's brief. A row counts as seen
// after it has been at least 60% on screen for a second (counts and pushes follow at once), but its "New" label stays
// until you leave that tab (the owner's wish of 11 Dec: it went too fast to notice). Seen keys
// live in radar-seen {key: day}; the first time, only things found in the last 2 days count as new.
import { $, html, put } from "./util.js";
import { get, set } from "./store.js";
import { showTab, currentTab, showPane } from "./ui.js";
import { track } from "./notes.js";

const SEEN = "radar-seen", START = "radar-seen-start", DAYS = 7;
let seen = get(SEEN, {}) || {};
const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Amsterdam" }).format(new Date());
let start = get(START, null);
if (!start) { start = new Date(Date.now() - 2 * 864e5).toISOString().slice(0, 10); set(START, start); }

const KIND = { lead: ["lead", "leads", "work"], idea: ["idea", "ideas", "discover"], ad: ["ad", "ads", "saved"],
  concert: ["concert", "concerts", "discover"], bucket: ["bucket-list moment", "bucket-list moments", "saved"],
  course: ["course", "courses", "discover"], music: ["gig for you", "gigs for you", "saved"], watch: ["Watching update", "Watching updates", "saved"], policy: ["policy update", "policy updates", "work"], read: ["read", "reads", "discover"],
  roots: ["Roots find", "Roots finds", "roots"], home: ["holiday home", "holiday homes", "saved"] };
const TABS = ["discover", "roots", "work", "saved"];
const JUMP = { hSaved: "#savedList", hBucket: "#bucketHits", hMusic: "#music", hFinds: "#wingBox, #wanted", hHomes: "#homes", hWatching: "#watching" };

export const wasSeen = (key) => !!seen[key];
export function isNew(key, found) {
  if (!key || !found || seen[key]) return false;
  const f = String(found).slice(0, 10), age = (Date.parse(today()) - Date.parse(f)) / 864e5;
  return f >= start && age <= DAYS && age >= -1;
}

// What you've seen also goes to Radar's tasks (sealed, in a radar-track note as `seen`), so a push never names
// something you already looked at. Queued in radar-seen-out and sent when Radar goes to the background, at most
// every 15 minutes, or when the queue gets long.
const OUT = "radar-seen-out", OUT_AT = "radar-seen-sent";
function queue(key) {
  const q = get(OUT, []) || [];
  if (!q.includes(key)) q.push(key);
  set(OUT, q.slice(-500));
  if (q.length >= 60) flushSeen(true);
}
export function flushSeen(force) {
  const q = get(OUT, []) || [];
  if (!q.length || (!force && Date.now() - (+get(OUT_AT, 0) || 0) < 15 * 6e4)) return;
  track({ seen: q });
  set(OUT, []); set(OUT_AT, Date.now());
}
let saveT = 0;
const keep = new Set(); // seen during this visit to the tab: the label stays until you leave it
// also called when you open something (detail sheet, an ad, a link)
export function markSeen(key) {
  if (!key) return;
  queue(key);
  if (seen[key]) return;
  seen[key] = today();
  clearTimeout(saveT);
  saveT = setTimeout(() => { // forget keys older than a month, so the list stays small
    const cut = new Date(Date.now() - 40 * 864e5).toISOString().slice(0, 10);
    Object.keys(seen).forEach((k) => { if (seen[k] < cut) delete seen[k]; });
    set(SEEN, seen);
  }, 400);
  keep.add(key);
  document.querySelectorAll('[data-fresh="' + CSS.escape(key) + '"] .fresh').forEach((l) => l.classList.add("seen")); // no visual change
  paint();
  window.dispatchEvent(new CustomEvent("radar-seen", { detail: key })); // New leads and Today's brief follow
}

const timers = new WeakMap();
const io = "IntersectionObserver" in window ? new IntersectionObserver((entries) => {
  entries.forEach((e) => {
    const el = e.target;
    if (e.isIntersecting && e.intersectionRatio >= 0.6 && document.visibilityState === "visible") {
      if (!timers.has(el)) timers.set(el, setTimeout(() => { timers.delete(el); io.unobserve(el); markSeen(el.dataset.fresh); }, 1000));
    } else if (timers.has(el)) { clearTimeout(timers.get(el)); timers.delete(el); }
  });
}, { threshold: [0, 0.6, 1] }) : null;

// label new rows and watch them; called after lists draw (a MutationObserver batches it)
function scan() {
  document.querySelectorAll("[data-fresh]").forEach((el) => {
    const on = isNew(el.dataset.fresh, el.dataset.found), show = on || keep.has(el.dataset.fresh);
    if (el.classList.contains("is-new") !== show) el.classList.toggle("is-new", show);
    let l = el.querySelector(":scope .fresh");
    if (show && !l) {
      l = document.createElement("span"); l.className = "state new fresh"; l.textContent = "New";
      const host = el.querySelector(".meta, .ad-top") || el;
      if (!on) l.classList.add("seen");
      host.insertBefore(l, host.firstChild);
      if (io && on) io.observe(el);
    } else if (!show && l) l.remove();
  });
  paint();
}

// Only rows you can actually get to count (11 Dec: You showed a number with nothing new to find): not the settings
// kept in the hidden Tune boxes, nor anything under a hidden block, except a Discover pane (the pill switches to it).
function reachable(el) {
  if (el.closest("#tuneWorkBox, #tuneYouBox")) return false;
  for (let h = el.closest("[hidden]"); h; h = h.parentElement && h.parentElement.closest("[hidden]")) {
    if (!h.classList.contains("pane")) return false;
  }
  return true;
}
function unseenIn(sel) {
  const keys = new Map(); // one per thing, however many lists show it
  document.querySelectorAll(sel).forEach((root) => root.querySelectorAll("[data-fresh]").forEach((el) => {
    if (!keys.has(el.dataset.fresh) && isNew(el.dataset.fresh, el.dataset.found) && reachable(el)) keys.set(el.dataset.fresh, el.dataset.fresh + "|" + (el.dataset.fk || ""));
  }));
  return new Set(keys.values());
}

function badge(tab, n, label) {
  const t = document.querySelector('.tab[data-v="' + tab + '"]');
  if (!t) return;
  let c = t.querySelector(".count");
  if (n && !c) { c = document.createElement("span"); c.className = "count"; c.setAttribute("aria-hidden", "true"); t.appendChild(c); }
  const txt = n > 99 ? "99+" : String(n);
  if (c) { if (!n) c.remove(); else if (c.textContent !== txt) c.textContent = txt; } // only touch the page on a change
  const al = n ? label + ", " + n + " new" : label;
  if (t.getAttribute("aria-label") !== al) t.setAttribute("aria-label", al);
}

// --- Finding what's new on a tab (the owner's wish of 11 Dec: the number showed, the new things were hard to find) --
// New rows get a soft marine band (`is-new`, while their label shows), and a floating "N new ↓" pill at the top
// jumps to the next unseen one (switching the Discover pane when it's in another one), then the one after.
function newRowsIn(tab) {
  const best = new Map();
  document.querySelectorAll("#v-" + tab + " [data-fresh]").forEach((el) => {
    const k = el.dataset.fresh;
    if (!isNew(k, el.dataset.found) || !reachable(el)) return;
    const cur = best.get(k);
    if (!cur || (!cur.offsetParent && el.offsetParent)) best.set(k, el); // the copy you can see wins
  });
  return [...best.values()].sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
}
function jump() {
  const rows = newRowsIn(currentTab());
  if (!rows.length) return;
  const vis = (el) => !!el.offsetParent, mid = window.innerHeight / 2;
  let el = rows.find((r) => vis(r) && r.getBoundingClientRect().top > mid + 4) || rows.find(vis) || rows[0];
  if (!vis(el)) { const pane = el.closest(".pane"); if (pane) showPane(pane.id.replace("pane-", ""), true); }
  setTimeout(() => {
    if (!vis(el)) return;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash");
    setTimeout(() => el.classList.remove("flash"), 1700);
  }, 30);
}
function pill() {
  const tab = currentTab(), n = TABS.includes(tab) && !document.body.classList.contains("locked") ? newRowsIn(tab).length : 0;
  let b = $("newJump");
  if (!b) {
    if (!n) return;
    b = document.createElement("button");
    b.id = "newJump"; b.className = "new-jump"; b.type = "button";
    b.onclick = jump;
    document.body.appendChild(b);
  }
  if (b.hidden !== !n) b.hidden = !n;
  const txt = n + " new ↓";
  if (n && b.textContent !== txt) { b.textContent = txt; b.setAttribute("aria-label", n + " new on this tab. Jump to the next one."); }
}

let painting = false;
export function paint() {
  if (painting) return;
  painting = true;
  const names = { discover: "Discover", roots: "Roots", work: "Work", saved: "You" };
  TABS.forEach((t) => badge(t, unseenIn("#v-" + t).size, names[t]));
  Object.keys(JUMP).forEach((id) => {
    const b = document.querySelector('#youJump [data-to="' + id + '"]');
    if (b) b.classList.toggle("has-new", unseenIn(JUMP[id]).size > 0);
  });
  brief();
  pill();
  painting = false;
}

// Today: "6 new: 3 leads, 2 ads, 1 concert", each part jumps to the first one
function brief() {
  const box = $("freshLine");
  if (!box) return;
  const by = {};
  TABS.forEach((t) => unseenIn("#v-" + t).forEach((k) => { const fk = k.split("|")[1] || "idea"; by[fk] = (by[fk] || 0) + 1; }));
  const kinds = Object.keys(by).filter((k) => KIND[k]).sort((a, b) => by[b] - by[a]), n = kinds.reduce((s, k) => s + by[k], 0);
  if (box.hidden !== !n) box.hidden = !n;
  const sig = kinds.map((k) => k + by[k]).join(",");
  if (!n || box.dataset.sig === sig) return; // unchanged: rewriting it would wake the observer again
  box.dataset.sig = sig;
  put(box, html`<b>${String(n)} new:</b> ${kinds.map((k, i) => html`${i ? ", " : ""}<button class="linkbtn" type="button" data-fk="${k}">${String(by[k])} ${by[k] === 1 ? KIND[k][0] : KIND[k][1]}</button>`)}`);
  box.querySelectorAll("[data-fk]").forEach((b) => {
    b.onclick = () => {
      const k = b.dataset.fk, tab = KIND[k][2];
      showTab(tab);
      setTimeout(() => {
        const el = [...document.querySelectorAll("#v-" + tab + ' [data-fk="' + k + '"][data-fresh]')].find((x) => isNew(x.dataset.fresh, x.dataset.found) && x.offsetParent);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 120);
    };
  });
}

let scanT = 0;
export function initFresh() {
  // once: everything already seen on this phone before the tasks learned about it
  if (!get("radar-seen-synced", false)) { const k = Object.keys(seen); if (k.length) { set(OUT, k.slice(-500)); flushSeen(true); } set("radar-seen-synced", true); }
  // rescan only when lists change, not for this module's own labels, tab numbers or Today line (that looped)
  const own = (n) => n.nodeType !== 1 || n.classList.contains("fresh") || n.classList.contains("count") || n.id === "newJump" || (n.closest && n.closest(".tabs, #freshLine, #newJump"));
  const mo = new MutationObserver((list) => {
    if (list.every((r) => (r.target.closest && r.target.closest(".tabs, #freshLine, #newJump")) || ([...r.addedNodes].every(own) && [...r.removedNodes].every(own)))) return;
    clearTimeout(scanT); scanT = setTimeout(scan, 120);
  });
  mo.observe(document.body, { childList: true, subtree: true });
  window.addEventListener("radar-tab", () => { keep.clear(); setTimeout(scan, 50); }); // leaving a tab clears its labels
  new MutationObserver(() => pill()).observe(document.body, { attributes: true, attributeFilter: ["class"] }); // hide behind sheets
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flushSeen(false); });
  // opening a row (its title, link or Open details) counts as seen too
  document.addEventListener("click", (e) => {
    const row = e.target.closest && e.target.closest("[data-fresh]");
    if (row && e.target.closest(".open, a, [data-a]")) markSeen(row.dataset.fresh);
  }, true);
  scan();
}
export const freshTab = currentTab; // for tests
// for the tests' audit: what each tab's number should be, counted the way the pill finds them
export const newCount = (tab) => newRowsIn(tab).length;
