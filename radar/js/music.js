// You › Gigs for you (the owner's wish of 14 Dec, replacing the artist suggestions of 12 Dec): gigs within ~80 km of
// Den Haag by acts that sound like the artists you follow, small venues and handpan gigs included. Only good fits, no
// fixed number, so an empty week is normal. The concerts task (Sundays) keeps interests.suggestions.music {at, items:
// [{id, name, about, date, time?, venue, city, url, price?, small?, handpan?, based?, found}]}. Follow adds the act to
// your artists (and starts a concert check), thumbs up asks for more like it, Not for me hides it; both travel in
// radar-track as `music` [{id, name, v}] (interests.musicFeedback) and teach the next scan. Items without a date (the
// old artist suggestions), past gigs, acts you follow and gigs already in the feed don't show.
import { $, html, put, safeUrl, d, shortDate } from "./util.js";
import { D } from "./data.js";
import { get, set } from "./store.js";
import { track } from "./notes.js";
import { swipeRow, undoable, say } from "./ui.js";
import { followName, followedNames } from "./saved.js";

const KEY = "radar-music";
let votes = get(KEY, {}) || {};
const vote = (it, v) => {
  votes[it.id] = { v, at: Date.now() }; set(KEY, votes);
  track({ music: [{ id: String(it.id), name: String(it.name || "").slice(0, 80), v }] });
};

export function musicRecs() {
  const m = D.config && D.config.suggestions && D.config.suggestions.music;
  const following = new Set(followedNames().map((n) => n.toLowerCase()));
  const today = new Date(new Date().toDateString());
  const inFeed = new Set(((D.feed && D.feed.items) || []).map((x) => safeUrl(x.url)).filter(Boolean));
  return ((m && m.items) || []).filter((x) => x && x.id && x.name && d(x.date) && d(x.date) >= today
      && !following.has(String(x.name).toLowerCase()) && !(votes[x.id] && votes[x.id].v < 0) && !inFeed.has(safeUrl(x.url)))
    .sort((a, b) => String(a.date).localeCompare(String(b.date)));
}

const UP = html`<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M7 11v9H4v-9zM7 11l4-7c1.5 0 2.5 1 2 3l-1 3h6a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 16.8 20H7"/></svg>`;
const NO = html`<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>`;

function row(it) {
  const u = safeUrl(it.url), liked = votes[it.id] && votes[it.id].v > 0;
  const when = shortDate(d(it.date)) + (it.time ? " " + it.time : "");
  const where = [it.venue, it.city].filter(Boolean).join(", ");
  const based = (Array.isArray(it.based) ? it.based : []).slice(0, 2).join(" and ");
  return html`<article class="item rec" data-id="${it.id}" data-fresh="m:${it.id}" data-found="${it.found || ""}" data-fk="music">
    <div class="meta"><span class="state sugg">${when}</span>${it.handpan ? html`<span class="state">Handpan</span>` : ""}${it.small ? html`<span class="state">Small venue</span>` : ""}</div>
    <h3>${u ? html`<a class="open" href="${u}" target="_blank" rel="noopener">${it.name}</a>` : it.name}</h3>
    ${it.about ? html`<p>${it.about}</p>` : ""}
    <p class="rec-where">${where}${it.price ? " · " + it.price : ""}${based ? html`<br><small>Sounds like ${based}</small>` : ""}</p>
    <div class="acts">
      <button class="btn ghost small" type="button" data-a="follow">Follow act</button>
      <button class="ib up${liked ? " on" : ""}" type="button" data-a="like" aria-pressed="${String(!!liked)}" aria-label="More like ${it.name}">${UP}</button>
      <button class="ib hide" type="button" data-a="no" aria-label="Not for me: ${it.name}">${NO}</button>
    </div>
  </article>`;
}

export function drawMusic() {
  const box = $("music");
  if (!box || !D.config) return;
  const list = musicRecs();
  put(box, list.length ? html`${list.map(row)}`
    : html`<p class="empty">No gig that fits well right now. Radar looks every Sunday, within about 80 km, for acts that sound like the artists you follow (Tune › Following).</p>`);
  box.querySelectorAll(".rec").forEach((el) => {
    const it = list.find((x) => String(x.id) === el.dataset.id);
    const no = () => {
      votes[it.id] = { v: -1, at: Date.now() }; set(KEY, votes);
      drawMusic(); // redraw, so the last one gone leaves the empty note, not a blank card
      undoable("Radar won't suggest " + it.name + " again.", () => { delete votes[it.id]; set(KEY, votes); drawMusic(); },
        () => track({ music: [{ id: String(it.id), name: String(it.name).slice(0, 80), v: -1 }] }));
    };
    const like = () => {
      const on = !(votes[it.id] && votes[it.id].v > 0);
      if (on) vote(it, 1); else { delete votes[it.id]; set(KEY, votes); track({ music: [{ id: String(it.id), name: String(it.name).slice(0, 80), v: 0 }] }); }
      const b = el.querySelector('[data-a="like"]'); b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on));
      if (on) say("Radar looks for more like " + it.name + ".");
    };
    el.querySelector('[data-a="follow"]').onclick = () => { vote(it, 2); followName(it.name); drawMusic(); };
    el.querySelector('[data-a="like"]').onclick = like;
    el.querySelector('[data-a="no"]').onclick = no;
    swipeRow(el, like, no, ["More like this", "Not for me"]);
  });
}
