"""Unit test for the holiday-home scores and their place in task.py (no network, no real data): python3 radar/tools/test_homes.py"""
import datetime, json, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import homes, task

TODAY = datetime.date.today().isoformat()
def nope(url): raise OSError("no network in tests")
homes.time.sleep = lambda s: None

# area file: complete, coordinates plausible, starters are public ads with facts only
data = homes.load()
areas = {a["id"]: a for a in data["areas"]}
assert len(areas) == len(data["areas"]) and any(a.get("main") for a in data["areas"])
for a in data["areas"]:
    assert a["lic"] in ("open", "mixed", "hard") and a["country"] and a["towns"] and a["rev"] > 0 and a["fly"] > 0, a["id"]
    assert homes.km(a["wing"]["lat"], a["wing"]["lon"], *a["sea"]) < 40, a["id"]
    assert not a["surf"] or homes.km(a["wing"]["lat"], a["wing"]["lon"], a["surf"]["lat"], a["surf"]["lon"]) < 40, a["id"]
for s in data.get("starters") or []:
    assert s["area"] in areas and s["price"] > 0 and s["url"].startswith("https://") and s["condition"] in list(homes.FIX) + ["unknown"] and s["id"].startswith("home-")
    assert not {"scores", "total", "allin"} & set(s), "starters hold facts, never scores"

# climate from made-up hourly data: every second day windy, 14 degrees in January, 22 in July
def fake(url):
    days = ["2023-%02d-%02d" % (m, d) for m in range(1, 13) for d in range(1, 29)]
    if "marine" in url:
        return {"daily": {"swell_wave_height_max": [1.5, .5] * (len(days) // 2), "swell_wave_period_max": [11] * len(days)}}
    if "geocoding" in url:
        return {"results": [{"country_code": "MX", "latitude": 20, "longitude": -100}, {"country_code": "ES", "latitude": 43.66, "longitude": -8.05}]}
    hours = [(d, h) for d in days for h in (3, 12, 15, 17)]
    return {"hourly": {"time": ["%sT%02d:00" % x for x in hours], "wind_speed_10m": [40 if h == 3 else 16 if int(d[-2:]) % 2 else 6 for d, h in hours]},
            "daily": {"time": days, "temperature_2m_max": [14 if int(d[5:7]) in (12, 1, 2) else 22 for d in days], "precipitation_sum": [3 * 1000 / len(days)] * len(days)}}
N = areas["galicia-north"]
c = homes.measure(N, fake)
assert (c["wing"], c["winter"], c["summer"], c["rain"], c["swell"]) == (182, 14, 22, 1000, 50), c  # night wind doesn't count
it = {}
assert homes.climate(it, fake) == len(areas) and homes.climate(it, fake) == 0, "measured once, then kept (also where there's no surf)"
assert homes.climate({}, nope) == 0

# the scores: same nine, 1 to 5, each with a reason
H = lambda **k: dict({"id": "home-x", "kind": "home", "area": "galicia-north", "title": "Test house", "city": "Cedeira", "lat": 43.65, "lon": -8.05,
                      "price": 50000, "type": "house", "house_m2": 100, "plot_m2": 6000, "condition": "ready", "nature": 5, "url": "https://example.org/a"}, **k)
S = lambda h: {x["k"]: x["s"] for x in homes.score(h, N, c, 60000)["scores"]}
h = H(); s = S(h)
assert list(s) == [k for k, _ in homes.CRITERIA] and all(v in (1, 2, 3, 4, 5) for v in s.values()) and all(x["why"] for x in h["scores"])
assert (s["price"], s["repairs"], s["land"], s["nature"]) == (4, 5, 5, 5) and h["allin"] is not None
assert S(H(price=20000))["price"] == 5 and S(H(price=90000))["price"] == 1
ruin = H(price=14000, condition="rebuild"); usable = H(price=60000, condition="light")
assert S(ruin)["repairs"] == 1 and ruin["allin"] == 140000 and S(usable)["repairs"] == 3
assert S(ruin)["price"] == 5 and ruin["total"] < usable["total"], "a cheap ruin never beats a usable house on price alone"
big = H(house_m2=400, condition="full"); S(big); assert big["allin"] == round(50000 * homes.BUYING + 800 * homes.FIX_MAX_M2, -3)
assert S(H(condition="unknown"))["repairs"] is None and S(H(condition="unknown", plot_m2=None))["land"] is None
q = H(condition="unknown"); S(q); low = H(condition="full", house_m2=90, price=50000); S(low)
assert q["total"] <= h["total"], "a gap in the ad never helps"
assert S(H(type="apartment", plot_m2=None))["land"] == 1 and S(H(type="plot", condition=None))["repairs"] == 1
assert S(H(lat=43.0, lon=-7.4))["wing"] < s["wing"], "far from the spot scores lower"
assert homes.score(H(area="sicily-west", lat=37.9, lon=12.5), areas["sicily-west"], c, 60000)["scores"][4]["s"] == 1
assert homes.score(H(), N, dict(c, rain=1900), 60000)["scores"][6]["s"] == 3, "mild but very wet is a 3, not a 4"
x = homes.score(H(), N, {}, 60000); assert x["scores"][3]["s"] is None and "not measured" in x["scores"][3]["why"] and 1 <= x["total"] <= 5

# woods and sea from the map: a square wood west of the hamlet, coast 5.5 km north; unknown stays unknown
sq = lambda a, b, c, d: [{"lat": y, "lon": x} for y, x in ((a, b), (a, d), (c, d), (c, b), (a, b))]
def osm(url):
    u = homes.urllib.parse.unquote_plus(url)
    if "nominatim" in u: return [{"lat": "41.0", "lon": "-3.0"}, {"lat": "43.60", "lon": "-8.00"}]
    if "coastline" in u: return {"elements": [{"type": "way", "geometry": [{"lat": 43.65, "lon": -8.0}, {"lat": 43.70, "lon": -8.0}]}]}
    way = sq(43.58, -8.02, 43.62, -8.00)
    return {"elements": [{"type": "way", "geometry": way}, {"type": "relation", "members": [{"role": "outer", "geometry": way[:3]}, {"role": "outer", "geometry": way[2:]}]}]}
g = H(place="Hamlet", nature=3, nature_note="rural"); e = homes.surroundings(g, N, osm)
assert e["hamlet"] and (g["lat"], g["lon"]) == (43.6, -8.0) and 45 <= e["woods"] <= 55 and 5 < e["sea"] < 6, e
assert S(g)["nature"] == 5 and "within 1 km; rural" in g["scores"][5]["why"]
g = H(place="Hamlet", nature=None); homes.surroundings(g, N, nope); assert g["env"]["woods"] is None and g["env"]["sea"] is None and S(g)["nature"] is None
g = H(place=None, nature=3); homes.surroundings(g, N, osm); assert g["env"]["woods"] is None and 3.8 < g["env"]["sea"] < 4.2 and S(g)["nature"] == 3, "a town centre says nothing about woods"
g = H(exact=True, place="Hamlet"); homes.surroundings(g, N, osm); assert g["env"]["hamlet"] and g["lat"] == 43.65, "exact coordinates are kept"
g = H(nature=4, env={"woods": 0}); assert S(g)["nature"] == 4, "an empty map never lowers what the ad says"
assert len(homes.rings({"type": "relation", "members": [{"role": "outer", "geometry": sq(1, 1, 2, 2)}, {"role": "inner", "geometry": sq(1.2, 1.2, 1.4, 1.4)}]})) == 1

# a slow or halting map server can't hold a run up, and half an answer isn't an answer
homes.CLOCK["until"] = homes.time.monotonic() - 1
try: homes.quick("https://example.org/"); assert False
except TimeoutError: pass
g = H(place="Hamlet"); homes.surroundings(g, N); assert g["env"]["sea"] is None and homes.MAP_SECONDS <= 300
try: homes.overpass("x", lambda u: {"remark": "runtime error: timed out", "elements": []}); assert False
except OSError: pass

# place: nonsense coordinates are looked up by town, in the right country, and never invented
g = H(lat=10, lon=10); homes.locate(g, N, fake); assert (g["lat"], g["lon"]) == (43.66, -8.05)
g = H(lat=None, lon=None); homes.locate(g, N, nope); assert "lat" not in g

# tidy: doubles, unknown areas, no price; what a run took off moves to gone; other items stay untouched
feed = {"items": [{"id": "st", "kind": "story"}, H(id="home-a", scores=[{"k": "price", "s": 5}], total=5), H(id="home-b", url="https://example.org/b", plot_m2=6050),
                  H(id="home-c", url="https://example.org/c", area="mars"), H(id="home-d", url="https://example.org/d", price=None), H(id="home-e", url="https://example.org/e", price=30000)]}
lst = homes.tidy({"homes": {"climate": {"galicia-north": c}}}, feed, nope, before=[H(id="home-old", url="https://example.org/old", price=44000, city="Mañón")])
assert [i["id"] for i in feed["items"]] == ["st", "home-e", "home-a"], [i["id"] for i in feed["items"]]
assert lst[1]["total"] != 5 or len(lst[1]["scores"]) == 9, "a score written by Claude is replaced"
assert [g["id"] for g in feed["gone"]] == ["home-old"] and feed["gone"][0]["gone"] is True
assert feed["items"][1]["region"] == "es" and feed["items"][1]["found"] == TODAY

# hand-found homes go in once, also after they were removed, and never when the ad is known to be gone
it, feed = {}, {"items": []}
data2 = {"starters": [{k: v for k, v in H(id="home-s").items() if k != "kind"}, {k: v for k, v in H(id="home-t", url="https://example.org/t", price=9000).items() if k != "kind"}]}
assert homes.starters(it, feed, data2) == 2 and all(i["kind"] == "home" for i in feed["items"])
feed["items"] = []; assert homes.starters(it, feed, data2) == 0
assert homes.starters({}, {"items": [], "gone": [{"url": "https://example.org/t"}]}, data2) == 1

it2 = {"homes": {"started": ["home-s"]}}; f2 = {"items": [H(id="home-s", price=50000, note="kept")]}
homes.starters(it2, f2, {"starters": [dict(H(id="home-s", price=48000), rev=1)]}); assert f2["items"][0]["price"] == 48000 and f2["items"][0]["note"] == "kept"
f2["items"][0]["price"] = 47000; homes.starters(it2, f2, {"starters": [dict(H(id="home-s", price=48000), rev=1)]}); assert f2["items"][0]["price"] == 47000, "a correction goes in once"

# push: written by Radar, only new and good ones, each with its id
top = [dict(H(id="home-1"), total=4.2), dict(H(id="home-2"), total=4.0), dict(H(id="home-3"), total=2.1)]
p = homes.push_text(top, {"home-2"}); assert "[home-1]" in p and "home-2" not in p and "home-3" not in p and "4.2 of 5" in p
assert homes.push_text(top, {"home-1", "home-2"}) == "Nothing new."

# every week two main areas plus one other in turn; over a few weeks all of them
seen = [[a["id"] for a in homes.this_run(datetime.date(2027, 1, 2) + datetime.timedelta(weeks=w))] for w in range(6)]
assert all(sum(1 for i in w if areas[i].get("main")) == 2 and len(w) == 3 for w in seen) and {i for w in seen for i in w} == set(areas)

# task.py: prepare and finish around a run, on plain test files
tmp = tempfile.mkdtemp(); task.PLAIN = task.TMP = tmp
put = lambda n, d: json.dump(d, open(os.path.join(tmp, n + ".json"), "w")); got = lambda n: json.load(open(os.path.join(tmp, n + ".json")))
put("interests", {}); put("feed", {"items": [{"id": "st", "kind": "story"}]}); put("things", {"ideas": []}); put("gear", {"ads": []})
homes.get = nope
homes.climate.__defaults__ = (nope, None); homes.tidy.__defaults__ = (nope, None); homes.locate.__defaults__ = (nope,); homes.probe.__defaults__ = (None, nope)
task.homes_prepare()
n0 = len(data.get("starters") or [])
f = got("feed"); assert len([i for i in f["items"] if i["kind"] == "home"]) == n0 and len(got("homes_before")) == n0
f["items"] = [i for i in f["items"] if i["id"] != (data["starters"][0]["id"] if n0 else "")] + [H(id="home-new", price=52000)]
put("feed", f)
assert "resume" not in task.missing("homes") and "1 new home" in task.missing("homes")
i = got("interests"); i["homes"]["checked"] = TODAY; put("interests", i); assert task.missing("homes") == ""
task.homes_finish(); f = got("feed")
assert any(i["id"] == "home-new" and len(i["scores"]) == 9 for i in f["items"]) and len(f.get("gone") or []) == (1 if n0 else 0)
assert "homes" in task.BUILTIN and "homes" in task.LOW and "homes" in task.SWITCHABLE and task.PUSH["homes"] == "watch" and "homes" not in task.LOW_PRIORITY
assert task.NO_CHECK.match("https://www.idealista.com/en/inmueble/1/") and not task.NO_CHECK.match("https://www.ortifin.com/x")
wf = open(os.path.join(task.ROOT, ".github", "workflows", "radar-tasks.yml")).read()
assert '"29 10 * * 6") t=homes' in wf and 'cron: "29 10 * * 6"' in wf and "roots, homes, apply]" in wf and "roots|homes|apply)" in wf
print("homes tests ok")
