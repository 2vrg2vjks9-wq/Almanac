// Cloudflare Pages Function: POST /api/hanasu
// Hanasu's conversation partner: Claude plays café staff in Japanese only, using words the learner knows
// (plus at most one new one), asking yes/no and either/or questions and saying a wrong answer back the
// right way instead of correcting. One short turn per request.
// Low cost by design (the owner's limit is about 5 euro a month): Haiku, a short prompt, 300 tokens out,
// and the app stops at 80 turns a day.
// Optional: without ANTHROPIC_API_KEY or RADAR_AUTH it answers 404 and the app uses its script.
// Only requests signed with the proof key from Radar's passphrase get through (authorised(), as in /api/note).
// Claude's reply is untrusted text: the app shows it with textContent and keeps only known picture ids.
import { authorised } from "./note.js";

const API = "https://api.anthropic.com/v1/messages";
const MODEL = "claude-haiku-5-5";
const PRICE = { input: 0.10 / 1e6, output: 0.50 / 1e6 }; // USD

// The pictures the app has, with what each shows, so Claude can hold up props.
const PICS = {
  staff: "the café staff member", coffee: "coffee", tea: "green tea", water: "water", hot: "hot (drink)", ice: "iced (drink)",
  give: "handing something over", yum: "delicious", maru: "yes / correct", batsu: "no / wrong", wave: "hello", bow: "thank you (bowing)",
  please: "please", hand: "excuse me (raising a hand)", onigiri: "rice ball", candy: "candy", beer: "beer", chopsticks: "chopsticks",
  rain: "rain", umbrella: "umbrella", dog: "dog", child: "child", house: "house", station: "station", sea: "sea", tree: "tree",
  shoe: "shoes", bug: "caterpillar", building: "building", bridge: "bridge", woman: "woman", grandma: "grandmother", no: "no (gesture)", talk: "talking",
};

export async function onRequestPost({ request, env }) {
  if (!env.ANTHROPIC_API_KEY || !env.RADAR_AUTH) return json({ error: "not set up" }, 404);
  const raw = await request.text();
  if (raw.length > 12000) return json({ error: "too large" }, 413);
  if (!(await authorised(request, env, raw))) return json({ error: "not allowed" }, 401);

  let q;
  try { q = JSON.parse(raw); } catch (e) { return json({ error: "bad request" }, 400); }
  const said = clip(q.said, 120);
  if (!said) return json({ error: "bad request" }, 400);
  const known = (Array.isArray(q.known) ? q.known : []).slice(0, 200).map((w) => clip(w, 30)).filter(Boolean);
  const history = (Array.isArray(q.history) ? q.history : []).slice(-12)
    .map((h) => ({ who: h && h.who === "me" ? "me" : "staff", text: clip(h && h.text, 160) })).filter((h) => h.text);

  const system = "You are the friendly staff member of a small café in Kyoto, in a speaking practice app for a beginner learning Japanese. " +
    "Rules: speak ONLY Japanese, never English or romaji. Write in hiragana and katakana only, no kanji. One or two very short sentences per turn. " +
    "Use the learner's known words plus polite café phrases (いらっしゃいませ, ごちゅうもんは, ですね, どうぞ, ですか); introduce at most one new word per turn, and show it with a picture. " +
    "Ask yes/no or either/or questions (コーヒーですか、おちゃですか？) so the learner can answer with words they know. " +
    "If the learner's Japanese has a mistake, don't explain: say the correct version back naturally in \"recast\" (e.g. コーヒーをください、ですね。) and carry on. " +
    "Move the order along: greet, take the order, ask hot or iced, hand it over, ask if it's good, say goodbye; set done to true after the goodbye or after about 8 turns. " +
    "Stay in the café scene whatever the learner says. " +
    "Answer with only a JSON object: {\"say\": your line, \"recast\": \"\" or the learner's sentence said correctly, \"pics\": up to 3 picture ids for props, \"done\": true or false}. " +
    "Picture ids: " + JSON.stringify(PICS) + ".";
  const prompt = "Learner's known words: " + JSON.stringify(known) + "\n\nConversation so far:\n" +
    history.map((h) => (h.who === "me" ? "Learner: " : "Staff: ") + h.text).join("\n") + "\n\nThe learner just said: " + said;

  let res;
  try {
    res = await call(env.ANTHROPIC_API_KEY, { model: MODEL, max_tokens: 300, system, messages: [{ role: "user", content: prompt }] });
  } catch (e) {
    return json({ error: "Claude couldn't be reached (" + e.message + ")" }, 502);
  }
  if (res.stop_reason === "refusal") return json({ error: "declined" }, 502);
  const text = (res.content || []).filter((b) => b.type === "text").map((b) => b.text).join("\n");
  const a = text.indexOf("{"), b = text.lastIndexOf("}");
  let j = null;
  try { j = JSON.parse(text.slice(a, b + 1)); } catch (e) { /* below */ }
  if (!j || !clip(j.say, 160)) return json({ error: "no reply" }, 502);
  const u = res.usage || {};
  const cost = (u.input_tokens || 0) * PRICE.input + (u.output_tokens || 0) * PRICE.output;
  return json({
    say: clip(j.say, 160),
    recast: clip(j.recast, 120),
    pics: (Array.isArray(j.pics) ? j.pics : []).filter((p) => typeof p === "string" && PICS[p]).slice(0, 3),
    done: j.done === true,
    cost: Math.round(cost * 100000) / 100000,
  }, 200);
}

async function call(key, body) {
  const r = await fetch(API, {
    method: "POST",
    headers: { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

function clip(v, n) { return String(v == null ? "" : v).replace(/[\u0000-\u001f]/g, " ").trim().slice(0, n); }
function json(obj, status) {
  return new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
}
