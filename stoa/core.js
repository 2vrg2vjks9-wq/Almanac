// Stoa — the logic behind the three coaches, kept free of the page so it can be tested:
// node stoa/tools/test.mjs
// Trainer: a full-body A/B programme with double progression, a weekly cardio target, autoregulation from the
// morning check-in. Orthomolecular: "test, don't guess" — lab results read against conservative ranges, a
// supplement stack checked against EU upper limits and known interactions, food first. Business coach: a
// 12-week plan with lead measures, and the FIRE maths (FI number, years to FI, the levers).
// Nothing here is medical or financial advice; the page says so where it matters.

// ---------- dates ----------
export const pad = (n) => String(n).padStart(2, "0");
export const dayKey = (d = new Date()) => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
export const parseDay = (k) => { const [y, m, d] = k.split("-").map(Number); return new Date(y, m - 1, d); };
export const addDays = (k, n) => { const d = parseDay(k); d.setDate(d.getDate() + n); return dayKey(d); };
export const weekKey = (k) => { const d = parseDay(k); return addDays(k, -((d.getDay() + 6) % 7)); }; // Monday
export const weekdayOf = (k) => (parseDay(k).getDay() + 6) % 7; // 0 = Monday
export const monthKey = (k) => k.slice(0, 7);
export const daysBetween = (a, b) => Math.round((parseDay(b) - parseDay(a)) / 864e5);

// ---------- Trainer ----------
// Each movement pattern has one exercise per kit. Bodyweight ones climb through levels instead of adding weight.
export const EQUIP = { gym: "Gym", home: "Dumbbells + pull-up bar", bw: "Bodyweight only" };
export const GOALS = {
  strength: { name: "Strength & muscle", reps: [6, 10], acc: [10, 15], z2: 120 },
  fit: { name: "Fitness & endurance", reps: [8, 12], acc: [12, 15], z2: 180 },
  lean: { name: "Leaner & healthier", reps: [8, 12], acc: [12, 15], z2: 150 },
};
export const SPORTS = { none: "None", board: "Wing, kite or windsurf", surf: "Surfing", run: "Running", bike: "Cycling" };

export const EX = {
  squat: { gym: "Back squat", home: "Goblet squat", bw: ["Bodyweight squat", "Split squat", "Bulgarian split squat", "Shrimp squat"], cue: "Brace, sit between the hips, knees track over toes." },
  hinge: { gym: "Romanian deadlift", home: "Dumbbell Romanian deadlift", bw: ["Glute bridge", "Single-leg glute bridge", "Single-leg Romanian deadlift", "Nordic curl lowering"], cue: "Hips back, flat back, feel the hamstrings." },
  hpush: { gym: "Bench press", home: "Dumbbell floor press", bw: ["Incline push-up", "Push-up", "Feet-raised push-up", "Archer push-up"], cue: "Shoulder blades back, elbows about 45°." },
  hpull: { gym: "Seated cable row", home: "One-arm dumbbell row", bw: ["Inverted row, knees bent", "Inverted row", "Inverted row, feet raised", "Archer row"], cue: "Lead with the elbow, pause at the ribs." },
  vpush: { gym: "Overhead press", home: "Dumbbell shoulder press", bw: ["Pike push-up", "Feet-raised pike push-up", "Wall handstand hold", "Wall handstand push-up"], cue: "Ribs down, press up and slightly back." },
  vpull: { gym: "Lat pulldown", home: "Chin-up (band if needed)", bw: ["Chin-up lowering", "Chin-up", "Pull-up", "Weighted-bag pull-up"], cue: "Chest up, pull elbows to the pockets." },
  single: { gym: "Bulgarian split squat", home: "Dumbbell reverse lunge", bw: ["Reverse lunge", "Step-up", "Skater squat", "Pistol to box"], cue: "Most weight on the front foot, slow down." },
  core: { gym: "Pallof press", home: "Dead bug", bw: ["Dead bug", "Reverse crunch", "Hanging knee raise", "Hanging leg raise"], cue: "Slow and controlled; breathe out on the effort.", acc: true },
  carry: { gym: "Farmer carry", home: "Suitcase carry", bw: ["Dead hang", "Dead hang", "Active hang", "One-arm hang shifts"], cue: "Tall posture, grip hard, walk slowly.", acc: true, sec: true },
};
// Two prehab moves per sport, added in sessions with time to spare (45 minutes or more).
export const PREHAB = {
  board: [["Dead hang", "Grip and shoulders for long sessions on the bar or boom.", true], ["Copenhagen plank", "Inner thighs: protects groin and knees in the straps.", true]],
  surf: [["Prone Y-T-W raises", "Upper back and rotator cuff for paddling.", false], ["Pop-up drill", "Fast, clean pop-ups from the floor.", false]],
  run: [["Single-leg calf raise", "Achilles and calves take most running load.", false], ["Copenhagen plank", "Hips and groin stability.", true]],
  bike: [["Back extension", "Balances hours bent over the bars.", false], ["Couch stretch", "Opens hip flexors that shorten on the bike.", true]],
};
export const DAYS = { A: ["squat", "hpush", "hpull", "core"], B: ["hinge", "vpush", "vpull", "single", "carry"] };

export function exName(p, eq, level) { const e = EX[p][eq]; return Array.isArray(e) ? e[Math.min(level || 0, e.length - 1)] : e; }

// Today's lifting session: which exercises, how many sets, which reps and weight to aim for.
// tr = settings, logs = all logs, easy = true after a bad night (one set less, stop further from failure).
export function session(tr, logs, day, easy) {
  const g = GOALS[tr.goal] || GOALS.strength, sets = tr.mins <= 30 ? 2 : 3;
  let list = DAYS[day].slice();
  if (tr.mins <= 30) list = list.filter((p) => !EX[p].acc);
  const out = list.map((p) => {
    const acc = !!EX[p].acc, range = EX[p].sec ? [20, 40] : acc ? g.acc : g.reps;
    const t = target(p, tr, logs, range);
    return { p, name: exName(p, tr.eq, t.level), cue: EX[p].cue, sets: Math.max(1, sets - (easy ? 1 : 0)), range, sec: !!EX[p].sec, ...t };
  });
  if (tr.mins >= 45 && PREHAB[tr.sport] && day === "B") PREHAB[tr.sport].forEach(([name, cue, sec], i) =>
    out.push({ p: "pre" + i, name, cue, sets: 2, range: sec ? [20, 40] : [10, 15], sec, w: 0, level: 0, note: "", prehab: true }));
  return out;
}

export function lastSets(logs, p) {
  for (let i = logs.length - 1; i >= 0; i--) { const l = logs[i]; if (l.type === "lift" && l.sets && l.sets[p] && l.sets[p].length) return l.sets[p]; }
  return null;
}
// Double progression: when every set reached the top of the range, add weight (or move up a level)
// and start again at the bottom; otherwise keep the weight and add a rep. Two misses below the range in a row: drop 10%.
export function target(p, tr, logs, range) {
  const t = progress(p, tr, logs, range), last = lastSets(logs, p);
  // reps to aim for: the bottom of the range after a step up, otherwise one more than last time's best
  t.reps = t.up || !last ? range[0] : Math.min(range[1], Math.max(range[0], Math.max(...last.map((s) => +s.r || 0)) + 1));
  return t;
}
function progress(p, tr, logs, range) {
  const lvl = (tr.levels && tr.levels[p]) || 0, step = tr.eq === "gym" ? 2.5 : 2;
  const hist = logs.filter((l) => l.type === "lift" && l.sets && l.sets[p] && l.sets[p].length);
  const last = hist.length ? hist[hist.length - 1].sets[p] : null;
  const bw = tr.eq === "bw" || EX[p].sec;
  if (!last && EX[p].sec) return { w: 0, level: lvl, note: "Pick a weight you can hold for " + range[0] + "–" + range[1] + " seconds." };
  if (!last) return { w: 0, level: lvl, note: bw ? "Find a level you can do for " + range[0] + "+ clean reps." : "Start light: leave 2–3 reps in the tank." };
  const w = Math.max(...last.map((s) => +s.w || 0)), all = last.every((s) => +s.r >= range[1]);
  const miss = (sets) => sets.some((s) => +s.r < range[0]);
  const prev = hist.length > 1 ? hist[hist.length - 2].sets[p] : null;
  if (all) {
    if (bw && !EX[p].sec) return { w, level: lvl + 1, up: "level", note: "Level up: every set hit " + range[1] + "." };
    if (EX[p].sec) return { w, level: lvl, note: "Hold longer than last time, or add weight." };
    if (!w) return { w, level: lvl, up: "weight", note: "Every set hit " + range[1] + ": slow the lowering or wear a backpack with " + step + " kg." };
    return { w: round(w + step), level: lvl, up: "weight", note: "+" + step + " kg: every set hit " + range[1] + "." };
  }
  if (miss(last) && prev && miss(prev)) {
    if (bw && lvl > 0) return { w, level: lvl - 1, up: "down", note: "Back one level and build up again." };
    return { w: round(w * 0.9), level: lvl, up: "down", note: "Two tough sessions: 10% lighter, build back up." };
  }
  return { w, level: lvl, note: "Same weight, one more rep per set than last time." };
}
const round = (x) => Math.round(x * 4) / 4;

// Next lifting day in the A/B rotation.
export function nextDay(logs) { for (let i = logs.length - 1; i >= 0; i--) if (logs[i].type === "lift") return logs[i].day === "A" ? "B" : "A"; return "A"; }

// Zone 2 heart rate from the Tanaka max-HR formula; the talk test is the check that needs no watch.
export function zone2(age) { if (!age) return null; const max = Math.round(208 - 0.7 * age); return { max, lo: Math.round(max * 0.6), hi: Math.round(max * 0.7) }; }

// Every 6th week of the programme is lighter.
export function deload(tr, today) { if (!tr.start) return false; const w = Math.floor(daysBetween(tr.start, today) / 7); return w > 0 && (w + 1) % 6 === 0; }

// Autoregulation: a short night or flat energy turns a hard day into an easy one.
export function easyDay(ci) { return !!ci && ((ci.sleep && ci.sleep < 6) || (ci.energy && ci.energy <= 2)); }

// ---------- Orthomolecular ----------
// EU tolerable upper intake levels for adults (EFSA; B6 2023, selenium 2023, iron "safe level" 2024),
// total from supplements unless marked. "none" = no EU limit set; a US limit or practical ceiling is noted.
export const NUTR = {
  vitd: { name: "Vitamin D3", unit: "µg", ul: 100, alt: { IU: 0.025 }, fat: true, slot: "am", why: "Bones, muscle, immunity; low in Dutch winters.", ev: "strong" },
  vitk2: { name: "Vitamin K2", unit: "µg", ul: null, fat: true, slot: "am", why: "Often paired with D; evidence for extra benefit is limited.", ev: "weak", meds: "anticoag" },
  b12: { name: "Vitamin B12", unit: "µg", ul: null, slot: "am", why: "Needed if you eat little or no animal food, or take metformin / acid blockers.", ev: "strong" },
  folate: { name: "Folic acid", unit: "µg", ul: 1000, slot: "am", why: "Mainly before and in early pregnancy.", ev: "strong" },
  b6: { name: "Vitamin B6", unit: "mg", ul: 12, slot: "am", why: "Rarely short; high doses over time can damage nerves.", ev: "weak" },
  niacin: { name: "Niacin (nicotinic acid)", unit: "mg", ul: 10, slot: "am", why: "Flushing and liver strain at high doses.", ev: "weak" },
  vitc: { name: "Vitamin C", unit: "mg", ul: null, us: 2000, slot: "am", why: "Easy to get from food; large doses raise kidney-stone risk in men.", ev: "moderate" },
  vita: { name: "Vitamin A (retinol)", unit: "µg", ul: 3000, fat: true, slot: "am", why: "Liver and bone harm in excess; avoid high doses in pregnancy.", ev: "moderate" },
  vite: { name: "Vitamin E", unit: "mg", ul: 300, fat: true, slot: "am", why: "No benefit shown for healthy people taking extra.", ev: "weak" },
  mg: { name: "Magnesium", unit: "mg", ul: 250, slot: "pm", why: "Some evidence for sleep and cramps; the limit is for supplements only.", ev: "moderate" },
  zinc: { name: "Zinc", unit: "mg", ul: 25, slot: "pm", why: "Long use above 25 mg can cause copper deficiency.", ev: "moderate" },
  iron: { name: "Iron", unit: "mg", ul: 40, slot: "am", why: "Only when a blood test shows low ferritin, with your GP.", ev: "strong" },
  calcium: { name: "Calcium", unit: "mg", ul: 2500, slot: "pm", why: "Food first (dairy, tofu, greens); supplements only if intake is low.", ev: "moderate" },
  selenium: { name: "Selenium", unit: "µg", ul: 255, slot: "am", why: "Narrow gap between enough and too much.", ev: "weak" },
  iodine: { name: "Iodine", unit: "µg", ul: 600, slot: "am", why: "Dutch bread salt covers most people.", ev: "moderate" },
  copper: { name: "Copper", unit: "mg", ul: 5, slot: "am", why: "Only to balance long-term high zinc.", ev: "weak" },
  omega3: { name: "Omega-3 (EPA+DHA)", unit: "mg", ul: 5000, fat: true, slot: "am", why: "If you eat oily fish less than twice a week.", ev: "moderate", meds: "anticoag", over: 3000 },
  creatine: { name: "Creatine monohydrate", unit: "g", ul: null, cap: 5, slot: "am", why: "Strength, muscle and maybe brain; 3–5 g a day is well studied.", ev: "strong" },
  other: { name: "Other", unit: "", ul: null, slot: "am", why: "Stoa has no limit for this one: ask a pharmacist.", ev: "" },
};
export const SLOTS = { am: "Breakfast", noon: "Lunch", pm: "Evening" };

export function toBase(n, dose, unit) { const N = NUTR[n]; if (!N || !unit || unit === N.unit) return +dose || 0; return (+dose || 0) * ((N.alt && N.alt[unit]) || 1); }

// Check a stack: totals against limits, timing clashes and medicine flags. Returns [{level, text}], worst first.
export function checkStack(stack, profile = {}) {
  const out = [], tot = {}, meds = profile.meds || {};
  stack.forEach((s) => { tot[s.n] = (tot[s.n] || 0) + toBase(s.n, s.dose, s.unit); });
  for (const [n, v] of Object.entries(tot)) {
    const N = NUTR[n]; if (!N || n === "other") continue;
    if (N.ul && v > N.ul) out.push({ level: "stop", n, text: N.name + ": " + fmt(v) + " " + N.unit + " is above the EU upper limit of " + N.ul + " " + N.unit + "." });
    else if (N.ul && v >= N.ul * 0.8) out.push({ level: "warn", n, text: N.name + ": " + fmt(v) + " " + N.unit + " is at or near the EU limit of " + N.ul + " " + N.unit + " — food adds more." });
    if (N.us && v > N.us) out.push({ level: "stop", n, text: N.name + ": above " + N.us + " " + N.unit + " (the US upper limit)." });
    if (N.cap && v > N.cap) out.push({ level: "warn", n, text: N.name + ": more than " + N.cap + " " + N.unit + " a day adds nothing proven." });
    if (N.over && v > N.over && meds.anticoag) out.push({ level: "stop", n, text: N.name + " above 3 g with blood thinners: ask your doctor first." });
    if (N.meds === "anticoag" && meds.anticoag && n === "vitk2") out.push({ level: "stop", n, text: "Vitamin K changes how blood thinners like acenocoumarol and warfarin work: only with your doctor." });
  }
  const at = (n) => new Set(stack.filter((s) => s.n === n).map((s) => s.slot));
  const clash = (a, b) => [...at(a)].some((x) => at(b).has(x));
  if (clash("iron", "calcium")) out.push({ level: "warn", n: "iron", text: "Iron and calcium in the same meal: calcium blocks iron. Split them." });
  if (clash("iron", "zinc")) out.push({ level: "warn", n: "iron", text: "Iron and zinc compete: take them at different meals." });
  if (clash("zinc", "calcium")) out.push({ level: "info", n: "zinc", text: "Zinc absorbs better away from calcium." });
  if (at("iron").size) out.push({ level: "info", n: "iron", text: "Take iron with vitamin C or fruit, away from coffee and tea." });
  if ((tot.zinc || 0) >= 25 && !tot.copper) out.push({ level: "info", n: "zinc", text: "25 mg+ zinc for months: ask about adding 1–2 mg copper." });
  if (tot.vita && profile.pregnant) out.push({ level: "stop", n: "vita", text: "Vitamin A supplements are not advised in pregnancy." });
  if (meds.thyroid && (tot.calcium || tot.iron || tot.mg)) out.push({ level: "warn", n: "thyroid", text: "Thyroid medicine: take calcium, iron and magnesium at least 4 hours apart from it." });
  if (meds.antibiotic && (tot.calcium || tot.iron || tot.mg || tot.zinc)) out.push({ level: "warn", n: "antibiotic", text: "Some antibiotics bind minerals: check the leaflet or ask the pharmacist about spacing." });
  if (stack.some((s) => s.n === "other") && (meds.anticoag || meds.thyroid || meds.other)) out.push({ level: "warn", n: "other", text: "Herbal products (St John's wort, ashwagandha, turmeric…) can interact with medicines: ask the pharmacist." });
  const order = { stop: 0, warn: 1, info: 2 };
  return out.sort((a, b) => order[a.level] - order[b.level]);
}
const fmt = (v) => (Math.round(v * 10) / 10).toString();

// Blood tests. Bands are [upper bound, level, text]; values are adult reference points used by Dutch labs and
// guidelines. Anything marked "gp" is a reason to talk to your GP, not to self-treat.
export const LABS = {
  vitd: { name: "Vitamin D (25-OH)", unit: "nmol/L", bands: [[30, "low", "Deficient"], [50, "low", "Below the 50 the Health Council aims for"], [125, "ok", "Good"], [Infinity, "high", "High: stop extra D and tell your GP"]], low: "D3 10–25 µg (400–1000 IU) a day, Oct–Mar, with a meal containing fat; retest in 3 months." },
  b12: { name: "Vitamin B12", unit: "pmol/L", bands: [[148, "gp", "Low: see your GP"], [220, "low", "Grey zone: ask for an MMA test"], [Infinity, "ok", "Good"]], low: "More fish, eggs, dairy, or B12 (e.g. 25–100 µg a day) if you eat plant-based." },
  ferritin: { name: "Ferritin", unit: "µg/L", sex: true, bands: [[30, "gp", "Low iron stores: see your GP to find the cause"], [300, "ok", "Good"], [Infinity, "gp", "High: ask your GP (inflammation or iron overload)"]], bandsF: [[30, "gp", "Low iron stores: see your GP to find the cause"], [200, "ok", "Good"], [Infinity, "gp", "High: ask your GP"]], low: "Don't start iron on your own: your GP checks why it's low first." },
  folate: { name: "Folate", unit: "nmol/L", bands: [[7, "low", "Low"], [Infinity, "ok", "Good"]], low: "Greens, legumes and whole grains every day." },
  hba1c: { name: "HbA1c", unit: "mmol/mol", bands: [[42, "ok", "Normal"], [48, "low", "Raised (prediabetes range)"], [Infinity, "gp", "Diabetes range: see your GP"]], low: "Walk after meals, strength training, more fibre, fewer sugary drinks." },
  glucose: { name: "Fasting glucose", unit: "mmol/L", bands: [[6.1, "ok", "Normal"], [7, "low", "Raised"], [Infinity, "gp", "High: see your GP"]], low: "Walk after meals, strength training, more fibre." },
  omega3: { name: "Omega-3 index", unit: "%", bands: [[4, "low", "Low"], [8, "mid", "Intermediate"], [Infinity, "ok", "Target reached"]], low: "Oily fish twice a week, or 1–2 g EPA+DHA (fish or algae oil); retest in 4 months." },
  ldl: { name: "LDL cholesterol", unit: "mmol/L", bands: [[3, "ok", "In range for low risk"], [4.9, "low", "Raised: diet, exercise, recheck"], [Infinity, "gp", "High: see your GP"]], low: "More fibre (oats, legumes), fewer saturated fats, regular cardio." },
  crp: { name: "hs-CRP", unit: "mg/L", bands: [[1, "ok", "Low inflammation"], [3, "mid", "Average"], [10, "low", "Raised"], [Infinity, "gp", "Very high: often an infection; retest when well"]], low: "Sleep, movement, less alcohol, waist down; retest when not ill." },
  tsh: { name: "TSH", unit: "mU/L", bands: [[0.4, "gp", "Low: see your GP"], [4, "ok", "Normal"], [Infinity, "gp", "High: see your GP"]], low: "" },
  mg: { name: "Magnesium (serum)", unit: "mmol/L", bands: [[0.7, "low", "Low"], [1.05, "ok", "Normal"], [Infinity, "gp", "High: see your GP"]], low: "Nuts, seeds, legumes, whole grains; serum shows only a small part of your stores." },
};
export function readLab(id, v, sex) {
  const L = LABS[id]; if (!L || v === "" || v == null || isNaN(+v)) return null;
  const bands = sex === "f" && L.bandsF ? L.bandsF : L.bands;
  const b = bands.find(([max]) => +v < max);
  return { level: b[1], text: b[2], action: b[1] === "ok" ? "" : L.low };
}

// Food first: daily ticks and a weekly variety count. Protein portions are about 25–30 g each, 1.6 g/kg for training.
export function proteinPortions(kg) { return Math.max(3, Math.min(6, Math.round(((+kg || 75) * 1.6) / 30))); }
export const FOOD = [
  { id: "veg", name: "Vegetables", hint: "2 big handfuls (250 g)", n: 2 },
  { id: "fruit", name: "Fruit", hint: "2 pieces", n: 2 },
  { id: "ferm", name: "Fermented", hint: "yoghurt, kefir, sauerkraut, kimchi", n: 1 },
  { id: "nuts", name: "Nuts or seeds", hint: "a small handful", n: 1 },
];
export const PLANTS = ["spinach", "broccoli", "kale", "carrot", "beetroot", "onion", "garlic", "leek", "tomato", "pepper", "courgette", "cucumber", "lettuce", "cabbage", "mushrooms", "sweet potato", "potato", "apple", "pear", "banana", "orange", "berries", "kiwi", "grapes", "lentils", "chickpeas", "black beans", "oats", "brown rice", "quinoa", "rye bread", "buckwheat", "walnuts", "almonds", "peanuts", "flaxseed", "chia", "pumpkin seeds", "sunflower seeds", "olive oil", "ginger", "turmeric", "parsley", "basil", "coriander", "avocado", "peas", "edamame", "tofu", "cauliflower", "fennel", "celery", "radish", "rocket", "dark chocolate", "coffee", "green tea"];
export function plantKey(s) { return String(s || "").trim().toLowerCase().replace(/\s+/g, " ").slice(0, 30); }

// ---------- Business coach: FIRE ----------
// fi = spend / swr. Monthly compounding at a real return; contributions at the end of each month.
export function fiNumber(spendYear, swr) { return swr > 0 ? spendYear / swr : Infinity; }
export function monthsToFI(nw, saveMonth, spendYear, r, swr) {
  const goal = fiNumber(spendYear, swr), m = Math.pow(1 + r, 1 / 12) - 1;
  if (nw >= goal) return 0;
  let v = nw;
  for (let i = 1; i <= 1200; i++) { v = v * (1 + m) + saveMonth; if (v >= goal) return i; }
  return Infinity;
}
export function savingsRate(income, spend) { return income > 0 ? (income - spend) / income : 0; }
export function coastFI(spendYear, swr, r, years) { return fiNumber(spendYear, swr) / Math.pow(1 + r, years); }
// The levers the coach talks about: what a change does to the FI date, in months gained.
export function levers(m) {
  const base = monthsToFI(m.nw, m.income - m.spend, m.spend * 12, m.ret, m.swr);
  const f = (o) => { const x = { ...m, ...o }; const t = monthsToFI(x.nw, x.income - x.spend, (o.fiSpend ?? x.spend) * 12, x.ret, x.swr); return base === Infinity && t === Infinity ? 0 : base - t; };
  return [
    { id: "spend", text: "Spend €100 a month less", gain: f({ spend: m.spend - 100 }) },
    { id: "earn", text: "Earn €500 a month more", gain: f({ income: m.income + 500 }) },
    { id: "ret", text: "Returns 1% lower", gain: f({ ret: m.ret - 0.01 }) },
  ];
}
export function fiPlan(m) {
  const spendYear = (m.fiSpend || m.spend) * 12, goal = fiNumber(spendYear, m.swr), save = m.income - m.spend;
  const months = monthsToFI(m.nw, save, spendYear, m.ret, m.swr);
  return { goal, save, rate: savingsRate(m.income, m.spend), months, progress: goal > 0 ? Math.min(1, m.nw / goal) : 0 };
}

// ---------- Business coach: 12-week plan ----------
export function cycleWeek(cycle, today) { if (!cycle || !cycle.start) return 0; return Math.floor(daysBetween(cycle.start, today) / 7) + 1; }
export function leads(cycle) { return cycle && cycle.goals ? cycle.goals.flatMap((g) => g.leads.map((l) => ({ ...l, goal: g.id }))) : []; }
// Execution score: share of the planned weekly actions done (capped per action). 85% is the bar.
export function execScore(cycle, ticks) {
  const ls = leads(cycle), want = ls.reduce((n, l) => n + (+l.perWeek || 0), 0);
  if (!want) return null;
  const got = ls.reduce((n, l) => n + Math.min(+l.perWeek || 0, (ticks && ticks[l.id]) || 0), 0);
  return got / want;
}
// The lead action furthest behind this week.
export function nextLead(cycle, ticks) {
  const ls = leads(cycle).filter((l) => +l.perWeek > 0).map((l) => ({ ...l, done: (ticks && ticks[l.id]) || 0 }));
  const open = ls.filter((l) => l.done < l.perWeek).sort((a, b) => a.done / a.perWeek - b.done / b.perWeek);
  return open[0] || null;
}

// ---------- One weekly scorecard, used by Today, the coach tabs and the Week review ----------
export function weekStats(st, today) {
  const wk = weekKey(today), inWeek = (d) => d >= wk && d <= addDays(wk, 6);
  const tr = st.train || {}, logs = st.logs || [];
  const lifts = logs.filter((l) => l.type === "lift" && inWeek(l.d)).length;
  const cardio = logs.filter((l) => l.type === "cardio" && inWeek(l.d)).reduce((n, l) => n + (+l.mins || 0), 0);
  const intervals = logs.some((l) => l.type === "cardio" && l.kind === "int" && inWeek(l.d));
  const w = (st.weekly || {})[wk] || {};
  const stack = st.stack || [];
  let due = 0, taken = 0;
  for (let i = 0; i < 7; i++) { const d = addDays(wk, i); if (d > today) break; due += stack.length; taken += ((st.taken || {})[d] || []).filter((id) => stack.some((s) => s.id === id)).length; }
  const prot = proteinPortions(st.profile && st.profile.weight);
  let protDays = 0; for (let i = 0; i < 7; i++) { const f = (st.food || {})[addDays(wk, i)]; if (f && (f.prot || 0) >= prot) protDays++; }
  const cyc = st.grow && st.grow.cycle, ticks = ((st.grow && st.grow.ticks) || {})[wk] || {};
  const sleeps = []; for (let i = 0; i < 7; i++) { const c = (st.checkins || {})[addDays(wk, i)]; if (c && c.sleep) sleeps.push(+c.sleep); }
  return {
    week: wk,
    lifts, liftsPlan: (tr.days || []).length, cardio, cardioPlan: (GOALS[tr.goal] || GOALS.strength).z2, intervals,
    plants: (w.plants || []).length, fish: w.fish || 0, drinks: w.drinks || 0,
    pills: due ? taken / due : null, protDays,
    exec: execScore(cyc, ticks),
    sleep: sleeps.length ? sleeps.reduce((a, b) => a + b, 0) / sleeps.length : null,
  };
}

// The text that goes to Claude when the owner asks a coach: only what the coach needs, no names.
export function coachContext(st, coach, today) {
  const s = weekStats(st, today), p = st.profile || {}, tr = st.train || {}, L = [];
  L.push("Week of " + s.week + ". Today " + today + ".");
  if (p.age || p.weight) L.push("Profile: " + [p.age && p.age + " years", p.sex === "f" ? "female" : p.sex === "m" ? "male" : "", p.weight && p.weight + " kg", p.height && p.height + " cm"].filter(Boolean).join(", ") + ".");
  if (s.sleep) L.push("Average sleep this week: " + s.sleep.toFixed(1) + " h.");
  if (coach === "trainer") {
    L.push("Programme: " + (GOALS[tr.goal] || GOALS.strength).name + ", " + (tr.days || []).length + " days a week, " + tr.mins + " min, kit: " + EQUIP[tr.eq] + ", sport: " + SPORTS[tr.sport || "none"] + ".");
    L.push("This week: " + s.lifts + "/" + s.liftsPlan + " strength sessions, " + s.cardio + "/" + s.cardioPlan + " cardio minutes" + (s.intervals ? ", intervals done" : "") + ".");
    const recent = (st.logs || []).filter((l) => l.type === "lift").slice(-3);
    recent.forEach((l) => L.push("Session " + l.d + " (" + l.day + "): " + Object.entries(l.sets || {}).map(([k, v]) => k + " " + v.map((x) => (x.w ? x.w + "kg×" : "") + x.r).join(",")).join("; ")));
    const b = st.bench || []; if (b.length) L.push("Benchmarks, latest " + b[b.length - 1].d + ": " + JSON.stringify(b[b.length - 1].v));
  }
  if (coach === "ortho") {
    L.push("Supplements: " + ((st.stack || []).map((x) => (x.n === "other" ? "other: " + x.name : NUTR[x.n].name) + " " + x.dose + " " + (x.unit || NUTR[x.n].unit) + " at " + SLOTS[x.slot]).join("; ") || "none") + ".");
    const meds = Object.entries(p.meds || {}).filter(([, v]) => v).map(([k]) => k); if (meds.length) L.push("Takes medicines: " + meds.join(", ") + ".");
    const latest = {}; (st.labs || []).forEach((l) => { latest[l.id] = l; });
    Object.values(latest).forEach((l) => L.push("Lab " + LABS[l.id].name + " " + l.v + " " + LABS[l.id].unit + " (" + l.d + ")."));
    L.push("This week: " + s.plants + " different plants, oily fish " + s.fish + "×, protein target hit on " + s.protDays + " days, " + s.drinks + " alcoholic drinks" + (s.pills != null ? ", supplements taken " + Math.round(s.pills * 100) + "%" : "") + ".");
  }
  if (coach === "business") {
    const m = st.money || {};
    if (m.income) { const f = fiPlan(m); L.push("Money (monthly): net income €" + m.income + ", spending €" + m.spend + ", invested net worth €" + m.nw + ", savings rate " + Math.round(f.rate * 100) + "%, FI number €" + Math.round(f.goal) + " at " + (m.swr * 100).toFixed(1) + "% withdrawal, " + (f.months === Infinity ? "no FI date at this rate" : "FI in " + (f.months / 12).toFixed(1) + " years") + "."); }
    const c = st.grow && st.grow.cycle;
    if (c) { L.push("12-week plan, week " + cycleWeek(c, today) + ":"); c.goals.forEach((g) => L.push("Goal: " + g.text + (g.lag ? " (result: " + g.lag + ")" : "") + ". Weekly actions: " + g.leads.map((l) => l.text + " ×" + l.perWeek + " (done " + ((((st.grow.ticks || {})[s.week] || {})[l.id]) || 0) + ")").join(", "))); }
    if (s.exec != null) L.push("Execution this week: " + Math.round(s.exec * 100) + "%.");
    const r = (st.reviews || []).slice(-2); r.forEach((x) => L.push("Review " + x.w + ": wins: " + x.wins + " / lesson: " + x.lesson + " / next bet: " + x.bet));
  }
  return L.join("\n").slice(0, 3000);
}

// ---------- Coach notes: one short, sourced idea a day per coach ----------
export const NOTES = {
  trainer: [
    "Consistency beats the perfect programme: 2–3 full-body sessions a week build most of the strength you'll ever need.",
    "Progressive overload is the engine: a rep or a little weight more than last time, week after week.",
    "Stop most sets with 1–3 reps left. Grinding to failure costs recovery for little extra gain.",
    "Zone 2 is the pace where you can still talk in full sentences. About 150 minutes a week lifts your aerobic base.",
    "One hard interval session a week (4×4 minutes, 3 minutes easy between) is a strong lever on VO₂max.",
    "Muscle is built while you sleep: under 6 hours, cut a set rather than push through.",
    "Grip strength and leg power are among the best predictors of healthy ageing. Carry heavy things.",
    "Walking after a meal flattens the blood-sugar spike. Ten minutes is enough.",
    "Pain that changes how you move is a stop sign: swap the exercise and see a physio if it lasts.",
    "Every 6th week lighter lets joints and tendons catch up with muscles.",
  ],
  ortho: [
    "Test, don't guess: a blood test tells you which supplement is worth taking. Most aren't.",
    "In the Netherlands, vitamin D is the one many people need in winter: the sun is too low from October to March.",
    "More is not better: fat-soluble vitamins (A, D, E, K) build up in the body.",
    "30 different plants a week feeds a more varied gut flora. Herbs, nuts and seeds count.",
    "Oily fish twice a week (salmon, mackerel, herring, sardines) covers omega-3 for most people.",
    "Protein spread over 3–4 meals, each 25–30 g, helps muscle repair more than one big meal.",
    "Creatine is one of the best-studied supplements: 3–5 g a day, any time, no loading needed.",
    "Iron is the supplement to never take on a hunch: too much harms, and low iron has a cause to find.",
    "Coffee and tea block iron from a meal. Leave an hour between them.",
    "Alcohol is the one thing the Health Council says: less is better, none is best.",
  ],
  business: [
    "Your savings rate decides your FI date far more than your returns do, especially in the first ten years.",
    "Earning more has no ceiling; spending less does. Early on, cut the big three: housing, transport, food.",
    "Lead measures you control (pitches sent, hours of deep work) predict the results you don't control.",
    "Twelve weeks is long enough to finish something and short enough to feel urgent.",
    "85% execution on the plan is a win. Perfection is not the standard; showing up is.",
    "One big bet a week: the single action that would make everything else easier.",
    "A 3.5% withdrawal rate is a safer starting point than 4% when retirement may last 50 years.",
    "Coast FI: once your investments would grow to your FI number alone, every extra euro buys freedom, not survival.",
    "Low-cost, broad index funds held for decades beat most attempts to be clever.",
    "Review every week: what moved the needle, what didn't, what you'll stop doing.",
  ],
};
export function noteOfDay(coach, today) { const a = NOTES[coach]; return a[(daysBetween("2026-01-01", today) % a.length + a.length) % a.length]; }

// ---------- Storage defaults ----------
export function fresh() {
  return {
    v: 1, setup: false,
    profile: { age: "", sex: "", weight: "", height: "", meds: {}, pregnant: false },
    train: { days: [0, 2, 4], mins: 45, eq: "gym", goal: "strength", sport: "none", start: "", levels: {} },
    logs: [], bench: [], checkins: {},
    labs: [], stack: [], taken: {}, food: {}, weekly: {},
    money: { income: 0, spend: 0, nw: 0, fiSpend: 0, ret: 0.05, swr: 0.035, months: [] },
    grow: { cycle: null, ticks: {} },
    reviews: [], proof: "", asks: { d: "", n: 0 },
  };
}
