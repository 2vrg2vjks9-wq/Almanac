"""Holiday homes (You › Holiday homes; the owner's wish of 28 Dec): turns the facts the `homes` task collects into scores.

Claude only records facts (price, m2, plot, condition, surroundings); this module gives every home the same nine scores
from 1 to 5, with a reason each, so homes stay comparable and a run can't talk a house up. Facts about an area (nearest
wingfoil and surf spot, flight, rental income and rules) come from the public radar/homes.json; wind, temperature, rain
and swell are measured from Open-Meteo's free historical data for 2023-2025 and kept in interests.homes.climate for
half a year; woods within 1 km and the distance to the sea are measured per home from OpenStreetMap. No Claude, no cost. Test: python3 radar/tools/test_homes.py"""
import datetime, json, math, os, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AREAS_FILE = os.path.join(HERE, "homes.json")
CRITERIA = [("price", "Price"), ("repairs", "Repairs"), ("land", "Land"), ("wing", "Wingfoil"), ("surf", "Surf"),
            ("nature", "Nature"), ("weather", "Weather"), ("flight", "Flight"), ("rental", "Rental")]
BUYING = 1.09            # taxes, notary, registry and lawyer on top of the price, roughly
FIX = {"ready": 0, "light": 300, "full": 800, "rebuild": 1250}  # EUR per m2: Spanish 2026 guide prices, midpoints
FIX_MAX_M2 = 120         # nobody has to renovate all of a 270 m2 house: count at most this much
FIX_SAY = {"ready": "ready to use", "light": "usable rooms, needs updating", "full": "needs a full renovation",
           "rebuild": "roof or structure to rebuild"}
UNKNOWN = 2              # what a missing score counts for in the total: a gap in the ad is never good news
WING_KN = 12             # an afternoon (12-18 h) averaging this many knots is a wing day (model wind reads a little low)
KEEP = 40                # homes kept at most
CLIMATE_DAYS = 180
PUSH_FROM = 3.4          # a new home is worth a push from this total


def load():
    return json.load(open(AREAS_FILE))


def km(a, b, c, d):
    r = math.radians
    x = math.sin(r(c - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c)) * math.sin(r(d - b) / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def num(v):
    try:
        v = float(v)
        return v if math.isfinite(v) and v > 0 else None
    except (TypeError, ValueError):
        return None


def step(v, cuts, up=True):
    """5 to 1 for a value against four cut-offs, best first (up: higher is better)."""
    for i, c in enumerate(cuts):
        if (v >= c) if up else (v <= c):
            return 5 - i
    return 1


def eur(n):
    return "€{:,.0f}".format(n)


# --- Climate: measured once per area, free ----------------------------------------------------------------------
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "radar-homes"}), timeout=90) as r:
        return json.loads(r.read())


def measure(area, fetch=get):
    """{at, wing (days a year), winter, summer (mean daily high), rain (mm a year), swell (% of days)} for an area."""
    w, span = area["wing"], "start_date=2023-01-01&end_date=2025-12-31&timezone=auto"
    d = fetch("https://archive-api.open-meteo.com/v1/archive?latitude=%s&longitude=%s&%s&hourly=wind_speed_10m"
              "&daily=temperature_2m_max,precipitation_sum&wind_speed_unit=kn" % (w["lat"], w["lon"], span))
    days = {}
    for t, v in zip(d["hourly"]["time"], d["hourly"]["wind_speed_10m"]):
        if v is not None and 12 <= int(t[11:13]) <= 17:
            days.setdefault(t[:10], []).append(v)
    good = sum(1 for v in days.values() if sum(v) / len(v) >= WING_KN)
    warm = {"winter": [], "summer": []}
    for t, v in zip(d["daily"]["time"], d["daily"]["temperature_2m_max"]):
        m = int(t[5:7])
        if v is not None and m in (12, 1, 2, 6, 7, 8):
            warm["summer" if 6 <= m <= 8 else "winter"].append(v)
    out = {"at": datetime.date.today().isoformat(), "wing": round(good / max(1, len(days)) * 365),
           "winter": round(sum(warm["winter"]) / len(warm["winter"])), "summer": round(sum(warm["summer"]) / len(warm["summer"])),
           "rain": round(sum(x or 0 for x in d["daily"]["precipitation_sum"]) / 3)}
    if not area["surf"]:
        return out
    try:
        m = fetch("https://marine-api.open-meteo.com/v1/marine?latitude=%s&longitude=%s&%s&daily=swell_wave_height_max,"
                  "swell_wave_period_max" % (area["sea"][0], area["sea"][1], span))["daily"]
        s = [(h, p) for h, p in zip(m["swell_wave_height_max"], m["swell_wave_period_max"]) if h is not None and p is not None]
        if s:
            out["swell"] = round(100 * sum(1 for h, p in s if h >= 1 and p >= 9) / len(s))
    except Exception:
        pass
    return out


def climate(it, fetch=get, areas=None):
    """Fill interests.homes.climate for every area that has none, or an old one. Returns how many were measured."""
    box = it.setdefault("homes", {}).setdefault("climate", {})
    cut = (datetime.date.today() - datetime.timedelta(days=CLIMATE_DAYS)).isoformat()
    n = 0
    for a in areas or load()["areas"]:
        c = box.get(a["id"])
        if isinstance(c, dict) and str(c.get("at", "")) >= cut and ("swell" in c or not a["surf"]):
            continue
        try:
            box[a["id"]] = measure(a, fetch)
            n += 1
        except Exception:
            pass  # no answer: the old figures stay, or the score says it isn't measured yet
    return n


# --- Where a home is ---------------------------------------------------------------------------------------------
def locate(h, area, fetch=get):
    """Coordinates of the home's town: what's there when it is plausible, else looked up by name, else none."""
    ok = lambda la, lo: la is not None and lo is not None and km(la, lo, area["wing"]["lat"], area["wing"]["lon"]) <= 130
    try:
        la, lo = float(h.get("lat")), float(h.get("lon"))
    except (TypeError, ValueError):
        la = lo = None
    if ok(la, lo):
        return
    h.pop("lat", None); h.pop("lon", None)
    if not h.get("city"):
        return
    try:
        r = fetch("https://geocoding-api.open-meteo.com/v1/search?count=10&name=" + urllib.parse.quote(str(h["city"])[:80]))
        for x in r.get("results") or []:
            if x.get("country_code") == area["country"] and ok(x.get("latitude"), x.get("longitude")):
                h["lat"], h["lon"] = round(x["latitude"], 3), round(x["longitude"], 3)
                return
    except Exception:
        pass


# --- Woods and sea around a home, from OpenStreetMap (28 Dec: "in or near forests and close to the sea") -----------
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter")
WOODS_KM, SEA_KM = 1.0, 20
AT_MOST = 20  # homes measured per run (free servers: one request at a time, with a pause)
MAP_SECONDS, MAP_WAIT = 240, 20  # all map lookups of a run together, and one answer
CLOCK = {"until": None}  # (28 Dec: a slow server held a run up for 17 minutes; what isn't measured in time is tried again next run)


def quick(url):
    now = time.monotonic()
    if CLOCK["until"] is None:
        CLOCK["until"] = now + MAP_SECONDS
    left = CLOCK["until"] - now
    if left < 3:
        raise TimeoutError("out of time for the map")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "radar-homes"}), timeout=min(MAP_WAIT, left)) as r:
        body = b""
        while True:  # the timeout above is per read: a server that drips would never trip it
            part = r.read(262144)
            if not part:
                return json.loads(body)
            body += part
            if time.monotonic() > min(CLOCK["until"], now + 2 * MAP_WAIT) or len(body) > 25_000_000:
                raise TimeoutError("too slow or too big")


def overpass(q, fetch=quick):
    for host in OVERPASS:
        try:
            d = fetch(host + "?data=" + urllib.parse.quote(q))
        except Exception:
            time.sleep(1)
            continue
        if not d.get("remark"):  # a remark means it ran out of time halfway: not an answer
            return d.get("elements") or []
    raise OSError("overpass")


def rings(el):
    """Closed outlines [(lat, lon), ...] of a wood: the way itself, or a relation's outer ways joined end to end."""
    if el.get("type") == "way":
        parts = [[(p["lat"], p["lon"]) for p in el.get("geometry") or []]]
    else:
        parts = [[(p["lat"], p["lon"]) for p in m.get("geometry") or []] for m in el.get("members") or [] if m.get("role") != "inner"]
    parts, out = [p for p in parts if len(p) > 1], []
    while parts:
        r = parts.pop()
        grew = True
        while r[0] != r[-1] and grew:
            grew = False
            for i, p in enumerate(parts):
                if p[0] == r[-1] or p[-1] == r[-1]:
                    r = r + (p if p[0] == r[-1] else p[::-1])[1:]
                    parts.pop(i); grew = True
                    break
        if r[0] == r[-1] and len(r) > 3:
            out.append(r)
    return out


def inside(la, lo, ring):
    hit = False
    for (a, b), (c, d) in zip(ring, ring[1:]):
        if (a > la) != (c > la) and lo < (d - b) * (la - a) / (c - a) + b:
            hit = not hit
    return hit


def surroundings(h, area, fetch=get):
    """h.env = {at, hamlet, woods (% of the land within 1 km, None = not known), sea (km, None = not known)}. The hamlet is
    looked up by name near the town; when only the town is known the woods stay unknown, because they say nothing there."""
    fetch = quick if fetch is get else fetch
    e = {"at": datetime.date.today().isoformat(), "hamlet": bool(h.get("exact")), "woods": None, "sea": None}
    h["env"] = e
    if h.get("lat") is None:
        return e
    pause = lambda: time.sleep(1.1 if fetch is quick else 0)
    if h.get("place") and not h.get("exact"):  # exact = the coordinates come from the ad or were looked up by hand
        try:
            q = urllib.parse.urlencode({"q": "%s, %s" % (h["place"], h.get("city") or ""), "format": "json", "limit": 5, "countrycodes": area["country"].lower()})
            for x in fetch("https://nominatim.openstreetmap.org/search?" + q):
                la, lo = float(x["lat"]), float(x["lon"])
                if km(la, lo, h["lat"], h["lon"]) <= 14:
                    h["lat"], h["lon"], e["hamlet"] = round(la, 4), round(lo, 4), True
                    break
        except Exception:
            pass
        pause()
    at = "%.4f,%.4f" % (h["lat"], h["lon"])
    if e["hamlet"]:
        try:
            near = "(around:%d,%s);" % (WOODS_KM * 1000, at)
            els = overpass('[out:json][timeout:18];(way["landuse"="forest"]%s way["natural"="wood"]%s relation["landuse"="forest"]%s relation["natural"="wood"]%s);out geom;' % (near, near, near, near), fetch)
            woods = [r for el in els for r in rings(el)]
            grid = [(h["lat"] + y * WOODS_KM / 10 / 111.2, h["lon"] + x * WOODS_KM / 10 / (111.2 * math.cos(math.radians(h["lat"])))) for x in range(-10, 11) for y in range(-10, 11) if x * x + y * y <= 100]
            e["woods"] = round(100 * sum(1 for p in grid if any(inside(p[0], p[1], r) for r in woods)) / len(grid))
        except Exception:
            pass
        pause()
    try:
        els = overpass('[out:json][timeout:18];way["natural"="coastline"](around:%d,%s);out geom;' % (SEA_KM * 1000, at), fetch)
        pts = [km(h["lat"], h["lon"], p["lat"], p["lon"]) for el in els for p in el.get("geometry") or []]
        e["sea"] = round(min(pts), 1) if pts else SEA_KM
    except Exception:
        pass
    pause()
    return e


# --- The nine scores ---------------------------------------------------------------------------------------------
def score(h, area, clim, budget):
    """Sets h.scores [{k, s, why}] (s None = not known), h.total (geometric mean, one decimal) and h.allin (EUR, or None)."""
    c, out = clim or {}, {}
    price, m2, plot = num(h.get("price")), num(h.get("house_m2")), num(h.get("plot_m2"))
    kind, cond = h.get("type"), h.get("condition")
    bought = price * BUYING if price else None
    out["price"] = (step(bought / budget, (.8, 1.0, 1.15, 1.35), False), "%s with buying costs, against %s" % (eur(round(bought, -2)), eur(budget))) if bought else (None, "price not given")

    allin = None
    if kind == "plot":
        out["repairs"] = (1, "nothing built yet: a new house comes on top")
    elif cond in FIX and m2 and bought:
        work = FIX[cond] * min(m2, FIX_MAX_M2)
        allin = int(round(bought + work, -3))
        say = FIX_SAY[cond]
        out["repairs"] = (5, say) if not work else (min(4, step(allin / budget, (1.0, 1.25, 1.6, 2.0), False)), "%s: roughly %s in all" % (say, eur(allin)))
    else:
        out["repairs"] = (None, "the ad doesn't say what state it is in")
    h["allin"] = allin

    if plot:
        out["land"] = (step(plot, (5000, 2500, 1000, 300)), "{:,.0f} m² of land".format(plot))
    elif kind == "apartment":
        out["land"] = (1, "an apartment, no land")
    else:
        out["land"] = (None, "plot size not given")

    def near(spot):
        if not spot or h.get("lat") is None:
            return None
        return km(h["lat"], h["lon"], spot["lat"], spot["lon"])

    def by_distance(s, d):  # nearby matters: a point off from 20 km, two from 40, three from 70
        return max(1, s - (0 if d is None or d < 20 else 1 if d < 40 else 2 if d < 70 else 3))

    w, d = area["wing"], near(area["wing"])
    where = lambda spot, x: spot["name"] + (" %d km away" % max(1, round(x)) if x is not None else "")
    out["wing"] = (by_distance(step(c["wing"], (190, 150, 110, 70)), d), "%s, about %d windy afternoons a year" % (where(w, d), c["wing"])) if c.get("wing") is not None else (None, where(w, d) + ", wind not measured yet")
    if not area.get("surf"):
        out["surf"] = (1, "no real surf nearby")
    else:
        d = near(area["surf"])
        out["surf"] = (by_distance(step(c["swell"], (70, 50, 35, 20)), d), "%s, good swell on %d%% of days" % (where(area["surf"], d), c["swell"])) if c.get("swell") is not None else (None, where(area["surf"], d) + ", swell not measured yet")

    # nature: what the ad says, or the woods on the map when those say more
    n = int(h["nature"]) if h.get("nature") in (1, 2, 3, 4, 5) else None
    note = str(h.get("nature_note") or "").strip()[:120]
    woods = (h.get("env") or {}).get("woods")
    if woods is not None:
        mapped = 5 if woods >= 45 else 4 if woods >= 20 else 3 if woods >= 8 else 2
        out["nature"] = (max(n or 0, mapped), "woods on %d%% of the land within 1 km" % woods + ("; " + note if note else ""))
    else:
        out["nature"] = (n, note or "from the ad") if n else (None, "surroundings not described")

    if c.get("winter") is not None and c.get("summer") is not None:
        win = step(c["winter"], (18, 16, 14, 11))
        s = c["summer"]
        summ = 5 if 21 <= s <= 27 else 4 if 19 <= s <= 29 else 3 if 17 <= s <= 31 else 2
        wet = 1 if c.get("rain", 0) >= 1200 else 0
        out["weather"] = (max(1, int((win + summ - wet) / 2 + .5)), "highs of %d° in winter and %d° in summer, %s mm of rain a year" % (c["winter"], s, "{:,.0f}".format(round(c.get("rain", 0), -1))))
    else:
        out["weather"] = (None, "not measured yet")

    out["flight"] = (max(1, step(area["fly"], (3, 4.2, 5, 6), False) - (0 if area.get("winter") else 1)),
                     area["flyNote"] + ("" if area.get("winter") else "; probably no direct flight in winter"))
    rent = step(area["rev"], (18000, 13000, 9000, 5000))
    out["rental"] = (min(rent, {"hard": 2, "mixed": 4}.get(area["lic"], 5)), "about %s a year before costs (%s); %s" % (eur(area["rev"]), area["revNote"], area["licNote"]))

    h["scores"] = [{"k": k, "s": out[k][0], "why": out[k][1]} for k, _ in CRITERIA]
    # geometric mean: one very weak score costs more than a strong one makes up for (with a plain average a EUR 14,000
    # ruin that needs EUR 150,000 tied with a house you can use)
    h["total"] = round(math.exp(sum(math.log(x["s"] or UNKNOWN) for x in h["scores"]) / len(h["scores"])), 1)
    return h


def same(a, b):
    """The same house advertised twice: same town, and price and plot (or house) within a few percent."""
    if a.get("url") and a.get("url") == b.get("url"):
        return True
    if str(a.get("city", "")).lower() != str(b.get("city", "")).lower():
        return False
    close = lambda k, p: num(a.get(k)) and num(b.get(k)) and abs(num(a[k]) - num(b[k])) <= p * num(b[k])
    return bool(close("price", .03) and close("house_m2", .03) and close("plot_m2", .03))


def starters(it, feed, data=None):
    """Add the hand-found homes of homes.json once each (public ads, so a chat without the passphrase can add some)."""
    data = data or load()
    H = it.setdefault("homes", {})
    done, n = set(H.get("started") or []), 0
    items = feed.setdefault("items", [])
    gone = {g.get("url") for g in feed.get("gone") or [] if isinstance(g, dict)}
    for s in data.get("starters") or []:
        for x in items:  # a higher `rev` corrects the facts of a home that's already in
            if x.get("id") == s["id"] and s.get("rev", 0) > x.get("rev", 0):
                x.update(s)
        if s["id"] in done:
            continue
        done.add(s["id"])
        if s.get("url") in gone or any(x.get("id") == s["id"] or (x.get("kind") == "home" and same(s, x)) for x in items if isinstance(x, dict)):
            continue
        items.append(dict(s, kind="home", found=datetime.date.today().isoformat()))
        n += 1
    H["started"] = sorted(done)
    return n


def tidy(it, feed, fetch=get, before=None):
    """After a run (or without one): drop doubles and homes without a known area, place and score the rest. Homes that a
    run took off (sold, gone) move to feed.gone, so a saved one stays findable and its link isn't added again."""
    data = load()
    areas = {a["id"]: a for a in data["areas"]}
    clim = (it.get("homes") or {}).get("climate") or {}
    today = datetime.date.today().isoformat()
    keep, homes = [], []
    for x in feed.get("items") or []:
        if not isinstance(x, dict) or x.get("kind") != "home":
            keep.append(x)
        elif x.get("id") and x.get("title") and x.get("area") in areas and num(x.get("price")) and not any(same(x, y) for y in homes):
            homes.append(x)
    left = AT_MOST
    for h in homes:
        a = areas[h["area"]]
        h["region"] = a["region"]
        h["found"] = str(h.get("found") or today)[:10]
        locate(h, a, fetch)
        e = h.get("env") or {}
        if left and (e.get("sea") is None or (e.get("woods") is None and (e.get("hamlet") or h.get("exact")))):
            surroundings(h, a, fetch); left -= 1
        score(h, a, clim.get(a["id"]), data["budget"])
    homes.sort(key=lambda h: -h["total"])
    feed["items"] = keep + homes[:KEEP]
    have = {h["id"] for h in homes}
    gone = [g for g in feed.get("gone") or [] if isinstance(g, dict)]
    for b in before or []:
        if b.get("id") not in have and not any(same(b, h) for h in homes) and not any(g.get("id") == b.get("id") for g in gone):
            gone.append(dict(b, gone=True, day=today))
    if gone or "gone" in feed:
        feed["gone"] = gone[-200:]
    return homes


def push_text(homes, before_ids):
    """The push is written here, not by Claude: at most 3 new homes that score well."""
    new = [h for h in homes if h["id"] not in before_ids and h["total"] >= PUSH_FROM][:3]
    return "\n".join("%s, %s, %s: %.1f of 5 [%s]" % (h["title"], h.get("city") or "", eur(h["price"]), h["total"], h["id"]) for h in new) or "Nothing new."


def this_run(day=None):
    """Two main areas a week (so each comes round every other week) plus one other area in turn."""
    a = load()["areas"]
    main, rest = [x for x in a if x.get("main")], [x for x in a if not x.get("main")]
    week = (day or datetime.date.today()).toordinal() // 7
    return main[week % 2::2] + ([rest[week % len(rest)]] if rest else [])


def probe(data=None, fetch=get):
    """Measure the places under `probe` in homes.json before adding a home by hand: [(name, env)]. They're public place
    names from public ads, so the run's log may show them."""
    data = data or load()
    areas = {a["id"]: a for a in data["areas"]}
    for p in (data.get("probe") or [])[:AT_MOST]:
        h = dict(p)
        yield p.get("name") or p.get("place"), dict(surroundings(h, areas[p["area"]], fetch), lat=h["lat"], lon=h["lon"])
