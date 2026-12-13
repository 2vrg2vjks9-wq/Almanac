// Checks Stoa's logic: node stoa/tools/test.mjs
import * as C from "../core.js";

let fails = 0;
const ok = (c, msg) => { if (!c) { fails++; console.log("FAIL", msg); } };
const near = (a, b, e = 1e-6) => Math.abs(a - b) < e;

// dates: weeks start on Monday
ok(C.weekKey("2026-12-13") === "2026-12-07" && C.weekKey("2026-12-14") === "2026-12-14", "week starts Monday");
ok(C.weekdayOf("2026-12-14") === 0 && C.weekdayOf("2026-12-13") === 6, "weekday");
ok(C.addDays("2026-12-31", 1) === "2027-01-01", "addDays across years");

// every pattern has an exercise for every kit; bodyweight ones have levels
for (const [p, e] of Object.entries(C.EX)) for (const k of Object.keys(C.EQUIP)) ok(e[k] && (k !== "bw" || Array.isArray(e[k])), "exercise " + p + " " + k);
Object.values(C.DAYS).flat().forEach((p) => ok(C.EX[p], "day names unknown pattern " + p));

// sessions: 30 minutes drops accessories and uses 2 sets; prehab only on B with time
const tr = { ...C.fresh().train };
ok(C.session({ ...tr, mins: 30 }, [], "A").every((e) => !C.EX[e.p].acc && e.sets === 2), "30 min session");
ok(C.session({ ...tr, sport: "board" }, [], "B").filter((e) => e.prehab).length === 2, "prehab on B");
ok(!C.session({ ...tr, sport: "board" }, [], "A").some((e) => e.prehab), "no prehab on A");
ok(C.session(tr, [], "A", true).every((e) => e.sets === 2), "easy day drops a set");

// double progression
const lift = (p, sets) => ({ type: "lift", day: "A", d: "2026-12-01", sets: { [p]: sets } });
const R = C.GOALS.strength.reps;
let t = C.target("squat", tr, [lift("squat", [{ w: 60, r: 10 }, { w: 60, r: 10 }, { w: 60, r: 10 }])], R);
ok(t.w === 62.5 && t.up === "weight" && t.reps === 6, "add 2.5 kg at the top of the range, back to 6 reps");
t = C.target("squat", tr, [lift("squat", [{ w: 60, r: 8 }, { w: 60, r: 7 }, { w: 60, r: 7 }])], R);
ok(t.w === 60 && !t.up && t.reps === 9, "same weight inside the range, one rep more");
t = C.target("squat", tr, [lift("squat", [{ w: 60, r: 4 }]), lift("squat", [{ w: 60, r: 5 }])], R);
ok(t.w === 54 && t.up === "down", "two misses: 10% lighter");
t = C.target("hpush", { ...tr, eq: "bw", levels: { hpush: 1 } }, [lift("hpush", [{ w: 0, r: 10 }, { w: 0, r: 11 }])], R);
ok(t.level === 2 && C.exName("hpush", "bw", t.level) === "Feet-raised push-up", "bodyweight level up");
ok(C.nextDay([]) === "A" && C.nextDay([lift("squat", [])].map((l) => ({ ...l, day: "A" }))) === "B", "A/B rotation");
ok(C.easyDay({ sleep: 5 }) && C.easyDay({ energy: 2 }) && !C.easyDay({ sleep: 7, energy: 3 }), "easy day");
ok(!C.deload({ start: "2026-01-05" }, "2026-01-10") && C.deload({ start: "2026-01-05" }, "2026-02-09"), "6th week is lighter");
ok(C.zone2(40).max === 180 && C.zone2(40).lo === 108, "zone 2");

// stack checks
const chk = (stack, prof) => C.checkStack(stack.map((s, i) => ({ id: "x" + i, slot: "am", ...s })), prof);
ok(chk([{ n: "vitd", dose: 25, unit: "µg" }]).length === 0, "normal vitamin D is fine");
ok(chk([{ n: "vitd", dose: 5000, unit: "IU" }]).some((x) => x.level === "stop"), "5000 IU is over the EU limit");
ok(chk([{ n: "vitd", dose: 4000, unit: "IU" }]).some((x) => x.level === "warn"), "4000 IU = 100 µg is at the limit");
ok(chk([{ n: "b6", dose: 50, unit: "mg" }]).some((x) => x.level === "stop"), "B6 over 12 mg");
ok(chk([{ n: "iron", dose: 14 }, { n: "calcium", dose: 500 }]).some((x) => /calcium blocks iron/.test(x.text)), "iron + calcium clash");
ok(!chk([{ n: "iron", dose: 14 }, { n: "calcium", dose: 500, slot: "pm" }]).some((x) => /calcium blocks iron/.test(x.text)), "split iron and calcium is fine");
ok(chk([{ n: "vitk2", dose: 100 }], { meds: { anticoag: true } }).some((x) => x.level === "stop"), "vitamin K with blood thinners");
ok(chk([{ n: "zinc", dose: 30 }]).some((x) => /copper/.test(x.text)), "high zinc mentions copper");
ok(chk([{ n: "vitd", dose: 50, unit: "µg" }, { n: "vitd", dose: 60, unit: "µg" }]).some((x) => x.level === "stop"), "doses add up across products");
for (const [k, n] of Object.entries(C.NUTR)) ok(n.name && n.slot && C.SLOTS[n.slot] && typeof n.why === "string", "nutrient " + k);

// labs
ok(C.readLab("vitd", 40).level === "low" && C.readLab("vitd", 75).level === "ok" && C.readLab("vitd", 200).level === "high", "vitamin D bands");
ok(C.readLab("ferritin", 250, "f").level === "gp" && C.readLab("ferritin", 250, "m").level === "ok", "ferritin by sex");
ok(C.readLab("hba1c", 50).level === "gp", "HbA1c diabetes range goes to the GP");
ok(C.readLab("vitd", "") === null, "empty lab");

// FIRE maths
ok(C.fiNumber(30000, 0.04) === 750000, "FI number");
ok(C.monthsToFI(1e6, 0, 30000, 0.05, 0.04) === 0, "already FI");
ok(C.monthsToFI(0, 1000, 12000, 0, 0.04) === 300, "no growth: 300k / 1k = 300 months");
ok(C.monthsToFI(0, 0, 12000, 0.05, 0.04) === Infinity, "no savings, no date");
// the classic: a 50% savings rate from zero at 5% real, 4% SWR is about 17 years
const m50 = C.monthsToFI(0, 2000, 24000, 0.05, 0.04) / 12;
ok(m50 > 16 && m50 < 18, "50% savings rate ≈ 17 years (got " + m50.toFixed(1) + ")");
ok(near(C.savingsRate(4000, 3000), 0.25), "savings rate");
const L = C.levers({ income: 4000, spend: 3000, nw: 50000, ret: 0.05, swr: 0.035, fiSpend: 0 });
ok(L.find((x) => x.id === "spend").gain > 0 && L.find((x) => x.id === "earn").gain > 0 && L.find((x) => x.id === "ret").gain < 0, "levers point the right way");

// 12-week plan
const cyc = { start: "2026-12-07", goals: [{ id: "g", text: "Grow", leads: [{ id: "a", text: "Pitch", perWeek: 5 }, { id: "b", text: "Write", perWeek: 1 }] }] };
ok(near(C.execScore(cyc, { a: 5, b: 1 }), 1) && near(C.execScore(cyc, { a: 10, b: 0 }), 5 / 6), "execution is capped per action");
ok(C.nextLead(cyc, { a: 4, b: 0 }).id === "b" && C.nextLead(cyc, { a: 5, b: 1 }) === null, "next lead");
ok(C.cycleWeek(cyc, "2026-12-13") === 1 && C.cycleWeek(cyc, "2026-12-14") === 2, "cycle week");

// one scorecard: Today, the tabs and Week all read weekStats, so check it counts what was logged
const st = C.fresh();
st.stack = [{ id: "d", n: "vitd", dose: 25, unit: "µg", slot: "am" }];
st.taken = { "2026-12-07": ["d"], "2026-12-08": ["d", "gone"] };
st.logs = [{ type: "lift", d: "2026-12-08", day: "A", sets: {} }, { type: "lift", d: "2026-12-01", day: "B", sets: {} },
  { type: "cardio", d: "2026-12-09", kind: "int", mins: 30 }, { type: "cardio", d: "2026-12-10", kind: "z2", mins: 45 }];
st.weekly = { "2026-12-07": { plants: ["kale", "oats"], fish: 1 } };
st.grow.cycle = cyc; st.grow.ticks = { "2026-12-07": { a: 5, b: 1 } };
const s = C.weekStats(st, "2026-12-09");
ok(s.lifts === 1 && s.cardio === 75 && s.intervals, "week counts lifts and cardio");
ok(s.plants === 2 && s.fish === 1, "week counts plants and fish");
ok(near(s.pills, 2 / 3), "supplements: 2 of 3 doses so far this week, unknown ids ignored");
ok(near(s.exec, 1), "execution in the scorecard");

// what goes to Claude: no free-text names beyond what the owner typed for the coach, and it stays short
const ctx = C.coachContext(st, "ortho", "2026-12-09");
ok(/Vitamin D3 25 µg/.test(ctx) && ctx.length <= 3000, "ortho context");
ok(/Execution this week: 100%/.test(C.coachContext(st, "business", "2026-12-09")), "business context");

// notes rotate and exist for every coach
for (const k of ["trainer", "ortho", "business"]) ok(C.NOTES[k].length >= 7 && C.noteOfDay(k, "2026-12-13"), "notes " + k);

console.log(fails ? fails + " failed" : "all passed");
process.exit(fails ? 1 : 0);
