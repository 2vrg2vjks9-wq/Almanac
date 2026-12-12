// Checks Hanasu's content and logic: node hanasu/tools/test.mjs
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as H from "../core.js";

const dir = join(dirname(fileURLToPath(import.meta.url)), "..");
let fails = 0;
const ok = (c, msg) => { if (!c) { fails++; console.log("FAIL", msg); } };

// every picture used exists on disk, and every picture key is used by a real file
for (const [k, f] of Object.entries(H.PICS)) ok(existsSync(join(dir, "img", f + ".jpg")), "missing picture " + k);
const used = [...H.KANA.map((k) => k.pic), ...H.PHRASES.flatMap((p) => p.pics), ...H.SOUNDS.flatMap((s) => [s.a.pic, s.b.pic]),
  ...H.CANDO.map((c) => c.pic), ...H.CAFE.flatMap((t) => t.pics)];
used.forEach((p) => ok(H.PICS[p], "unknown picture id " + p));

// ids are unique; can-do lists and the café only name real phrases
const ids = [...H.KANA, ...H.PHRASES, ...H.SOUNDS].map((x) => x.id);
ok(new Set(ids).size === ids.length, "duplicate ids");
H.CANDO.forEach((c) => c.ids.forEach((id) => ok(H.byId[id], c.id + " names unknown " + id)));
H.CAFE.forEach((t) => t.want.forEach((id) => ok(H.byId[id], "café wants unknown " + id)));

// pitch patterns have one H/L per mora
const pitched = [...H.KANA.map((k) => [k.word, k.pitch]), ...H.PHRASES.map((p) => [p.jp, p.pitch]), ...H.SOUNDS.flatMap((s) => [[s.a.kana, s.a.pitch], [s.b.kana, s.b.pitch]])];
pitched.filter(([, p]) => p).forEach(([w, p]) => ok(H.morae(w).length === p.length && /^[HL]+$/.test(p), "pitch length for " + w));
ok(H.morae("おちゃ").length === 2 && H.morae("コーヒー").length === 4 && H.morae("きって").length === 3, "morae");

// each phrase's own text counts as heard; recognition variants normalise
H.PHRASES.forEach((p) => ok(H.heard(p, p.jp) && p.ok.every((v) => H.heard(p, v)), "heard " + p.id));
ok(H.heard(H.byId["p-kohi"], "コーヒー。") && !H.heard(H.byId["p-kohi"], "おちゃ"), "heard normalisation");

// the café: an order without を gets said back properly
const a = H.answer(H.CAFE[1], "コーヒーください");
ok(a && a.id === "p-kohi" && a.recast === "コーヒーをください、ですね。", "recast");
ok(!H.answer(H.CAFE[1], "はい"), "no false match");

// FSRS: good answers stretch the interval, a lapse brings the card back soon
const t0 = Date.UTC(2026, 0, 1);
let c = H.review(null, 3, t0);
const i1 = c.due - t0;
c = H.review(c, 3, c.due);
ok(c.due - c.last > i1, "interval grows");
const lapsed = H.review(c, 1, c.due);
ok(lapsed.due - lapsed.last <= 15 * 60000 && lapsed.s < c.s, "lapse");
ok(Math.abs(H.recall(c.s, c.s) - 0.9) < 1e-9, "90% at one stability");

// planner: day one fits kana, phrases and a sound drill; the home counts are the plan's own counts
const day1 = H.plan({ cards: {} }, 5, t0);
ok(day1.some((s) => s.t === "kana") && day1.some((s) => s.t === "new") && day1.some((s) => s.t === "sound"), "day one plan");
ok(!day1.some((s) => s.t === "scene"), "no scene in 5 minutes on day one");
ok(H.plan({ cards: {} }, 10, t0).some((s) => s.t === "scene"), "scene at 10 minutes");
const due = { cards: { "p-hai": { reps: 1, lapses: 0, s: 1, d: 5, last: t0 - 2 * 864e5, due: t0 - 1 } } };
ok(H.plan(due, 5, t0)[0].t === "review", "reviews first");
const total = (st, m) => H.plan(st, m, t0).reduce((n, s) => n + H.COST[s.t], 0);
[5, 10, 20].forEach((m) => ok(total({ cards: {} }, m) <= m * 60 + 20, "plan fits " + m + " min"));

// can-do lights only when all phrases are known and the scene is done
const all = {}; H.CANDO[2].ids.forEach((id) => { all[id] = { reps: 1, lapses: 0 }; });
ok(!H.cando({ cards: all })[2].done && H.cando({ cards: all, scenes: { cafe: 1 } })[2].done, "can-do");

// every photo has a credit with a free licence
const credits = JSON.parse(readFileSync(join(dir, "img", "credits.json"), "utf8"));
new Set(Object.values(H.PICS)).forEach((f) => { const c = credits.find((x) => x.file === f + ".jpg"); ok(c && /^(cc0|public domain|pd|cc by)/i.test(c.license) && /^https:/.test(c.page), "credit for " + f); });

// every line the app speaks has bundled clips, in the voices it needs, and each file exists
{
  const idx = JSON.parse(readFileSync(join(dir, "snd", "index.json"), "utf8"));
  H.spokenLines().forEach(({ text, set }) => {
    const c = idx.clips[text];
    ok(c, "no clip for " + text + " (run hanasu/tools/voices.py)");
    if (!c) return;
    ok(set === "all" ? c[1].length === idx.voices.length : c[1].includes(1), "wrong voices for " + text);
    c[1].forEach((v) => ok(existsSync(join(dir, "snd", c[0] + "-" + v + ".m4a")), "missing file for " + text));
  });
}
// the version shown in settings matches the offline cache name
{
  const html = readFileSync(join(dir, "index.html"), "utf8"), sw = readFileSync(join(dir, "sw.js"), "utf8");
  ok(html.match(/const VERSION = (\d+);/)?.[1] === sw.match(/CACHE='hanasu-v(\d+)'/)?.[1], "VERSION in index.html must equal CACHE in sw.js");
}
console.log(fails ? fails + " failed" : "all Hanasu checks passed");
process.exit(fails ? 1 : 0);

