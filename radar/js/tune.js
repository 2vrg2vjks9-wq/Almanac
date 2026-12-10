// Tune: each tab's search settings in a sheet, so the tab itself shows only results.
// Work › Tune: Your work search and Companies you track. You › Tune: second-hand searches and the houses to watch.
// The settings stay in hidden boxes in the page (#tuneWorkBox, #tuneYouBox), so their own draw functions keep
// working; opening Tune moves the box's contents into the sheet, and onSheetLeave moves them back before the sheet
// closes or another sheet (Edit, Track a company) takes its place.
import { $, html } from "./util.js";
import { openSheet, onSheetLeave } from "./ui.js";

const TUNES = {
  tuneWork: ["tuneWorkBox", "Tune the work search", "What the Tuesday and Friday work search looks for, and the companies it checks."],
  tuneYou: ["tuneYouBox", "Tune your searches", "Your bucket-list wishes, the artists you follow, your second-hand searches and the houses Radar watches for you."],
};

function open(btnId) {
  const [boxId, title, lede] = TUNES[btnId], box = $(boxId);
  if (!box) return;
  openSheet(() => html`<h2 class="sheet-title" id="sheetTitle">${title}</h2><p class="lede">${lede}</p><div class="tune-slot"></div>`, (el) => {
    const slot = el.querySelector(".tune-slot");
    while (box.firstChild) slot.appendChild(box.firstChild);
    onSheetLeave(() => { while (slot.firstChild) box.appendChild(slot.firstChild); });
  }, title);
}

export function initTune() {
  Object.keys(TUNES).forEach((id) => { const b = $(id); if (b) b.onclick = () => open(id); });
}
export const openTune = open;
