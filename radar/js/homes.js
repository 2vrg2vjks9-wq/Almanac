// Holiday homes for sale (You › Holiday homes; the owner's wish of 28 Dec): feed items with kind "home" that the `homes`
// task finds on Saturdays. radar/tools/homes.py scores every home on the same nine criteria from 1 to 5 (`scores` [{k, s,
// why}], s null = not known) and gives the `total`; the list shows them best first, all nine scores in the row and the
// reasons behind them in the details sheet (homescore.js). Hidden ones come back with "Show hidden items".
import { $ } from "./util.js";
import { D, visible, isHome } from "./data.js";
import { S } from "./store.js";
import { mount, ordered, state } from "./feed.js";

const LIMIT = 6;
let more = false;

export function drawHomes() {
  const box = $("homes");
  if (!box || !D.feed) return;
  const every = D.feed.items.filter((it) => isHome(it) && visible(it));
  const list = ordered("homes", every.filter((it) => state.showHidden || !S.hidden[it.id])
    .sort((a, b) => (+b.total || 0) - (+a.total || 0) || (+a.price || 0) - (+b.price || 0)));
  const n = more ? list.length : LIMIT;
  mount(box, list.slice(0, n), false, every.length ? "You've hidden every home so far. New ones come in on Saturdays."
    : "Radar searches on Saturdays; the first homes show here after that.");
  if (list.length > n) {
    const b = document.createElement("button");
    b.className = "more"; b.type = "button"; b.textContent = "Show " + (list.length - n) + " more";
    b.onclick = () => { more = true; drawHomes(); };
    box.appendChild(b);
  }
}
