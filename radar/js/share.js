// Share to a friend (the owner's wish of 11 Dec): the phone's own share sheet (WhatsApp, Messages, …) with the title,
// when and where, and the link. Nothing is sent by Radar itself; without a share sheet it opens WhatsApp's share link.
import { html, safeUrl, d, longDate } from "./util.js";
import { say } from "./ui.js";

export const shareButton = () => html`<button class="btn ghost" type="button" data-a="share">Share</button>`;

export function shareText(it) {
  const s = d(it.start), e = d(it.end);
  const when = s && e && +s !== +e ? longDate(s) + " to " + longDate(e) : s ? longDate(s) : e ? "until " + longDate(e) : "";
  const where = [it.venue || it.place, it.city].filter(Boolean).filter((x, i, a) => a.indexOf(x) === i).join(", ");
  return [String(it.title || ""), [when, where].filter(Boolean).join(", ")].filter(Boolean).join("\n");
}

export async function share(it) {
  const url = safeUrl(it.url) || "", text = shareText(it);
  if (navigator.share) {
    try { await navigator.share(url ? { title: String(it.title || ""), text, url } : { title: String(it.title || ""), text }); }
    catch (e) { if (e && e.name !== "AbortError") say("Couldn't open sharing on this phone."); }
    return;
  }
  window.open("https://wa.me/?text=" + encodeURIComponent(text + (url ? "\n" + url : "")), "_blank", "noopener");
}

export function wireShare(el, it) { const b = el.querySelector('[data-a="share"]'); if (b) b.onclick = () => share(it); }
