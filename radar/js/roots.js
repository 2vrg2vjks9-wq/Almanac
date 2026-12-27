// Roots: communities, regenerative land and inner work, in one tab (the owner's wish of 27 Dec, in the spirit of
// places that are building another way to live). Four kinds of things: stays (work exchange, visitor weeks,
// volunteering), events, courses and retreats, and things to read or listen to. Filled on Sundays by the `roots` task
// (feed items with kind "roots", `sub` stay | event | read, `cat` community | land | inner); meditation items and mind
// and land courses from the other tasks show here too, and nowhere in Discover (`isRoots` in data.js).
// Results only: two filter rows, then normal feed rows.
import { $, html, put, d, today } from "./util.js";
import { D, visible, past, isRoots } from "./data.js";
import { S } from "./store.js";
import { mount, ordered, score } from "./feed.js";

const TYPES = [["all", "Everything"], ["stay", "Stays"], ["event", "Events"], ["learn", "Courses and retreats"], ["read", "Read and listen"]];
const THEMES = [["all", "All themes"], ["community", "Communities"], ["land", "Land and food"], ["inner", "Inner work"]];
const EMPTY = { stay: "No stays right now.", event: "No events right now.", learn: "No courses or retreats right now.", read: "Nothing to read or listen to right now." };
const LIMIT = 15;
const view = { type: "all", theme: "all", more: false };

export const typeOf = (it) => (it.kind === "course" ? "learn" : it.kind === "meditation" ? (it.start || it.end ? "event" : "read")
  : ["stay", "event", "read"].includes(it.sub) ? it.sub : it.start ? "event" : "stay");
export const themeOf = (it) => (it.kind === "course" ? (it.cat === "land" ? "land" : "inner") : it.kind === "meditation" ? "inner"
  : ["community", "land", "inner"].includes(it.cat) ? it.cat : "community");

const all = () => ((D.feed && D.feed.items) || []).filter((it) => isRoots(it) && visible(it) && !past(it) && !S.hidden[it.id]);
const rank = (it) => score(it) + (it.fit || 3) * 6;
const next = (it) => { const s = d(it.start); return s && s >= today() ? +s : s ? +today() : 9e15; };

function chips(id, list, key) {
  const box = $(id);
  put(box, html`${list.map(([k, t]) => html`<button class="pill${view[key] === k ? " on" : ""}" type="button" data-k="${k}" aria-pressed="${String(view[key] === k)}">${t}</button>`)}`);
  box.querySelectorAll("[data-k]").forEach((b) => { b.onclick = () => { view[key] = b.dataset.k; view.more = false; drawRoots(); }; });
}

export function drawRoots() {
  const box = $("roots");
  if (!box || !D.feed) return;
  const items = all();
  chips("rootsType", TYPES, "type");
  chips("rootsTheme", THEMES, "theme");
  // dated lists go by date; the mix, stays and reading go by how well they fit, and keep their order after a reaction
  const byDate = view.type === "event" || view.type === "learn";
  let list = items.filter((it) => (view.type === "all" || typeOf(it) === view.type) && (view.theme === "all" || themeOf(it) === view.theme))
    .sort((a, b) => (byDate ? next(a) - next(b) : 0) || rank(b) - rank(a));
  if (!byDate) list = ordered("roots", list);
  const n = view.more ? list.length : LIMIT;
  mount(box, list.slice(0, n), false, !items.length ? "Radar searches on Sundays; the first finds show here after that."
    : (view.theme === "all" && EMPTY[view.type]) || "Nothing like that right now.");
  if (list.length > n) {
    const m = document.createElement("button");
    m.className = "more"; m.type = "button"; m.textContent = "Show " + (list.length - n) + " more";
    m.onclick = () => { view.more = true; drawRoots(); };
    box.appendChild(m);
  }
}
