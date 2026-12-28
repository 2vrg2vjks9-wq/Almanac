// How a holiday home's facts and nine scores look, shared by the list rows (feed.js), the details sheet (detail.js) and
// Saved. The scores themselves come from radar/tools/homes.py.
import { html } from "./util.js";

const LABEL = { price: "Price", repairs: "Repairs", land: "Land", wing: "Wingfoil", surf: "Surf", nature: "Nature", weather: "Weather", flight: "Flight", rental: "Rental" };
const ORDER = Object.keys(LABEL);
const CONDITION = { ready: "Ready to use", light: "Usable, needs updating", full: "Needs a full renovation", rebuild: "To rebuild", unknown: "Not stated" };

const eur = (n) => "€" + Math.round(+n).toLocaleString("en-GB");
const m2 = (n) => (+n).toLocaleString("en-GB") + "\u00a0m²";
const scoresOf = (it) => ORDER.map((k) => (Array.isArray(it.scores) ? it.scores : []).find((x) => x && x.k === k)).filter(Boolean)
  .map((x) => ({ k: x.k, s: x.s >= 1 && x.s <= 5 ? Math.round(x.s) : null, why: x.why || "" }));
const tone = (s) => (s == null ? "none" : s >= 4 ? "hi" : s === 3 ? "mid" : "lo");
export const homeTotal = (it) => (+it.total || 0).toFixed(1);

// "sea 4 km" from the map; Radar looks 20 km around
const seaOf = (it) => { const s = it.env && it.env.sea; return typeof s !== "number" ? "" : "sea\u00a0" + (s >= 20 ? "over\u00a020" : s < 1 ? "under\u00a01" : String(Math.round(s))) + "\u00a0km"; };
// "€60,000 · 90 m² house · 5,700 m² land"
export const homeLine = (it) => [eur(it.price) + (it.was > it.price ? " (was\u00a0" + eur(it.was) + ")" : ""), it.house_m2 ? m2(it.house_m2) + (it.type === "apartment" ? "\u00a0apartment" : "\u00a0house") : "", it.plot_m2 ? m2(it.plot_m2) + "\u00a0land" : "", seaOf(it)].filter(Boolean).join(" · ");

export function homeGrid(it) {
  return html`<ul class="hs" aria-label="Scores from 1 to 5">${scoresOf(it).map((x) => html`<li class="${tone(x.s)}"><span>${LABEL[x.k]}</span><b>${x.s == null ? "?" : String(x.s)}</b><i aria-hidden="true"><u style="width:${String((x.s || 0) * 20)}%"></u></i></li>`)}</ul>`;
}

// the details sheet: facts, then every score with its reason
export function homeFacts(it) {
  const rows = [["Price", homeLine(it).split(" · ")[0]]];
  if (it.house_m2) rows.push(["House", m2(it.house_m2) + (it.built ? ", built " + it.built : "")]);
  if (it.plot_m2) rows.push(["Land", m2(it.plot_m2)]);
  if (seaOf(it)) rows.push(["Sea", seaOf(it).replace("sea\u00a0", "") + (it.env.hamlet ? " from the hamlet" : " from the town") + ", in a straight line"]);
  if (it.condition) rows.push(["Condition", CONDITION[it.condition] || CONDITION.unknown]);
  if (it.allin) rows.push(["All in", "Roughly " + eur(it.allin) + " with buying costs and repairs (a guide-price estimate)"]);
  return rows;
}
export function homeScores(it) {
  const list = scoresOf(it);
  if (!list.length) return "";
  return html`<h3 class="hs-h">Scores <span class="hs-t">${homeTotal(it)} of 5</span></h3>
    <ul class="hs-list">${list.map((x) => html`<li class="${tone(x.s)}"><b>${x.s == null ? "?" : String(x.s)}</b><div><strong>${LABEL[x.k]}</strong><span>${x.why}</span></div></li>`)}</ul>
    <p class="fine tight">One weak score pulls the total down more than a strong one lifts it. A question mark counts as 2. Radar works from the ad and the area: nobody has visited the home.</p>`;
}
