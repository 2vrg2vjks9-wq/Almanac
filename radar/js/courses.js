// Discover › Courses: fun things to learn, from a day workshop near Den Haag to a week's immersion abroad (yoga and zen
// retreats, wing and sailing clinics, freediving, DIY and building, ceramics and metal, Japanese crafts, repair, food
// and foraging, permaculture, creative and outdoor skills). Filled twice a week by the `courses` task as feed items
// with kind "course", `cat` (see CATS) and `length` (day | weekend | week). Results only: two filter rows, then the rows
// (normal feed rows, so thumbs, saves, swipes and the detail sheet work as everywhere). Courses in Japan follow the
// travel focus like other Japan items. Retreats and land courses (cat mind and land) show in the Roots tab instead.
import { $, html, put } from "./util.js";
import { D, visible, past, isRoots } from "./data.js";
import { S } from "./store.js";
import { mount } from "./feed.js";

export const CATS = {
  mind: "Yoga and retreats", water: "Wind and water", body: "Body and movement", making: "Making and DIY",
  craft: "Japanese crafts", repair: "Repair", food: "Food and foraging", land: "Land and regenerative",
  creative: "Creative", outdoor: "Outdoor skills",
};
const LENGTHS = [["all", "Any length"], ["day", "A day"], ["weekend", "A weekend"], ["week", "A week or more"]];
const view = { len: "all", cat: "all" };

const all = () => ((D.feed && D.feed.items) || []).filter((it) => it.kind === "course" && !isRoots(it) && visible(it) && !past(it) && !S.hidden[it.id]);
const when = (it) => (it.start ? Date.parse(it.start) : 9e15);

function chips(id, list, cur, key) {
  const box = $(id);
  if (!box) return;
  put(box, html`${list.map(([k, t]) => html`<button class="pill${cur === k ? " on" : ""}" type="button" data-k="${k}" aria-pressed="${String(cur === k)}">${t}</button>`)}`);
  box.querySelectorAll("[data-k]").forEach((b) => { b.onclick = () => { view[key] = b.dataset.k; drawCourses(); }; });
}

export function drawCourses() {
  const box = $("courses");
  if (!box || !D.feed) return;
  const items = all();
  const cats = [["all", "Everything"]].concat(Object.keys(CATS).filter((k) => items.some((it) => it.cat === k)).map((k) => [k, CATS[k]]));
  if (!cats.some((c) => c[0] === view.cat)) view.cat = "all";
  chips("courseLen", LENGTHS, view.len, "len");
  chips("courseCat", cats, view.cat, "cat");
  const list = items.filter((it) => (view.len === "all" || it.length === view.len) && (view.cat === "all" || it.cat === view.cat))
    .sort((a, b) => when(a) - when(b) || (b.fit || 3) - (a.fit || 3));
  mount(box, list, false, items.length ? "No courses like that right now." : "Radar looks for courses twice a week; the first ones show here soon.");
}
