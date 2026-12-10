// Weather for the coming week (Open-Meteo daily forecast, no key): rain, chance of rain and the day's high, for
// Den Haag or the trip place. Go sorts by it (indoor first on wet days, outdoor first on dry ones; nothing hidden)
// and shows a short line per day; This week on Today names the weather next to its picks.
// Cached 3 hours in radar-wx. What leaves the phone: the coordinates of Den Haag or the trip place, rounded.
import { getJSON } from "./util.js";
import { get, set } from "./store.js";
import { tripPoint, emit } from "./data.js";

const KEY = "radar-wx";
const HOME = { lat: 52.08, lon: 4.31 };
export const wx = { days: {} };

const iso = (x) => x.getFullYear() + "-" + String(x.getMonth() + 1).padStart(2, "0") + "-" + String(x.getDate()).padStart(2, "0");
export const dayKey = iso;

export async function loadWx() {
  const T = tripPoint(), p = T ? { lat: +T.lat, lon: +T.lon } : HOME;
  const at = p.lat.toFixed(2) + "," + p.lon.toFixed(2);
  const c = get(KEY, null);
  if (c && c.at === at && c.days) wx.days = c.days;
  if (c && c.at === at && Date.now() - c.t < 3 * 36e5) return;
  try {
    const r = await getJSON("https://api.open-meteo.com/v1/forecast?latitude=" + p.lat.toFixed(2) + "&longitude=" + p.lon.toFixed(2) +
      "&daily=precipitation_sum,precipitation_probability_max,temperature_2m_max,wind_gusts_10m_max&timezone=auto&forecast_days=8", 12000);
    const dl = r.daily || {}, days = {};
    (dl.time || []).forEach((k, i) => {
      days[k] = { rain: +(dl.precipitation_sum || [])[i] || 0, prob: +(dl.precipitation_probability_max || [])[i] || 0,
        hi: (dl.temperature_2m_max || [])[i], gust: (dl.wind_gusts_10m_max || [])[i] };
    });
    if (!Object.keys(days).length) return;
    wx.days = days;
    set(KEY, { t: Date.now(), at, days });
    emit("change");
  } catch (e) { /* keep the cached days, or none: Go then sorts as before */ }
}

// wet: a real chance of a wet day; dry: little rain and mild enough to be outside
export function wet(k) { const w = wx.days[k]; return !!w && (w.rain >= 3 || (w.prob >= 70 && w.rain >= 1)); }
export function dry(k) { const w = wx.days[k]; return !!w && w.rain < 1 && w.prob < 40 && (w.hi == null || w.hi >= 8); }
export function wxText(k) {
  const w = wx.days[k];
  if (!w) return "";
  const hi = w.hi != null ? Math.round(w.hi) + " °C" : "";
  return wet(k) ? "Wet" + (w.rain >= 1 ? " (" + Math.round(w.rain) + " mm)" : "") + (hi ? ", " + hi : "")
    : dry(k) ? "Dry" + (hi ? ", " + hi : "") : "Some rain" + (hi ? ", " + hi : "");
}

// Things to do: outside or inside. Ideas can say so themselves (`outdoor: true/false`); otherwise the category decides.
const OUT = ["outdoors", "market", "festival", "sport"], IN = ["art", "music", "stage", "film", "talk", "design", "food"];
export function place(it) {
  if (it.outdoor === true) return "out";
  if (it.outdoor === false) return "in";
  return OUT.includes(it.cat) ? "out" : IN.includes(it.cat) ? "in" : "";
}
// The day an idea would happen this week: its start when that's in the next 7 days, else today while it's on.
export function ideaDay(it) {
  const t = new Date(); t.setHours(0, 0, 0, 0);
  const s = it.start ? new Date(it.start + "T00:00") : null;
  if (s && s > t) return (s - t) / 864e5 <= 7 ? iso(s) : "";
  return iso(t);
}
// Score nudge for Go: indoor first on wet days, outdoor first on dry ones.
export function wxScore(it) {
  const k = ideaDay(it), p = place(it);
  if (!k || !p || !wx.days[k]) return 0;
  if (wet(k)) return p === "out" ? -25 : 10;
  if (dry(k)) return p === "out" ? 12 : 0;
  return 0;
}
export const rainFlag = (it) => { const k = ideaDay(it); return place(it) === "out" && k && wet(k); };
