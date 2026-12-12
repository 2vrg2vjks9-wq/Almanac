// Hanasu core: content, scheduling (FSRS-5), kana helpers and the session planner.
// No DOM here, so tools/test.mjs can check it in Node.
//
// Ids are stable strings, stored in the learner's progress: never rename or reuse one.
// Pictures are freely licensed photos from Wikimedia Commons (credits in img/credits.json, shown in settings),
// bundled small so the app works offline.
// `en` is the hidden last-resort gloss: shown only on a long press, and every use is counted.
// `say` is what the Japanese voice reads (kanji where it fixes the pitch accent, e.g. 雨 vs 飴).
// `pitch` is the Tokyo pitch pattern per mora (H/L), only where it is certain; null otherwise.

export const PICS = Object.fromEntries(["wave", "bow", "hand", "maru", "batsu", "coffee", "tea", "water", "yum", "please", "give",
  "hot", "ice", "building", "beer", "woman", "grandma", "rain", "candy", "chopsticks", "bridge", "dog", "sea", "station", "onigiri",
  "umbrella", "tree", "shoe", "bug", "child", "house", "staff"].map((k) => [k, k]));
PICS.no = "batsu"; // the "no" gesture photo serves いいえ too
export const picUrl = (id) => "img/" + PICS[id] + ".jpg";

// Hearing drills: minimal pairs (vowel length, small っ, pitch). Heard in many voices and speeds.
export const SOUNDS = [
  { id: "s-biru", kind: "length", a: { kana: "ビル", say: "ビル", pic: "building", en: "building" }, b: { kana: "ビール", say: "ビール", pic: "beer", en: "beer" } },
  { id: "s-obasan", kind: "length", a: { kana: "おばさん", say: "おばさん", pic: "woman", en: "aunt / middle-aged woman" }, b: { kana: "おばあさん", say: "おばあさん", pic: "grandma", en: "grandmother / old woman" } },
  { id: "s-ie", kind: "length", a: { kana: "いえ", say: "家", pic: "house", en: "house" }, b: { kana: "いいえ", say: "いいえ", pic: "no", en: "no" } },
  { id: "s-ame", kind: "pitch", a: { kana: "あめ", say: "雨", pic: "rain", en: "rain", pitch: "HL" }, b: { kana: "あめ", say: "飴", pic: "candy", en: "candy", pitch: "LH" } },
  { id: "s-hashi", kind: "pitch", a: { kana: "はし", say: "箸", pic: "chopsticks", en: "chopsticks", pitch: "HL" }, b: { kana: "はし", say: "橋", pic: "bridge", en: "bridge", pitch: "LH" } },
];

// Hiragana, introduced about ten a day, each through a word that starts with it.
export const KANA = [
  { id: "k-a", kana: "あ", ro: "a", word: "あめ", say: "雨", pic: "rain", en: "a — rain", pitch: "HL" },
  { id: "k-i", kana: "い", ro: "i", word: "いぬ", say: "犬", pic: "dog", en: "i — dog", pitch: "LH" },
  { id: "k-u", kana: "う", ro: "u", word: "うみ", say: "海", pic: "sea", en: "u — sea", pitch: "HL" },
  { id: "k-e", kana: "え", ro: "e", word: "えき", say: "駅", pic: "station", en: "e — station", pitch: "HL" },
  { id: "k-o", kana: "お", ro: "o", word: "おにぎり", say: "おにぎり", pic: "onigiri", en: "o — rice ball", pitch: "LHLL" },
  { id: "k-ka", kana: "か", ro: "ka", word: "かさ", say: "傘", pic: "umbrella", en: "ka — umbrella", pitch: "HL" },
  { id: "k-ki", kana: "き", ro: "ki", word: "き", say: "木", pic: "tree", en: "ki — tree", pitch: "H" },
  { id: "k-ku", kana: "く", ro: "ku", word: "くつ", say: "靴", pic: "shoe", en: "ku — shoes", pitch: "LH" },
  { id: "k-ke", kana: "け", ro: "ke", word: "けむし", say: "毛虫", pic: "bug", en: "ke — caterpillar", pitch: null },
  { id: "k-ko", kana: "こ", ro: "ko", word: "こども", say: "子供", pic: "child", en: "ko — child", pitch: "LHH" },
];

// Phrases, most useful first. `ok` lists what speech recognition may return for a correct answer.
export const PHRASES = [
  { id: "p-konnichiwa", jp: "こんにちは", ro: "konnichiwa", say: "こんにちは", pics: ["wave"], en: "hello", ok: ["こんにちは", "こんにちわ", "今日は"], pitch: "LHHHH" },
  { id: "p-hai", jp: "はい", ro: "hai", say: "はい", pics: ["maru"], en: "yes", ok: ["はい"], pitch: "HL" },
  { id: "p-iie", jp: "いいえ", ro: "iie", say: "いいえ", pics: ["batsu"], en: "no", ok: ["いいえ", "いえ"], pitch: null },
  { id: "p-sumimasen", jp: "すみません", ro: "sumimasen", say: "すみません", pics: ["hand"], en: "excuse me (calling someone)", ok: ["すみません", "すいません"], pitch: "LHHHL" },
  { id: "p-kohi", jp: "コーヒー", ro: "kōhī", say: "コーヒー", pics: ["coffee"], en: "coffee", ok: ["コーヒー", "珈琲"], pitch: null },
  { id: "p-ocha", jp: "おちゃ", ro: "ocha", say: "お茶", pics: ["tea"], en: "(green) tea", ok: ["おちゃ", "お茶"], pitch: "LH" },
  { id: "p-mizu", jp: "みず", ro: "mizu", say: "水", pics: ["water"], en: "water", ok: ["みず", "水", "おみず", "お水"], pitch: "LH" },
  { id: "p-kudasai", jp: "コーヒーをください", ro: "kōhī o kudasai", say: "コーヒーをください", pics: ["coffee", "give"], en: "a coffee, please", ok: ["コーヒーをください", "コーヒーを下さい", "コーヒーください"], pitch: null },
  { id: "p-onegai", jp: "おねがいします", ro: "onegai shimasu", say: "お願いします", pics: ["please"], en: "please (yes, I'd like that)", ok: ["おねがいします", "お願いします"], pitch: null },
  { id: "p-arigatou", jp: "ありがとうございます", ro: "arigatō gozaimasu", say: "ありがとうございます", pics: ["bow"], en: "thank you", ok: ["ありがとうございます", "ありがとう"], pitch: null },
  { id: "p-oishii", jp: "おいしい", ro: "oishii", say: "美味しい", pics: ["yum"], en: "delicious", ok: ["おいしい", "美味しい", "おいしいです", "美味しいです"], pitch: null },
  { id: "p-hotto", jp: "ホット", ro: "hotto", say: "ホット", pics: ["hot"], en: "hot (drink)", ok: ["ホット"], pitch: "HLL" },
  { id: "p-aisu", jp: "アイス", ro: "aisu", say: "アイス", pics: ["ice"], en: "iced (drink)", ok: ["アイス"], pitch: "HLL" },
];

// What you can do: each lights up when all its phrases have been said right once (and its scene done).
export const CANDO = [
  { id: "c-greet", jp: "あいさつ", en: "Greeting and thanking", pic: "wave", ids: ["p-konnichiwa", "p-sumimasen", "p-arigatou"] },
  { id: "c-yesno", jp: "はい・いいえ", en: "Saying yes and no", pic: "maru", ids: ["p-hai", "p-iie"] },
  { id: "c-cafe", jp: "カフェでちゅうもん", en: "Ordering in a café", pic: "coffee", scene: "cafe",
    ids: ["p-kohi", "p-ocha", "p-mizu", "p-kudasai", "p-onegai", "p-hotto", "p-aisu", "p-oishii"] },
];

export const byId = {};
[...KANA, ...PHRASES].forEach((x) => { byId[x.id] = x; });

// ---------- kana ----------
const SMALL = "ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ";
export function morae(s) {
  const out = [];
  for (const ch of String(s).replace(/[\s、。！？!?・]/g, "")) {
    if (SMALL.includes(ch) && out.length) out[out.length - 1] += ch; else out.push(ch);
  }
  return out;
}
// Katakana to hiragana, punctuation and spaces removed: what recognised speech is compared on.
export function norm(s) {
  return String(s || "").normalize("NFKC")
    .replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60))
    .replace(/[\s、。，．,.！？!?・「」『』]/g, "");
}
export function heard(item, text) {
  const t = norm(text);
  if (!t) return false;
  return (item.ok || [item.jp]).some((v) => { const n = norm(v); return t === n || t.includes(n); });
}

// ---------- FSRS-5 (default weights, target recall 90%) ----------
export const W = [0.4072, 1.1829, 3.1262, 15.4722, 7.2102, 0.5316, 1.0651, 0.0234, 1.616, 0.1544, 1.0824,
  1.9813, 0.0953, 0.2975, 2.2042, 0.2407, 2.9466, 0.5034, 0.6567];
const DECAY = -0.5, FACTOR = 19 / 81, RETAIN = 0.9, DAY = 86400000;
const clampD = (d) => Math.min(10, Math.max(1, d));
const d0 = (g) => clampD(W[4] - Math.exp(W[5] * (g - 1)) + 1);
export const recall = (days, s) => Math.pow(1 + FACTOR * days / s, DECAY);
export const interval = (s) => Math.max(1, Math.round(s / FACTOR * (Math.pow(RETAIN, 1 / DECAY) - 1)));

// grade: 1 again (×), 2 hard (△), 3 good (○), 4 easy (◎)
export function review(card, g, now) {
  const c = Object.assign({ reps: 0, lapses: 0 }, card || {});
  if (!c.reps) {
    c.s = W[g - 1]; c.d = d0(g);
  } else {
    const t = (now - c.last) / DAY;
    const dd = -W[6] * (g - 3);
    c.d = clampD(W[7] * d0(4) + (1 - W[7]) * (c.d + dd * (10 - c.d) / 9));
    if (t < 1) {
      c.s = c.s * Math.exp(W[17] * (g - 3 + W[18]));
    } else {
      const r = recall(t, c.s);
      if (g === 1) {
        c.s = Math.min(c.s, W[11] * Math.pow(c.d, -W[12]) * (Math.pow(c.s + 1, W[13]) - 1) * Math.exp(W[14] * (1 - r)));
      } else {
        c.s = c.s * (1 + Math.exp(W[8]) * (11 - c.d) * Math.pow(c.s, -W[9]) * (Math.exp(W[10] * (1 - r)) - 1) *
          (g === 2 ? W[15] : 1) * (g === 4 ? W[16] : 1));
      }
    }
  }
  c.s = Math.max(0.05, c.s);
  c.reps += 1;
  if (g === 1) c.lapses += 1;
  c.last = now;
  c.due = g === 1 ? now + 10 * 60000 : now + interval(c.s) * DAY;
  return c;
}

// ---------- session planner ----------
// Seconds each kind of step usually takes; the planner fills the chosen minutes in this order:
// due reviews, hearing drills, new kana, new phrases, the scene (10+ min), shadowing (20 min).
export const COST = { review: 20, sound: 8, kana: 20, new: 50, scene: 180, shadow: 30 };
export const LIMITS = { kanaPerDay: 10, kanaPerSession: { 5: 5, 10: 6, 20: 10 }, phrasesPerDay: { 5: 2, 10: 5, 20: 8 }, sounds: { 5: 3, 10: 5, 20: 8 } };

export function dayKey(now) { const d = new Date(now); return d.getFullYear() + "-" + (d.getMonth() + 1) + "-" + d.getDate(); }

export function plan(st, minutes, now) {
  let left = minutes * 60;
  const steps = [];
  const cards = st.cards || {};
  const today = st.day === dayKey(now) ? st : { newKana: 0, newPhrases: 0 };
  const add = (step, cost) => { if (left - cost < -20) return false; steps.push(step); left -= cost; return true; };

  Object.keys(cards).filter((id) => byId[id] && cards[id].due <= now)
    .sort((a, b) => cards[a].due - cards[b].due)
    .forEach((id) => add({ t: "review", id }, COST.review));

  const nS = LIMITS.sounds[minutes] || 3;
  for (let i = 0; i < nS; i++) add({ t: "sound", id: SOUNDS[((st.soundTurn || 0) + i) % SOUNDS.length].id }, COST.sound);

  const freshKana = KANA.filter((k) => !cards[k.id]).slice(0, Math.max(0, Math.min(LIMITS.kanaPerSession[minutes] || 5, LIMITS.kanaPerDay - (today.newKana || 0))));
  for (const k of freshKana) if (!add({ t: "kana", id: k.id }, COST.kana)) break;

  const cap = Math.max(0, (LIMITS.phrasesPerDay[minutes] || 2) - (today.newPhrases || 0));
  const freshP = PHRASES.filter((p) => !cards[p.id]).slice(0, cap);
  for (const p of freshP) if (!add({ t: "new", id: p.id }, COST.new)) break;

  const known = PHRASES.filter((p) => cards[p.id] || steps.some((s) => s.id === p.id)).length;
  if (minutes >= 10 && known >= 4) add({ t: "scene", id: "cafe" }, COST.scene);
  if (minutes >= 20) {
    PHRASES.filter((p) => p.pitch && cards[p.id]).slice(0, 4).forEach((p) => add({ t: "shadow", id: p.id }, COST.shadow));
  }
  return steps;
}

// A can-do is reached when each of its phrases was said right once and its scene finished.
export function cando(st) {
  const cards = st.cards || {};
  return CANDO.map((c) => {
    const got = c.ids.filter((id) => cards[id] && cards[id].reps > cards[id].lapses).length;
    const sceneOk = !c.scene || (st.scenes || {})[c.scene] > 0;
    return { c, got, total: c.ids.length, done: got === c.ids.length && sceneOk };
  });
}

// ---------- the scripted café (used offline, or when Claude can't be reached) ----------
// Each turn: what the staff says, the props shown, and which phrases answer it.
export const CAFE = [
  { say: "いらっしゃいませ！", pics: ["staff"], want: ["p-konnichiwa", "p-sumimasen"] },
  { say: "ごちゅうもんは？", pics: ["coffee", "tea", "water"], want: ["p-kohi", "p-ocha", "p-mizu"], slot: "drink",
    retry: "コーヒーですか？ おちゃですか？" },
  { say: "{drink}ですね。ホットですか、アイスですか？", pics: ["hot", "ice"], want: ["p-hotto", "p-aisu"], slot: "temp",
    retry: "ホットですか？ アイスですか？" },
  { say: "{temp}の{drink}ですね。はい、どうぞ。", pics: ["give"], want: ["p-arigatou"] },
  { say: "おいしいですか？", pics: ["yum"], want: ["p-oishii", "p-hai"] },
  { say: "ありがとうございました！ またどうぞ。", pics: ["bow"], want: [], end: true },
];
export function fill(text, slots) {
  return text.replace(/\{(\w+)\}/g, (_, k) => (slots[k] ? byId[slots[k]].jp : ""));
}
// Which wanted phrase the learner said (or null), plus a gentle recast when を is left out.
export function answer(turn, said) {
  const t = norm(said);
  for (const id of turn.want) {
    const p = byId[id];
    if (heard(p, said)) {
      let recast = "";
      if (turn.slot === "drink" && t.includes("ください") && !t.includes(norm(p.jp) + "を")) recast = p.jp + "をください、ですね。";
      return { id, recast };
    }
  }
  return null;
}

// Every fixed line the app speaks, so each has bundled audio (hanasu/snd, made by tools/voices.py).
// "all": five voices (hearing variety); "staff": the café staff's voice only.
export function spokenLines() {
  const out = new Map();
  const add = (text, set) => { if (text && !out.has(text)) out.set(text, set); };
  SOUNDS.forEach((s) => { add(s.a.say, "all"); add(s.b.say, "all"); });
  KANA.forEach((k) => add(k.say, "all"));
  PHRASES.forEach((p) => add(p.say, "all"));
  const slotIds = {};
  CAFE.forEach((t) => { if (t.slot) slotIds[t.slot] = t.want; });
  const combos = [{}];
  for (const [slot, ids] of Object.entries(slotIds)) {
    const next = [];
    combos.forEach((c) => ids.forEach((id) => next.push({ ...c, [slot]: id })));
    combos.push(...next);
  }
  CAFE.forEach((t) => {
    combos.forEach((c) => { if ((t.say.match(/\{(\w+)\}/g) || []).every((m) => c[m.slice(1, -1)])) add(fill(t.say, c), "staff"); });
    add(t.retry, "staff");
    if (t.want.length) add("……" + byId[t.want[0]].jp + "？", "staff");
    if (t.slot === "drink") t.want.forEach((id) => add(byId[id].jp + "をください、ですね。", "staff"));
  });
  return [...out].map(([text, set]) => ({ text, set }));
}
