"""Tests for Radar. Builds a throwaway copy of the site with made-up data encrypted under a test
passphrase (never the owner's data or key), serves it, mocks every live API (Open-Meteo forecast and
marine, Overpass and its mirrors, Wikipedia, Nominatim, /api/note (checking its signature), /api/scout, the GitHub API, Google
Fonts), and checks:

  - static: JSON files parse, no plain data files in radar/, data files are encrypted, JS modules pass
    `node --check`, safety check passes (radar + functions)
  - vault: lock screen, wrong and right passphrase, lock again; notes leave the phone sealed
  - Do: decide yes/no/later, yes list, filters, Hague-first rule (far ideas need a high fit)
  - every tab in light and dark at 390x844, no JS errors, no horizontal scroll at 320 px
  - welcome, wind ribbons + hourly chart + water temperature, filters, reactions notice,
    detail sheet + .ics, offline copy
  - notes: POST /api/note on the Cloudflare site, offline outbox that sends when back online,
    GitHub token fallback on github.io/localhost
  - Look around here: results grouped, Overpass down (Wikipedia still shows), location denied
  - Look around away from home: Whole city guide, offer to ask Claude, note sent only on tap; at home no offer

    python3 radar/tools/test_app.py [screenshot-dir]

The Cloudflare site is simulated with the host name radar.localhost (Chromium maps *.localhost to
127.0.0.1 and treats it as a secure context), so the app takes its /api/note path; 127.0.0.1
stands in for github.io. Needs Playwright for Python.
Exits non-zero when something fails."""
import re
import base64, datetime, functools, glob, hashlib, hmac, http.server, json, math, os, shutil, socketserver, subprocess, sys, tempfile, threading, time, urllib.parse

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="radar-test-")
os.makedirs(OUT, exist_ok=True)
JSONH = {"access-control-allow-origin": "*", "content-type": "application/json"}
KYOTO = {"latitude": 35.0036, "longitude": 135.7785}
TABS = ("today", "discover", "roots", "wind", "work", "saved")  # wind opens from Today, not from the tab bar
DAY = lambda n: str(datetime.date.today() + datetime.timedelta(days=n))


# --- Made-up data (the real data stays encrypted and is never read by the tests) ------------------
def fixtures():
    spots = [
        {"id": "beach", "name": "Test beach", "sub": "North Sea", "lat": 52.11, "lon": 4.28, "good": [[200, 360], [0, 20]], "note": "Test spot."},
        {"id": "lake", "name": "Test lake", "sub": "South beach, lake", "lat": 51.92, "lon": 4.07, "good": [[225, 360], [0, 90]]},
        {"id": "inland", "name": "Inland lake", "sub": "Lake", "lat": 52.89, "lon": 4.91, "good": [[0, 360]], "water": False},
    ]
    interests = {
        "home": "Netherlands",
        "wind": {"sports": {"wing": {"label": "Wingfoil", "min": 10, "max": 20}, "windsurf": {"label": "Windsurf", "min": 20, "max": 30}},
                 "daylight": [8, 20], "minHours": 2, "spots": spots},
        "museums": {"watch": ["Kyoto National Museum"]}, "culture": {"people": ["Isamu Noguchi"]},
        "focus": {"place": "Kyoto, Japan", "until": DAY(10), "since": DAY(-2)},
        "bucketlist": [{"id": "aurora", "title": "See the northern lights", "good_time": "dark skies", "where": "north", "added": DAY(-5)}],
        "alerts": {"ntfy": "radar-test-topic"},
        "wanted": [{"id": "wingfoil", "title": "Wingfoil gear"}, {"id": "car-seats", "title": "Leather seats for the test car", "short": "A test search."}],
        "watching": {
            "holiday": {"checked": DAY(-1), "summary": "New registration rules start next year.", "items": [
                {"id": "holiday-reg", "title": "Holiday-rental registration rule", "summary": "Every rental needs a number.", "url": "https://example.org/rule", "date": DAY(-2), "important": True, "found": DAY(-1)}]},
            "newbuild": {"checked": DAY(-3), "items": []},
            "bonuses": {"checked": DAY(-2), "summary": "One bank bonus worth taking.", "items": [
                {"id": "bonuses-testbank", "title": "Test Bank: EUR 100 for a new account", "summary": "Deposit and two direct debits.", "url": "https://example.org/bonus", "important": True, "found": DAY(-2)}]},
            "policy": {"checked": DAY(-1), "summary": "Two calls open soon.", "items": [
                {"id": "policy-call", "title": "Adaptation call opens", "summary": "Opens next month.", "url": "https://example.org/call", "important": True, "found": DAY(0)},
                {"id": "policy-csrd", "title": "Reporting rules simplified", "summary": "Fewer firms in scope.", "url": "https://example.org/csrd"}]}},
        "companies": [{"name": "Test Fund", "bell": True}], "artists": ["Test Artist", "Quiet Band"],
        "suggestions": {"music": {"at": DAY(0), "items": [
            {"id": "g-lowtide", "name": "Low Tide Ensemble", "about": "Slow piano and strings from Ghent.", "url": "https://example.com/lowtide", "found": DAY(0),
             "date": DAY(20), "time": "20:30", "city": "Rotterdam", "venue": "Lantaren Venster", "price": "EUR 15", "based": ["Test Artist"]},
            {"id": "g-steel", "name": "Steel Drift", "about": "Handpan and field recordings.", "url": "https://example.com/steel", "handpan": True, "small": True,
             "date": DAY(6), "city": "Den Haag", "venue": "Cafe Test", "price": "free", "found": DAY(-1)},
            {"id": "m-old", "name": "Old Artist Suggestion", "about": "No date: the old kind, must not show.", "found": DAY(-2)},
            {"id": "g-past", "name": "Past Gig", "date": DAY(-1), "city": "Leiden", "found": DAY(-5)},
            {"id": "g-feed", "name": "Already In Feed", "date": DAY(9), "url": "https://example.org/", "found": DAY(0)},
            {"id": "g-quiet", "name": "Quiet Band", "about": "Already followed: must not show.", "date": DAY(4), "found": DAY(0)}]}}, "concertAlerts": {"artists": ["Quiet Band"], "notified": []},
    }
    it = lambda **k: dict({"region": "nl", "place": "", "city": "", "start": None, "end": None, "summary": "A test item.", "why": "test", "url": "https://example.org/", "found": DAY(-10)}, **k)
    crit = ["price", "repairs", "land", "wing", "surf", "nature", "weather", "flight", "rental"]
    home = lambda i, title, total, s, **k: it(**dict({"id": i, "kind": "home", "title": title, "region": "es", "area": "test", "type": "house", "total": total, "lat": 43.6, "lon": -8.0, "why": None,
                                                      "scores": [{"k": c, "s": v, "why": "Reason for " + c} for c, v in zip(crit, s)]}, **k))
    feed = {"updated": DAY(0) + "T07:00:00+02:00", "note": "test", "items": [
        it(id="ex-1", kind="exhibition", title="Stone garden show", city="Den Haag", start=DAY(-20), end=DAY(5), lat=52.08, lon=4.31),
        it(id="ex-2", kind="exhibition", title="Light and space", city="Rotterdam", start=DAY(3), end=DAY(60), found=DAY(0)),
        it(id="co-1", kind="concert", title="Quiet band live", city="Utrecht", start=DAY(12)),
        it(id="re-1", kind="restaurant", title="Test kitchen", city="Den Haag", flags=["check oats"]),
        it(id="st-1", kind="story", title="A new short story collection", region="all", pick=True),
        it(id="rl-1", kind="release", title="A quiet new album", region="all", start=DAY(15)),
        it(id="me-1", kind="meditation", title="Silent Saturday", city="Den Haag", start=DAY(4)),
        it(id="jp-1", kind="exhibition", title="Kyoto garden show", region="jp", city="Kyoto", start=DAY(-3), end=DAY(20)),
        it(id="bk-1", kind="bucket", bucket="aurora", title="Aurora window", region="eu", why="Bucket list: See the northern lights"),
        it(id="regen-1", kind="work", sub="job", title="Nature finance lead", region="eu", theme="regen"),
        it(id="handpan-1", kind="meditation", title="Handpan sound bath", city="Den Haag", region="nl", theme="handpan", start=DAY(8)),
        it(id="course-pottery", kind="course", title="Pottery wheel day", city="Den Haag", region="nl", cat="making", length="day", start=DAY(12)),
        it(id="course-yoga", kind="course", title="Yoga and wing week", city="Tarifa", region="es", cat="mind", length="week", start=DAY(40)),
        it(id="course-wing", kind="course", title="Downwind clinic week", city="Tarifa", region="es", cat="water", length="week", start=DAY(45)),
        it(id="roots-host", kind="roots", sub="stay", cat="land", title="Food forest work exchange", org="Test Farm", city="Monchique", region="pt", when="March to June", cost="20 h a week for a bed and meals", summary="Plant trees <b>and</b> dig swales.", flags=["min 2 weeks"], fit=5, found=DAY(0)),
        it(id="roots-jp", kind="roots", sub="stay", cat="community", title="Village trial week in Shikoku", city="Kamiyama", region="jp", fit=3),
        it(id="roots-open", kind="roots", sub="event", cat="community", title="Ecovillage open day", city="Den Haag", start=DAY(6), fit=4, found=DAY(-1)),
        it(id="roots-past", kind="roots", sub="event", cat="inner", title="Last week's circle", city="Den Haag", start=DAY(-6)),
        it(id="roots-sit", kind="roots", sub="event", cat="inner", title="Weekly evening sit", city="Den Haag", when="Every Wednesday evening"),
        it(id="roots-pod", kind="roots", sub="read", cat="inner", format="podcast", title="Old stories, retold", org="Test Show", region="all", fit=4),
        home("home-best", "Granary house near the lagoon", 3.4, [3, 3, 5, 4, 5, 3, 4, 3, 2], city="Moeche", price=60000, house_m2=90, plot_m2=5700, condition="light", allin=92000, built=1988, env={"woods": 40, "sea": 8.4, "hamlet": True},
             summary="Two bedrooms <b>and</b> a well.", flags=["check it was built legally"], found=DAY(0)),
        home("home-ruin", "Stone ruin in a valley", 3.1, [5, 1, 4, 4, 5, None, 4, 3, 2], city="Cedeira", price=36000, was=42000, house_m2=102, plot_m2=4914, condition="rebuild", allin=167000, found=DAY(-1)),
        home("home-flat", "Flat by the harbour", 2.6, [4, 5, 1, 4, 4, 1, 4, 3, 2], city="Cedeira", price=55000, type="apartment", house_m2=60, condition="ready"),
        *[home("home-more-%d" % i, "Extra house %d" % i, 2.0, [2] * 9, city="Narón", price=40000 + i, house_m2=80, plot_m2=900) for i in range(5)],
        it(id="jpeu-1", kind="work", sub="call", title="EU–Japan climate-tech joint call", region="jp", jpeu=True, end=DAY(30)),
        it(id="wing-1", kind="freelance", sub="freelance", title="Weekend wing instructor", region="nl", theme="wing", end=DAY(60)),
        it(id="eco-1", kind="work", sub="call", title="Mentor pool for a climate accelerator", region="eu", end=DAY(20), eco=True, eco_role="mentor"),
        it(id="wk-1", kind="work", title="Adaptation finance forum", region="eu", start=DAY(30), org="Delta Works Co"),
        it(id="test-freelance-later", kind="freelance", region="eu", title="Test lead, later deadline", end=DAY(40), org="Test Fund", fit=4, why="Senior role in adaptation finance."),
        it(id="test-freelance-soon", kind="freelance", title="Test lead, deadline soon", end=DAY(9), found=DAY(0)),
    ], "gone": [it(id="gone-1", kind="exhibition", title="Closed gallery show", city="Den Haag", gone=True, day=DAY(-1))]}
    taste = {"updated": DAY(-1), "learned": ["Likes quiet art."], "more": ["garden"], "less": ["crowds"]}
    idea = lambda **k: dict({"summary": "A test idea.", "why": "test", "url": "https://example.org/", "found": DAY(-5), "fit": 3}, **k)
    things = {"updated": DAY(0) + "T07:00:00+02:00", "note": "test", "ideas": [
        idea(id="do-garden", cat="calm", title="Moss garden open days", city="Den Haag", start=DAY(2), end=DAY(12), lat=52.09, lon=4.33, fit=5, major=True),
        idea(id="do-dance", cat="stage", title="Dance premiere", city="Den Haag", start=DAY(5), lat=52.077, lon=4.317, fit=4),
        idea(id="do-gig", cat="music", title="Small gig in a church", city="Den Haag", start=DAY(1), fit=2),
        idea(id="do-walk", cat="outdoors", title="Dawn in the dunes", city="Wassenaar", when="Any clear morning", fit=4, fresh=True),
        idea(id="do-kusama", cat="art", title="Infinity rooms retrospective", city="Amsterdam", start=DAY(-10), end=DAY(90), lat=52.358, lon=4.88, fit=5, travel="About 50 min by train"),
        idea(id="do-dance-ams", cat="music", title="Big dance festival", city="Amsterdam", start=DAY(20), end=DAY(24), lat=52.37, lon=4.9, fit=3),
        idea(id="do-utrecht", cat="festival", title="Adventurous music festival", city="Utrecht", start=DAY(35), end=DAY(38), lat=52.09, lon=5.11, fit=4, prep=True),
        idea(id="do-past", cat="art", title="Closed show", city="Den Haag", start=DAY(-30), end=DAY(-1), fit=5),
        idea(id="do-far", cat="outdoors", title="Far-off plunge", city="Den Haag", start=DAY(90), fit=5),
        idea(id="do-far-book", cat="music", title="Far-off festival that sells out", city="Den Haag", start=DAY(120), end=DAY(122), fit=5, prep="Tickets sell out in autumn"),
    ]}
    gear = {"updated": DAY(0) + "T08:10:00+02:00", "ads": [
        {"id": "mp-1", "site": "marktplaats", "country": "nl", "type": "wing", "brand": "Gong", "title": "Gong Plus 5.0 wing", "price": 260, "size": "5.0 m²", "location": "Utrecht", "posted": DAY(0), "found": DAY(0), "url": "https://www.marktplaats.nl/v/test-1", "match": "hit", "note": "Gong, so up to €350"},
        {"id": "2dh-1", "site": "2dehands", "country": "be", "type": "board", "title": "Hard wingboard 110 L", "price": 300, "size": "110 L", "location": "Gent", "posted": DAY(-2), "found": DAY(-2), "url": "https://www.2dehands.be/v/test-2", "match": "hit"},
        {"id": "ka-1", "site": "kleinanzeigen", "country": "de", "type": "foil", "title": "Foil komplett <b>bold</b>", "price": 200, "location": "Kleve", "posted": DAY(-1), "found": DAY(-1), "url": "https://www.kleinanzeigen.de/s-anzeige/test-3", "match": "maybe", "note": "Front wing size not stated", "shipping": True},
        {"id": "mp-2", "site": "marktplaats", "country": "nl", "type": "wing", "title": "Cheap 5 m wing", "price": 150, "size": "5.0 m²", "location": "Leiden", "posted": DAY(-30), "found": DAY(0), "url": "https://www.marktplaats.nl/v/test-4", "match": "maybe"},
        {"id": "mp-3", "site": "marktplaats", "country": "nl", "type": "wing", "title": "Pricey 5 m wing", "price": 280, "was": 320, "size": "5.0 m²", "location": "Leiden", "posted": DAY(-3), "found": DAY(-3), "url": "https://www.marktplaats.nl/v/test-5", "match": "maybe"},
        {"id": "bad-1", "site": "marktplaats", "type": "wing", "title": "No link ad", "price": 100, "url": "javascript:alert(1)", "match": "hit"},
        {"id": "mp-seat-1", "search": "car-seats", "site": "marktplaats", "country": "nl", "type": "interior", "title": "Full leather interior, test car", "price": 350, "location": "Delft", "found": DAY(0), "url": "https://www.marktplaats.nl/v/test-seat-1", "match": "hit"},
        {"id": "sl-seat-3", "search": "car-seats", "site": "sloperij", "seller": "Test sloperij", "country": "nl", "type": "seat", "title": "Front seats L+R, leather", "price": 290, "location": "Rotterdam", "found": DAY(0), "url": "https://example.org/sloperij/seat", "match": "hit", "warranty": "3 months"},
        {"id": "ka-seat-2", "search": "car-seats", "site": "kleinanzeigen", "country": "de", "type": "interior", "title": "Ledersitze from a sister model", "price": 200, "location": "Aachen", "found": DAY(-1), "url": "https://www.kleinanzeigen.de/s-anzeige/test-seat-2", "match": "maybe", "note": "Sister model: rails differ"},
    ]}
    return {"interests": interests, "feed": feed, "taste": taste, "things": things, "gear": gear}


FIX = fixtures()
CFG = FIX["interests"]
SPOTS = CFG["wind"]["spots"]
SITE = None   # temp copy of the repo, built by build_site()
PASS = None   # test passphrase
KEYB64 = None # derived key, as the app stores it


def build_site():
    """Copy radar/ and functions/ into a temp dir and encrypt the made-up data there with a fresh test passphrase."""
    global SITE, PASS, KEYB64
    SITE = tempfile.mkdtemp(prefix="radar-site-")
    shutil.copytree(os.path.join(ROOT, "radar"), os.path.join(SITE, "radar"), ignore=shutil.ignore_patterns(".plain", "data", "vault.json", "__pycache__"))
    shutil.copytree(os.path.join(ROOT, "functions"), os.path.join(SITE, "functions"))
    tool = os.path.join(SITE, "radar", "tools", "vault.mjs")
    env = dict(os.environ); env.pop("RADAR_KEY", None)
    PASS = subprocess.run(["node", tool, "init"], capture_output=True, text=True, env=env, check=True).stdout.strip()
    plain = os.path.join(SITE, "radar", ".plain"); os.makedirs(plain)
    for n, v in FIX.items():
        json.dump(v, open(os.path.join(plain, n + ".json"), "w"))
    env["RADAR_KEY"] = PASS
    subprocess.run(["node", tool, "lock"], capture_output=True, text=True, env=env, check=True)
    shutil.rmtree(plain)
    meta = json.load(open(os.path.join(SITE, "radar", "vault.json")))
    json.dump({"budget": 5, "spent": 1.2, "mode": "api", "by_task": {"daily": [3, 0.24], "concerts": [1, 0.021], "app": [2, 0.03]}, "month": DAY(0)[:7], "updated": DAY(0) + "T08:00:00Z",
               "tasks": {"daily": {"at": DAY(0) + "T05:52:00Z", "result": "ok", "cost": 0.12, "added": 9}, "courses": {"at": DAY(0) + "T08:00:00Z", "result": "ok", "cost": 0.05, "added": 0},
                         "work": {"at": DAY(0) + "T07:00:00Z", "result": "ok", "cost": 0.1, "added": 4}},
               "quality": {"courses": [{"at": DAY(-4), "added": 6, "ok": True}, {"at": DAY(-1), "added": 0, "ok": True}, {"at": DAY(0), "added": 0, "ok": True}],
                           "work": [{"at": DAY(-3), "added": 5, "ok": True}, {"at": DAY(0), "added": 4, "ok": True}]}},
              open(os.path.join(SITE, "radar", "status.json"), "w"))
    KEYB64 = base64.b64encode(hashlib.pbkdf2_hmac("sha256", PASS.encode(), base64.b64decode(meta["salt"]), meta["iter"], 32)).decode()


def unseal(body):
    """Open a sealed note the way the Claude tasks do."""
    env = dict(os.environ, RADAR_KEY=PASS)
    return subprocess.run(["node", os.path.join(SITE, "radar", "tools", "vault.mjs"), "open", body], capture_output=True, text=True, env=env).stdout

failures = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


# --- Server ------------------------------------------------------------------------------------
def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=SITE))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


# --- Mock data -----------------------------------------------------------------------------------
def forecast():
    """Seven days of hourly wind per spot: calm, wingfoil, windsurf and offshore days."""
    start = datetime.date.today()
    out = []
    for si, _ in enumerate(SPOTS):
        t, kn, g, d = [], [], [], []
        for day in range(7):
            base = [4, 14, 24, 15, 8, 17, 33][(day + si) % 7]
            direction = 90 if day == 4 else 250
            for h in range(24):
                t.append("%sT%02d:00" % (start + datetime.timedelta(days=day), h))
                v = max(1, base + 4 * math.sin((h - 6) / 24 * 2 * math.pi))
                kn.append(round(v, 1)); g.append(round(v * 1.35, 1)); d.append(direction)
        out.append({"hourly": {"time": t, "wind_speed_10m": kn, "wind_gusts_10m": g, "wind_direction_10m": d}})
    return out


def trip_forecast(url):
    """16 days for the windsurf trip scout: windsurf wind from each spot's first good direction on two days in three."""
    spots = json.load(open(os.path.join(ROOT, "radar", "trips.json")))["spots"]
    start = datetime.date.today()
    out = []
    for si, sp in enumerate(spots):
        g = sp["good"][0]; d = (g[0] + g[1]) / 2
        t, kn, dd = [], [], []
        for day in range(16):
            base = 8 if (day + si) % 3 == 0 else 24
            for h in range(24):
                t.append("%sT%02d:00" % (start + datetime.timedelta(days=day), h)); kn.append(base); dd.append(d)
        days = [str(start + datetime.timedelta(days=i)) for i in range(16)]
        out.append({"hourly": {"time": t, "wind_speed_10m": kn, "wind_direction_10m": dd},
                    "daily": {"time": days, "temperature_2m_max": [16 if sp["lat"] > 45 else 23] * 16}})
    return out


def weather_days():
    """Daily weather for Go and This week: today wet, tomorrow dry and mild, then mixed."""
    start = datetime.date.today()
    days = [str(start + datetime.timedelta(days=i)) for i in range(8)]
    return {"daily": {"time": days, "precipitation_sum": [9, 0, 2, 0, 0, 5, 0, 0], "precipitation_probability_max": [90, 10, 50, 5, 10, 80, 0, 0],
                      "temperature_2m_max": [9, 13, 11, 12, 10, 8, 11, 12], "wind_gusts_10m_max": [40] * 8}}


def meteo(route):
    u = route.request.url
    body = weather_days() if "precipitation_sum" in u else trip_forecast(u) if "forecast_days=16" in u else forecast()
    route.fulfill(status=200, headers=JSONH, body=json.dumps(body))


def marine_route(route):
    u = route.request.url
    if "sea_surface_temperature_max&" in u and "wave_height" not in u:  # the trip scout: one entry per location asked
        n = len(urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["latitude"][0].split(","))
        start = datetime.date.today()
        body = [{"daily": {"time": [str(start + datetime.timedelta(days=i)) for i in range(7)], "sea_surface_temperature_max": [19.6] * 7}} for _ in range(n)]
    else:
        body = marine()
    route.fulfill(status=200, headers=JSONH, body=json.dumps(body))


def marine():
    from zoneinfo import ZoneInfo  # the forecast's days are Amsterdam days, like the app's
    start = datetime.datetime.now(ZoneInfo("Europe/Amsterdam")).date()
    days = [str(start + datetime.timedelta(days=i)) for i in range(7)]
    return [{"daily": {"time": days, "sea_surface_temperature_max": ([None, 15.4, 15.2] if i == 0 else [14.1] * 3) + [14.0] * 4,
                       "wave_height_max": [0.6, 1.4, 0.9, 0.5, 0.4, 1.1, 2.0], "wave_period_max": [5, 9, 6, 5, 4, 8, 11],
                       "wave_direction_dominant": [280] * 7}} for i, _ in enumerate(SPOTS)]


def osm(kind, name, lat, lon, **tags):
    t = {"name": name}
    t.update({k.replace("__", ":"): v for k, v in tags.items()})
    return {"type": kind, "id": abs(hash(name)) % 10 ** 8, "lat": lat, "lon": lon, "tags": t} if kind == "node" else \
        {"type": kind, "id": abs(hash(name)) % 10 ** 8, "center": {"lat": lat, "lon": lon}, "tags": t}


OVERPASS = {"elements": [
    osm("way", "Kyoto National Museum", 34.9899, 135.7732, tourism="museum", wikidata="Q1057393"),
    osm("node", "Gallery Nichinichi", 35.0060, 135.7760, tourism="gallery", website="https://example.org/nichinichi"),
    osm("node", "Wave form", 35.0071, 135.7790, tourism="artwork", artwork_type="sculpture"),
    osm("way", "Kennin-ji", 35.0005, 135.7736, amenity="place_of_worship", religion="buddhist", denomination="rinzai", wikidata="Q1136418"),
    osm("way", "Murin-an", 35.0117, 135.7883, leisure="garden", **{"garden__style": "japanese"}),
    osm("node", "Green leaf café", 35.0040, 135.7770, amenity="cafe", cuisine="coffee_shop", opening_hours="Tu-Su 09:00-17:00",
        **{"diet__vegan": "only", "diet__gluten_free": "yes"}),
    osm("node", "Hoshino noodle bar", 35.0080, 135.7700, amenity="restaurant", cuisine="noodle", **{"diet__vegetarian": "yes"}),
    osm("node", "Plain diner", 35.0081, 135.7701, amenity="restaurant"),
    osm("node", "Shogunzuka viewpoint", 35.0020, 135.7900, tourism="viewpoint"),
    osm("way", "Maruyama Park", 35.0037, 135.7810, leisure="park", wikidata="Q1066890"),
]}
WIKI = {"batchcomplete": True, "query": {"pages": [
    {"pageid": 1, "title": "Kyoto National Museum", "description": "Art museum in Kyoto, Japan", "coordinates": [{"lat": 34.9900, "lon": 135.7730}]},
    {"pageid": 2, "title": "Ryōan-ji", "description": "Zen temple in Kyoto, Japan", "coordinates": [{"lat": 35.0345, "lon": 135.7182}]},
    {"pageid": 3, "title": "Kamo River", "description": "River in Kyoto Prefecture, Japan", "coordinates": [{"lat": 35.0050, "lon": 135.7710}]},
    {"pageid": 4, "title": "Kyoto Station", "description": "Railway station in Kyoto, Japan", "coordinates": [{"lat": 34.9858, "lon": 135.7588}]},
    {"pageid": 5, "title": "Kyoto Tower", "description": "Observation tower in Kyoto, Japan", "coordinates": [{"lat": 34.9875, "lon": 135.7593}]},
    {"pageid": 6, "title": "Nanzen-ji", "description": "Buddhist temple in Kyoto, Japan", "coordinates": [{"lat": 35.0110, "lon": 135.7940}]},
    {"pageid": 7, "title": "Gion", "description": "District of Kyoto, Japan", "coordinates": [{"lat": 35.0037, "lon": 135.7750}]},
]}}
NOMINATIM = {"lat": "35.0116", "lon": "135.7681", "address": {"city": "Kyoto", "state": "Kyoto Prefecture", "country": "Japan"}}


def signed_ok(req, path):
    """What functions/api/note.js checks: X-Radar-Sig = HMAC(HMAC(vault key, "radar-auth-v1"), time\npath\nbody)."""
    auth = hmac.new(base64.b64decode(KEYB64), b"radar-auth-v1", hashlib.sha256).digest()
    t, sig = req.headers.get("x-radar-time", ""), req.headers.get("x-radar-sig", "")
    want = hmac.new(auth, ("%s\n%s\n%s" % (t, path, req.post_data or "")).encode(), hashlib.sha256).hexdigest()
    return bool(t) and abs(time.time() - int(t)) < 300 and hmac.compare_digest(sig, want)


class Mocks:
    """Routes every outside request of a page; records notes sent to /api/note and GitHub."""

    def __init__(self, page, overpass_up=True):
        self.notes, self.github, self.overpass_hits = [], [], []
        self.overpass_up = overpass_up
        r = page.route
        r("**/api.open-meteo.com/**", meteo)
        r("**/marine-api.open-meteo.com/**", marine_route)
        for host in ("overpass-api.de", "overpass.kumi.systems", "overpass.private.coffee"):
            r("**/%s/**" % host, self.overpass)
        r("**/en.wikipedia.org/**", lambda x: x.fulfill(status=200, headers=JSONH, body=json.dumps(WIKI)))
        r("**/nominatim.openstreetmap.org/**", lambda x: x.fulfill(status=200, headers=JSONH, body=json.dumps(NOMINATIM)))
        r("**/api/note", self.note)
        r("**/api/scout", lambda x: x.fulfill(status=404, headers=JSONH, body='{"error":"not set up"}'))
        r("**/api.github.com/**", self.gh)
        r("**/fonts.googleapis.com/**", lambda x: x.fulfill(status=200, headers={"content-type": "text/css", "access-control-allow-origin": "*"}, body=""))
        r("**/fonts.gstatic.com/**", lambda x: x.abort())

    def overpass(self, route):
        self.overpass_hits.append(route.request.url.split("/")[2])
        if not self.overpass_up:
            return route.fulfill(status=504, headers=JSONH, body="{}")
        route.fulfill(status=200, headers=JSONH, body=json.dumps(OVERPASS))

    def note(self, route):
        if route.request.method != "POST":
            return route.fulfill(status=405, body="")
        if getattr(self, "note_status", None):  # simulate a server that isn't set up (503) or a bad note (400)
            return route.fulfill(status=self.note_status, headers=JSONH, body='{"error":"x"}')
        if not signed_ok(route.request, "/api/note"):  # like the real function: unsigned notes are refused
            return route.fulfill(status=401, headers=JSONH, body='{"error":"not allowed"}')
        self.notes.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=201, headers=JSONH, body='{"ok":true}')

    def gh(self, route):
        req = route.request
        if req.method == "POST":
            self.github.append({"auth": req.headers.get("authorization"), "body": json.loads(req.post_data or "{}")})
            return route.fulfill(status=201, headers=JSONH, body="{}")
        route.fulfill(status=200, headers=JSONH, body='{"full_name":"x/Almanac"}')


# --- Static checks -----------------------------------------------------------------------------------
def static_checks():
    for f in ["vault.json", "manifest.webmanifest"] + ["data/%s.enc.json" % n for n in ("interests", "feed", "taste", "things", "gear", "tasks")]:
        try:
            j = json.load(open(os.path.join(ROOT, "radar", f))); check(True, "%s is valid JSON" % f)
            if f.startswith("data/"):
                check(set(j) == {"v", "iv", "ct"}, "%s holds only ciphertext" % f)
        except Exception as e:
            check(False, "%s is valid JSON (%s)" % (f, e))
    plain = [f for f in ("interests.json", "feed.json", "taste.json", "things.json") if os.path.exists(os.path.join(ROOT, "radar", f))]
    check(not plain, "no plain data files in radar/ %s" % plain)
    ign = subprocess.run(["git", "-C", ROOT, "check-ignore", "-q", "radar/.plain/feed.json"]).returncode
    check(ign == 0, "radar/.plain/ is git-ignored")
    for f in sorted(glob.glob(os.path.join(ROOT, "radar", "js", "*.js"))):
        r = subprocess.run(["node", "--input-type=module", "--check"], stdin=open(f), capture_output=True, text=True)
        check(r.returncode == 0, "node --check %s %s" % (os.path.relpath(f, ROOT), r.stderr.strip()))
    for f in [os.path.join(ROOT, "radar", "tools", "vault.mjs")] + glob.glob(os.path.join(ROOT, "functions", "api", "*.js")):
        r = subprocess.run(["node", "--input-type=module", "--check"], stdin=open(f), capture_output=True, text=True)
        check(r.returncode == 0, "node --check %s %s" % (os.path.relpath(f, ROOT), r.stderr.strip()))
    r = subprocess.run(["node", "--check", os.path.join(ROOT, "radar", "sw.js")], capture_output=True, text=True)
    check(r.returncode == 0, "node --check radar/sw.js " + r.stderr.strip())
    r = subprocess.run(["node", os.path.join(ROOT, "radar", "tools", "test_functions.mjs")], capture_output=True, text=True)
    check(r.returncode == 0, "Cloudflare functions only accept signed requests (test_functions.mjs) " + (r.stdout + r.stderr).strip()[-600:])
    idx = open(os.path.join(ROOT, "radar", "index.html")).read()
    check('var APP_VERSION="' in idx, "index.html carries the APP_VERSION line older copies look for")
    sw = open(os.path.join(ROOT, "radar", "sw.js")).read()
    missing = [os.path.relpath(f, os.path.join(ROOT, "radar")) for f in glob.glob(os.path.join(ROOT, "radar", "js", "*.js"))
               if '"%s"' % os.path.relpath(f, os.path.join(ROOT, "radar")) not in sw]
    check(not missing, "service worker precaches every module %s" % missing)
    safety = os.path.join(ROOT, "tools", "safety_check.py")
    files = sorted(glob.glob(os.path.join(ROOT, "radar", "*.html")) + glob.glob(os.path.join(ROOT, "radar", "*.css")) +
                   glob.glob(os.path.join(ROOT, "radar", "*.js")) + glob.glob(os.path.join(ROOT, "radar", "js", "*.js")) +
                   glob.glob(os.path.join(ROOT, "radar", "*.json")) + glob.glob(os.path.join(ROOT, "functions", "api", "*.js")))
    r = subprocess.run([sys.executable, safety] + files, capture_output=True, text=True)
    check(r.returncode == 0 and "0 problem(s), 0 warning(s)" in r.stdout, "safety check: " + r.stdout.strip().splitlines()[-1])


# --- Browser helpers ------------------------------------------------------------------------------------
def new_page(browser, base, scheme="light", geo=True, welcomed=True, width=390, height=844, unlocked=True, coords=None):
    ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2, color_scheme=scheme,
                              service_workers="block", geolocation=(coords or KYOTO) if geo else None,
                              permissions=["geolocation"] if geo else [], accept_downloads=True)
    if welcomed:
        ctx.add_init_script("try{localStorage.setItem('radar-welcomed','true')}catch(e){}")
    if unlocked:
        ctx.add_init_script("try{if(!sessionStorage.getItem('t-keyed')){localStorage.setItem('radar-key',JSON.stringify('%s'));sessionStorage.setItem('t-keyed','1')}}catch(e){}" % KEYB64)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    return ctx, page, errors


def real_errors(errors):
    return [e for e in errors if "net::ERR" not in e and "Failed to load resource" not in e]


AUDIT = {"runs": 0}


def audit(page, where):
    """Every 'new' signal must lead somewhere you can reach (the owner, 11 Dec: "pick up on things like this
    yourself"): each tab's number equals what the pill can find, and on the open tab the pill shows that same number.
    Runs on every tab switch in the tests; a mismatch fails the run with the place it happened."""
    js = """async () => {
      if (!document.querySelector('.tabs') || document.body.classList.contains('locked')) return null;
      let m; try { m = await import('./js/fresh.js'); } catch (e) { return null; }
      const out = {}, cur = m.freshTab();
      for (const t of ['discover', 'roots', 'work', 'saved']) {
        const c = document.querySelector('.tab[data-v="' + t + '"] .count');
        out[t] = [c ? parseInt(c.textContent, 10) : 0, m.newCount(t)];
      }
      const p = document.getElementById('newJump');
      out.pill = [cur, p && !p.hidden && p.getClientRects().length && getComputedStyle(p).opacity !== '0' ? parseInt(p.textContent, 10) : 0];
      return out;
    }"""
    for attempt in range(4):  # counts settle about 120 ms after a list changes
        r = page.evaluate(js)
        if r is None:
            return
        bad = [t for t in ("discover", "roots", "work", "saved") if r[t][0] != min(r[t][1], 99)]
        cur, pn = r["pill"]
        sheet = page.evaluate("() => document.body.classList.contains('locked')")  # the pill steps aside for sheets
        if cur in r and pn != (0 if sheet else r[cur][1]):
            bad.append("pill on " + cur)
        if not bad:
            AUDIT["runs"] += 1
            return
        page.wait_for_timeout(200)
    check(False, "%s: new-thing counts disagree (%s): %s" % (where, ", ".join(bad), r))


def tab(page, name):
    if name == "wind":  # the full forecast sits behind Today since 27 Dec
        page.click('.tab[data-v="today"]'); page.click("#windMore")
    else:
        page.click('.tab[data-v="%s"]' % name)
    page.wait_for_timeout(150)
    audit(page, "after opening " + name)


def swipe(page, selector, dx):
    """Swipe a row sideways with touch pointer events (the app ignores mouse drags)."""
    page.evaluate("""([sel, dx]) => {
      const row = document.querySelector(sel); row.scrollIntoView({ block: "center" });
      const r = row.getBoundingClientRect(), y = r.top + r.height / 2, x = r.left + r.width / 2;
      const el = document.elementFromPoint(x, y); // where a finger lands (often the row's stretched title button)
      const ev = (t, x) => el.dispatchEvent(new PointerEvent(t, { pointerType: "touch", clientX: x, clientY: y, bubbles: true }));
      ev("pointerdown", x); for (let i = 1; i <= 6; i++) ev("pointermove", x + dx * i / 6); ev("pointerup", x + dx);
    }""", [selector, dx])


def near(page):
    tab(page, "discover"); page.click('#panes [data-p="near"]'); page.wait_for_timeout(100); page.click("#nearBtn")


def shot(page, name, full=True):
    page.screenshot(path=os.path.join(OUT, name), full_page=full)


# --- Suites -------------------------------------------------------------------------------------------------
def tabs_suite(browser, site, scheme):
    ctx, page, errors = new_page(browser, site, scheme, welcomed=False)
    m = Mocks(page)
    page.goto(site); page.wait_for_selector("#welcome.show", timeout=5000)
    shot(page, "welcome-%s.png" % scheme, False)
    page.click("#wSkip"); page.reload(); page.wait_for_timeout(500)
    check(not page.is_visible("#welcome"), "%s: welcome stays away after skipping" % scheme)

    page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=5000)
    check("Reading the wind" not in page.inner_text("#lead"), "%s: lead sentence filled" % scheme)
    check(page.locator("#act .mini").count() >= 2, "%s: Act now lists things to act on" % scheme)
    act = page.inner_text("#act")
    check("Test lead, deadline soon" in act and "Aurora window" in act, "%s: Act now has the near deadline and the bucket moment" % scheme)
    check("Far-off festival that sells out" in act or "Adventurous music festival" in act, "%s: Act now lists tickets to book" % scheme)
    check(page.is_visible("#brief") and "Decide" in page.inner_text("#brief"), "%s: morning brief shown" % scheme)
    check("updated" in page.inner_text("#fresh"), "%s: freshness line shown" % scheme)
    check(page.locator("#todayWind .bar.wing").count() > 0 and page.locator("#todayWind .bar.off").count() > 0, "%s: ribbons show wingfoil and wrong-direction hours" % scheme)
    check(page.locator("#nearBtn").count() == 1 and not page.is_visible("#nearBtn"), "%s: Look around moved out of Today" % scheme)
    shot(page, "today-%s.png" % scheme)
    shot(page, "today-%s-top.png" % scheme, False)

    tab(page, "wind")
    check("°C" in page.inner_text("#windAll"), "%s: water temperature shown" % scheme)
    check("wetsuit" in page.inner_text("#windAll"), "%s: wetsuit hint shown" % scheme)
    check(page.locator("#windAll .spot").first.locator(".waves .wv").count() >= 6 and page.locator("#windAll .spot").first.locator(".waves .wv.on").count() >= 2, "%s: wave heights per day, surfable days bold" % scheme)
    check(page.locator('#windAll .spot[data-spot="inland"] .waves').count() == 0, "%s: lakes have no wave row" % scheme)
    page.wait_for_selector("#windTrips .trip", timeout=8000)
    check(page.locator('#windTrips [data-k="weekend"] .trip').count() >= 1, "%s: trip scout finds a weekend by car" % scheme)
    check(page.locator('#windTrips [data-k="week"] .trip').count() >= 1 and "€" in page.inner_text('#windTrips [data-k="week"]'), "%s: trip scout finds 4-7 day trips with a cost" % scheme)
    check("°C air" in page.inner_text("#windTrips") and "windsurf" in page.inner_text("#windTrips"), "%s: trips show windsurf days and temperature" % scheme)
    page.wait_for_function("document.querySelector('#windTrips').innerText.includes('°C water')", timeout=5000)
    check("20 °C water" in page.inner_text("#windTrips"), "%s: trips show the water temperature" % scheme)
    page.locator("#windTrips .trip .open").first.click(); page.wait_for_selector("#sheet.show .trip-days", timeout=3000)
    check(page.locator("#sheetBody .trip-days li").count() >= 2, "%s: trip details list the days" % scheme)
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    n0 = page.locator("#windTrips .trip").count(); name0 = page.locator("#windTrips .trip h3").first.inner_text()
    swipe(page, "#windTrips .trip", -160); page.wait_for_timeout(400)
    check(name0 not in page.inner_text("#windTrips h3") if page.locator("#windTrips .trip").count() else True, "%s: swiping left hides a trip spot" % scheme)
    check(page.is_visible("#tripUnhide"), "%s: hidden spots can be shown again" % scheme)
    page.click("#undoBtn"); page.wait_for_timeout(400)
    check(page.locator("#windTrips .trip").count() == n0, "%s: Undo brings the trip spot back" % scheme)
    shot(page, "wind-trips-%s.png" % scheme)
    check(page.locator("#v-wind #weekend").count() == 0, "%s: weekend planner moved off Wind" % scheme)
    check(page.locator("#windPlace .pill").all_inner_texts() == ["Home spots", "Where I am", "Search a place", "Edit"], "%s: Wind has a place switch with Edit" % scheme)
    # Edit home spots: move the first one down
    first = page.locator("#windAll .spot-name").first.inner_text()
    page.click('#windPlace [data-wp="edit"]'); page.wait_for_selector("#sheet.show .edit-spots", timeout=3000); page.wait_for_timeout(400)
    page.locator("#sheetBody [data-down]").first.click(); page.wait_for_timeout(500)
    page.keyboard.press("Escape"); page.wait_for_timeout(500)
    check(page.locator("#windAll .spot-name").nth(1).inner_text() == first, "%s: Edit moves a home spot down" % scheme)
    check(json.loads(page.evaluate("localStorage.getItem('radar-settings')"))["homeSpots"]["order"][1] == "beach", "%s: home spot order kept on the phone" % scheme)
    page.click('#windPlace [data-wp="edit"]'); page.wait_for_selector("#sheet.show .edit-spots", timeout=3000); page.wait_for_timeout(400)
    page.locator("#sheetBody [data-up]").nth(1).click(); page.wait_for_timeout(500)
    page.keyboard.press("Escape"); page.wait_for_timeout(500)
    check(page.locator("#windAll .spot-name").first.inner_text() == first, "%s: and back up again" % scheme)
    page.locator("#windAll .spot").first.locator(".rday").nth(1).click(); page.wait_for_timeout(300)
    check(page.is_visible("#windAll .detail svg"), "%s: hourly chart opens" % scheme)
    check("Waves up to 1.4 m, 9 s" in page.inner_text("#windAll .detail"), "%s: day details give the waves" % scheme)
    check(page.locator("#v-wind #gear").count() == 0, "%s: gear moved out of Wind" % scheme)
    shot(page, "wind-%s.png" % scheme, False)
    shot(page, "wind-%s-full.png" % scheme)

    tab(page, "discover")
    check(page.is_visible("#pane-foryou") and page.locator("#forYou .item").count() >= 5, "%s: Discover opens on the For you feed" % scheme)
    check(not page.is_visible("#tripBar"), "%s: no trip banner at home" % scheme)
    check("Because:" in page.inner_text("#forYou"), "%s: For you says why each item is there" % scheme)
    check(page.locator("#forYou .item h3").first.inner_text() in ("Aurora window", "Stone garden show", "Light and space"), "%s: For you ranks the best first" % scheme)
    shot(page, "foryou-%s.png" % scheme, False)
    page.click('#panes [data-p="read"]'); page.wait_for_timeout(150)
    check(page.locator('#kinds .pill:has-text("Freelance")').count() == 0 and page.locator('#kinds .pill:has-text("Art")').count() == 0, "%s: Read & listen has no work or go-to kinds" % scheme)
    check(page.locator('#regions .pill:has-text("Japan")').count() == 1, "%s: Japan filter shows while the focus is Japan" % scheme)
    check(page.locator('#forRegions .pill').count() >= 3, "%s: For you has location filters from the items" % scheme)
    feed_titles = page.locator("#feed .item h3").all_inner_texts()
    check(feed_titles and not any(t in feed_titles for t in ("Stone garden show", "Quiet band live", "Test kitchen", "Aurora window")), "%s: Read & listen leaves out things to go to %s" % (scheme, feed_titles))
    n_all = page.locator("#feed .item").count()
    page.click('#kinds .pill:has-text("Books")'); page.wait_for_timeout(150)
    check(0 < page.locator("#feed .item").count() < n_all, "%s: Books filter narrows the list" % scheme)
    page.click('#kinds .pill:has-text("Everything")'); page.wait_for_timeout(150)
    shot(page, "read-%s.png" % scheme, False)
    page.click('#panes [data-p="go"]'); page.wait_for_timeout(150)
    go = page.inner_text("#doAll")
    check("Stone garden show" in go and "Test kitchen" in go, "%s: Go merges the feed's exhibitions and food into the list" % scheme)
    check("Kyoto garden show" in go, "%s: trip items show in Go while the trip lasts" % scheme)
    page.fill("#q", "stone garden"); page.wait_for_timeout(150)
    check(page.locator("#doAll .idea").count() == 1, "%s: search narrows Discover" % scheme)
    check(page.is_visible("#qClear"), "%s: search shows a clear button" % scheme)
    page.click("#qClear"); page.wait_for_timeout(150)
    check(page.input_value("#q") == "" and page.locator("#doAll .idea").count() > 1 and not page.is_visible("#qClear"), "%s: clear empties the search" % scheme)
    shot(page, "discover-%s.png" % scheme, False)

    check(page.locator('.tab[data-v="work"] .count').count() == 1, "%s: Work tab counts new leads" % scheme)
    tab(page, "work")
    check(page.is_visible("#workNew") and page.locator("#workNewList .item").count() >= 1, "%s: New leads section at the top of Work" % scheme)
    check(page.locator("#workNewList .item .fresh").count() >= 1, "%s: new leads carry a New label" % scheme)
    check(page.is_visible("#newJump") and re.match(r"\d+ new", page.inner_text("#newJump")), "%s: a pill says how many new things this tab has" % scheme)
    check(page.locator("#v-work .is-new").count() >= 1, "%s: new rows are highlighted" % scheme)
    page.click("#newJump"); page.wait_for_timeout(200)
    check(page.locator("#v-work .flash").count() == 1, "%s: the pill jumps to a new row" % scheme)
    shot(page, "newjump-%s.png" % scheme)
    # each new thing counts as seen after about a second on screen; then the Work number goes
    for i in range(page.locator("#v-work [data-fresh] .fresh:not(.seen)").count()):
        el = page.locator("#v-work [data-fresh]:visible:has(.fresh:not(.seen))").first
        if not el.count(): break
        el.scroll_into_view_if_needed(); page.wait_for_timeout(1400)
    check(page.locator('.tab[data-v="work"] .count').count() == 0, "%s: seen new things clear the Work number" % scheme)
    check(not page.is_visible("#newJump"), "%s: the pill goes once everything is seen" % scheme)
    # a new row you can't get to (in the hidden Tune box or a hidden block) must not light up a tab
    page.evaluate("""() => { const t = new Date().toISOString().slice(0, 10);
      const a = document.createElement('article'); a.dataset.fresh = 'f:ghost-1'; a.dataset.found = t; a.dataset.fk = 'idea';
      document.querySelector('#tuneWorkBox').appendChild(a);
      const h = document.createElement('div'); h.hidden = true; const b = a.cloneNode(); b.dataset.fresh = 'f:ghost-2'; h.appendChild(b);
      document.querySelector('#v-work').appendChild(h); }""")
    page.wait_for_timeout(500)
    check(page.locator('.tab[data-v="work"] .count').count() == 0 and not page.is_visible("#newJump"), "%s: hidden rows don't count as new" % scheme)
    check(page.locator("#v-work .fresh:visible").count() >= 1, "%s: New labels stay while you're still on the tab" % scheme)
    page.evaluate("import('./js/fresh.js').then((m) => m.flushSeen(true))"); page.wait_for_timeout(5000)
    seen_notes = [unseal(n["body"]) for n in m.notes if n.get("label") == "radar-track" and '"seen"' in unseal(n["body"])]
    check(seen_notes and "f:test-freelance-soon" in seen_notes[-1], "%s: what you've seen goes sealed to Radar's tasks" % scheme)
    tab(page, "today"); page.wait_for_timeout(200); tab(page, "work"); page.wait_for_timeout(200)
    check(not page.is_visible("#workNew") and page.locator("#v-work .fresh:visible:not(.gone)").count() == 0, "%s: seen leads lose their New label" % scheme)
    tab(page, "today"); page.wait_for_timeout(500)
    check("new lead" not in page.inner_text("#brief") and page.locator('.tab[data-v="work"] .count').count() == 0, "%s: Today's brief drops leads you've seen" % scheme)
    tab(page, "work"); page.wait_for_timeout(200)
    check(page.locator("#workFeed .item").count() >= 1, "%s: Work tab lists opportunities" % scheme)
    check(page.locator("#workPolicy .watch-item").count() == 2 and "Two calls open soon" in page.inner_text("#workPolicy"), "%s: Work shows Policy and funding" % scheme)
    # Companies you track
    check(page.locator("#companies li").count() == 1 and "1 open role, 1 fits you" in page.inner_text("#companies"), "%s: tracked company with its open roles and fits" % scheme)
    check(page.locator('#workFeed .item:has-text("Test lead, later deadline") .flag.co').inner_text() == "At Test Fund" and "Senior role" in page.inner_text('#workFeed .item:has-text("Test lead, later deadline") .because'), "%s: strong fits at a tracked company are flagged with why" % scheme)
    check(page.locator('#workFeed .item:has-text("Adaptation finance forum") .flag.co').count() == 0, "%s: other leads aren't flagged" % scheme)
    check(not page.is_visible("#companies") and not page.is_visible("#workPrefs"), "%s: Work shows results, settings sit under Tune" % scheme)
    def tune(which):
        page.click("#tune" + which); page.wait_for_selector("#sheet.show .tune-slot", timeout=3000); page.wait_for_timeout(350)
    tune("Work")
    check(page.is_visible("#sheetBody #companies") and page.is_visible("#sheetBody #workPrefs"), "%s: Tune opens the work search and companies" % scheme)
    page.click("#companies .cn"); page.wait_for_timeout(500)
    check(page.locator("#workFeed .item").count() == 1 and page.is_visible("#workCompany") and not page.is_visible("#sheet.show"), "%s: tapping a company in Tune shows only its leads" % scheme)
    check(page.locator("#tuneWorkBox #companies").count() == 1, "%s: closing Tune puts the settings back" % scheme)
    page.click("#workCompanyClear"); page.wait_for_timeout(200)
    check(not page.is_visible("#workCompany") and page.locator("#workFeed .item").count() > 1, "%s: Show all companies clears the filter" % scheme)
    page.locator('#workFeed .item:has-text("Adaptation finance forum") .open').click(); page.wait_for_selector("#sheet.show", timeout=3000)
    check(page.locator('#sheetBody [data-a="company"]').inner_text() == "Track Delta Works Co", "%s: a lead offers to track its company" % scheme)
    page.click('#sheetBody [data-a="company"]'); page.wait_for_timeout(500)
    check(page.locator("#companies li").count() == 2 and "added" in page.inner_text("#companies"), "%s: tracking a company from a lead" % scheme)
    tune("Work")
    swipe(page, '#companies li[data-name="Delta Works Co"]', -160); page.wait_for_timeout(300)
    check(page.locator("#companies li").count() == 1, "%s: swiping left stops tracking" % scheme)
    page.click("#undoBtn"); page.wait_for_timeout(300)
    check(page.locator("#companies li").count() == 2, "%s: Undo works inside Tune and keeps tracking the company" % scheme)
    page.locator('#companies li[data-name="Test Fund"] [data-bell]').click(); page.wait_for_timeout(200)
    check(page.locator('#companies li[data-name="Test Fund"] [data-bell]').get_attribute("aria-pressed") == "false", "%s: bell switches pushes per company" % scheme)
    page.locator('#companies li[data-name="Test Fund"] [data-edit]').click(); page.wait_for_selector("#sheet.show form.compose", timeout=3000); page.wait_for_timeout(300)
    check(page.input_value('#sheetBody [name="t"]') == "Test Fund" and page.locator("#sheetBody [data-extra]").count() == 1, "%s: edit sheet with name and remove" % scheme)
    page.fill('#sheetBody [name="t"]', "Test Fund NL"); page.fill('#sheetBody [name="l"]', "Senior roles, Netherlands")
    page.click('#sheetBody button[type="submit"]')
    try: page.wait_for_selector('#companies li[data-name="Test Fund NL"]', timeout=4000)
    except Exception: print("debug: companies =", page.inner_text("#companies")[:200], "| sheet open:", page.is_visible("#sheet.show"), "| toast:", page.inner_text("#toast") if page.locator("#toast").count() else "")
    check(page.locator('#companies li[data-name="Test Fund NL"]').count() == 1 and "Senior roles, Netherlands" in page.locator("#companies").text_content(), "%s: editing renames and sets what to look for" % scheme)
    check(json.loads(page.evaluate("localStorage.getItem('radar-companies')"))["edit"]["Test Fund"]["look_for"] == "Senior roles, Netherlands", "%s: the edit waits to be sent" % scheme)
    shot(page, "work-companies-%s.png" % scheme)
    # Your work search (under Tune)
    tune("Work")
    check(page.locator("#workPrefs select").count() == 3 and page.locator("#workPrefs .pill").count() == 23, "%s: work search choices" % scheme)
    page.select_option("#wpOrder", "freelance"); page.wait_for_timeout(300)
    t = [x.strip() for x in page.locator("#workFeed .item h3").all_text_contents()]
    check(len(t) >= 3 and "Adaptation finance forum" == t[-1], "%s: Show first puts freelance before events %s" % (scheme, t))
    page.click('#wpLevels .pill[data-k="senior"]'); page.wait_for_timeout(200)
    st = json.loads(page.evaluate("localStorage.getItem('radar-settings')"))["work"]
    check(st["order"] == "freelance" and st["levels"] == ["senior"] and page.locator('#wpLevels .pill[data-k="senior"].on').count() == 1, "%s: choices are kept and shown" % scheme)
    check(page.is_checked("#wpEco") and page.locator("#wpEcoRoles .pill.on").count() == 4, "%s: startup work is on by default" % scheme)
    page.click("#wpEco"); page.wait_for_timeout(300); page.click("#wpEco"); page.wait_for_timeout(300)
    st = json.loads(page.evaluate("localStorage.getItem('radar-settings')"))["work"]["startups"]
    check(st["on"] and len(st["roles"]) == 4 and len(st["orgs"]) == 4 and len(st["places"]) == 4 and len(st["xb"]) == 4 and page.locator("#wpEcoRoles .pill.on").count() == 4, "%s: startup work switch picks every choice" % scheme)
    page.click('#wpEcoPlaces .pill[data-k="online"]'); page.wait_for_timeout(200)
    check(json.loads(page.evaluate("localStorage.getItem('radar-settings')"))["work"]["startups"]["places"] == ["nl", "eu", "jpeu"], "%s: a startup chip can be left out" % scheme)
    page.click("#sheetClose"); page.wait_for_timeout(400)
    page.click('#workKinds .pill:has-text("Startups")'); page.wait_for_timeout(300)
    check(page.locator("#workFeed .item").count() == 1 and page.inner_text("#workFeed .item .flag.eco") == "Startups · Mentor", "%s: Startups filter and label" % scheme)
    page.click('#workKinds .pill:has-text("Everything")'); page.wait_for_timeout(200)
    check(page.inner_text('#workFeed .item:has-text("Nature finance lead") .flag.eco') == "Regenerative", "%s: regenerative leads are labelled" % scheme)
    check(page.inner_text('#workFeed .item:has-text("Weekend wing instructor") .flag.eco') == "Wingfoil instructor", "%s: wingfoil instructor work is labelled" % scheme)
    check(page.locator('#workFeed .item:has-text("EU–Japan climate-tech joint call") .flag.eco:has-text("Japan–Europe")').count() == 1, "%s: Japan–Europe leads show (even away from Japan) and are labelled" % scheme)
    shot(page, "work-prefs-%s.png" % scheme)
    tune("Work"); shot(page, "tune-work-%s.png" % scheme, False)
    page.select_option("#wpOrder", "date"); page.wait_for_timeout(200)
    page.click("#sheetClose"); page.wait_for_timeout(400)
    page.click('#workKinds .pill:has-text("Freelance")'); page.wait_for_timeout(150)
    titles = page.locator("#workFeed .item h3").all_inner_texts()
    check(len(titles) >= 2 and titles[0] == "Test lead, deadline soon" and titles[1] == "Test lead, later deadline", "%s: Freelance sorted by deadline %s" % (scheme, titles[:2]))
    check("Apply by" in page.inner_text("#workFeed") and "days left" in page.inner_text("#workFeed"), "%s: Freelance shows Apply by and days left" % scheme)
    check(page.is_visible("#workDue") and "Test lead, deadline soon" in page.inner_text("#workDue"), "%s: Work shows the next deadlines" % scheme)
    check(page.locator("#workKinds .pill").all_inner_texts() == ["Everything", "Tracking", "Events", "Calls & grants", "Jobs", "Freelance", "Startups", "Reading"], "%s: Work filters by type" % scheme)
    # tracker: interested, then the Tracking filter, then not for me hides
    page.locator('#workFeed .item:has-text("Test lead, later deadline") .tk.interested').click(); page.wait_for_timeout(200)
    check(json.loads(page.evaluate("localStorage.getItem('radar-work')"))["test-freelance-later"]["state"] == "interested", "%s: tracker keeps Interested on the phone" % scheme)
    page.click('#workKinds .pill:has-text("Tracking")'); page.wait_for_timeout(150)
    check(page.locator("#workFeed .item").count() == 1 and "Interested" in page.inner_text("#workFeed"), "%s: Tracking lists tracked leads" % scheme)
    shot(page, "work-%s.png" % scheme, False)
    page.click('#workKinds .pill:has-text("Everything")'); page.wait_for_timeout(150)
    page.locator('#workFeed .item:has-text("Adaptation finance forum") .tk.skip').click(); page.wait_for_timeout(200)
    check("Adaptation finance forum" not in page.inner_text("#workFeed"), "%s: Not for me hides the lead" % scheme)
    page.wait_for_timeout(4500)
    tr = [n for n in m.notes if n.get("label") == "radar-track"]
    check(tr and '"interested"' in unseal(tr[-1]["body"]) and '"skip"' in unseal(tr[-1]["body"]), "%s: tracker sent as one sealed note" % scheme)

    tab(page, "work"); page.wait_for_timeout(150)
    swipe(page, '#workFeed .item[data-id="test-freelance-soon"]', 160); page.wait_for_timeout(300)
    check(json.loads(page.evaluate("localStorage.getItem('radar-work')")).get("test-freelance-soon", {}).get("state") == "interested", "%s: swiping a work lead right marks it Interested" % scheme)
    tab(page, "discover"); page.click('#panes [data-p="foryou"]'); page.wait_for_timeout(150)
    first = page.locator("#forYou .item").first.get_attribute("data-id")
    swipe(page, '#forYou .item[data-id="%s"]' % first, -160); page.wait_for_timeout(300)
    check(page.locator('#forYou .item[data-id="%s"]' % first).count() == 0, "%s: swiping a For you item left hides it" % scheme)
    page.click("#fbUndo"); page.wait_for_timeout(300)
    check(page.locator('#forYou .item[data-id="%s"]' % first).count() == 1, "%s: Undo brings it back" % scheme)
    tab(page, "discover"); page.click('#panes [data-p="read"]'); page.wait_for_timeout(150)
    page.locator("#feed [data-a=up]").first.click(); page.wait_for_timeout(350)
    check("show" in (page.get_attribute("#fbBar", "class") or ""), "%s: reaction pops the notice" % scheme)
    page.click("#fbClose"); page.wait_for_timeout(350)
    check("show" not in (page.get_attribute("#fbBar", "class") or ""), "%s: notice closes with x" % scheme)
    check(page.locator('.tab[data-v="saved"] .badge').count() == 1, "%s: You tab flags unsent reactions" % scheme)
    page.locator("#feed [data-a=up]").first.click(); page.wait_for_timeout(150)

    # Detail sheet with a dated item: calendar file, close by Escape and tap outside
    page.locator("#feed .item[data-cal] .open").first.click(); page.wait_for_selector("#sheet.show", timeout=3000); page.wait_for_timeout(450)
    check(page.locator("#sheetBody h2").count() == 1, "%s: detail sheet has a title" % scheme)
    check(page.locator("#sheetBody .react .ib").count() == 4, "%s: detail sheet has the four reaction buttons" % scheme)
    shot(page, "detail-%s.png" % scheme, False)
    page.click("#sheetBody [data-a=save]"); page.wait_for_timeout(150)
    check("Saved" in page.inner_text("#sheetBody .react"), "%s: saving from the sheet updates it" % scheme)
    with page.expect_download() as dl:
        page.click("#sheet [data-a=ics]")
    txt = open(dl.value.path()).read()
    check(txt.startswith("BEGIN:VCALENDAR") and "DTSTART;VALUE=DATE:" in txt and "END:VEVENT" in txt, "%s: .ics file is valid" % scheme)
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    check(not page.is_visible("#sheet .panel"), "%s: detail sheet closes with Escape" % scheme)
    page.locator("#feed .item .open").nth(1).click(); page.wait_for_timeout(450)
    page.mouse.click(195, 30); page.wait_for_timeout(400)
    check(not page.is_visible("#sheet .panel"), "%s: detail sheet closes on tap outside" % scheme)

    tab(page, "saved")
    check(page.locator("#savedList .item").count() == 1, "%s: saved item listed in Saved" % scheme)
    # Gigs for you (14 Dec): gigs nearby by acts that sound like followed artists
    mu = page.inner_text("#music")
    check(page.locator("#music .rec").count() == 2 and "Quiet Band" not in mu and "Old Artist" not in mu and "Past Gig" not in mu and "Already In Feed" not in mu,
          "%s: gigs show without followed acts, old artist suggestions, past gigs or feed duplicates %r" % (scheme, mu))
    check(mu.index("Steel Drift") < mu.index("Low Tide") and "Lantaren Venster, Rotterdam · EUR 15" in mu and "Sounds like Test Artist" in mu and "Small venue" in mu,
          "%s: gigs sorted by date, with venue, price and which artist they sound like" % scheme)
    check("Gigs for you" in page.inner_text("#hMusic"), "%s: section is called Gigs for you" % scheme)
    check("Lantaren Venster" in mu and "Handpan" in mu, "%s: suggestions show nearby shows and handpan players" % scheme)
    page.locator("#music").scroll_into_view_if_needed(); page.locator("#music").screenshot(path=os.path.join(OUT, "music-%s.png" % scheme))
    page.locator('#music .rec:has-text("Steel Drift") [data-a="like"]').click(); page.wait_for_timeout(200)
    check(page.locator('#music .rec:has-text("Steel Drift") [data-a="like"][aria-pressed="true"]').count() == 1, "%s: thumbs up on a suggestion" % scheme)
    page.locator('#music .rec:has-text("Low Tide") [data-a="follow"]').click(); page.wait_for_timeout(300)
    check(page.locator("#music .rec").count() == 1 and "Low Tide" in page.text_content("#follow"), "%s: Follow moves a suggestion to your artists" % scheme)
    page.locator('#music .rec:has-text("Steel Drift") [data-a="no"]').click(); page.wait_for_timeout(6800)
    check(page.locator("#music .rec").count() == 0 and "No gig that fits well" in page.inner_text("#music"), "%s: Not for me hides a gig; the empty section explains itself" % scheme)
    page.wait_for_timeout(4500)
    tn = [unseal(n["body"]) for n in m.notes if n.get("label") == "radar-track" and '"music"' in unseal(n["body"])]
    check(tn and '"g-steel"' in tn[-1] and '"v": -1' in tn[-1].replace('"v":-1', '"v": -1') and "Low Tide Ensemble" in "".join(tn), "%s: music feedback and the follow travel sealed to Radar's tasks" % scheme)
    # a saved item whose page went offline stays in Saved, marked
    page.evaluate("""async () => { const st = await import('./js/store.js'); const f = await import('./js/feed.js'); st.S.saved['gone-1'] = 1; f.drawSavedItems(); }"""); page.wait_for_timeout(200)
    check("Closed gallery show" in page.inner_text("#savedList") and "Page gone" in page.inner_text("#savedList"), "%s: saved item with a gone page shows Page gone" % scheme)
    page.locator('#savedList .item:has-text("Closed gallery show") .open').click(); page.wait_for_timeout(450)
    check(page.locator('#sheetBody a:has-text("Search the web")').count() == 1 and page.locator('#sheetBody a:has-text("Open details")').count() == 0, "%s: a gone page offers a web search instead" % scheme)
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    check(page.locator("#bucketList .bk").count() >= 1 and not page.is_visible("#bucketList"), "%s: wishes sit under Tune" % scheme)
    check(page.locator("#bucketHits .item").count() >= 1 and page.locator("#bucketHits .bk").count() == 0, "%s: Bucket list shows only good moments" % scheme)
    check(page.locator("#learned li").count() >= 1, "%s: What Radar has learned shown" % scheme)
    page.click("#tuneYou"); page.wait_for_selector("#sheet.show .tune-slot", timeout=3000); page.wait_for_timeout(350)
    fol = page.inner_text("#follow")
    check("Test Artist" in fol and "Quiet Band" in fol, "%s: Following lists the artists" % scheme)
    bells = (page.locator('#follow li:has-text("Quiet Band") .bell').get_attribute("aria-pressed"), page.locator('#follow li:has-text("Test Artist") .bell').get_attribute("aria-pressed"))
    check(bells == ("true", "false"), "%s: bells show which artists have concert alerts %s" % (scheme, bells))
    page.locator('#follow li:has-text("Test Artist") [data-unf]').click(); page.wait_for_timeout(200)
    check(not page.is_visible('#follow li:has-text("Test Artist")') and "show" in (page.get_attribute("#undoBar", "class") or ""), "%s: unfollowing hides the artist and offers Undo" % scheme)
    page.click("#undoBtn"); page.wait_for_timeout(200)
    check(page.is_visible('#follow li:has-text("Test Artist")'), "%s: Undo keeps following" % scheme)
    page.click("#sheetClose"); page.wait_for_timeout(400)
    check(page.locator("#gear .ad").count() == 5, "%s: wingfoil ads listed under Finds (bad links left out)" % scheme)
    check(page.locator("#gear b b").count() == 0, "%s: ad titles stay text" % scheme)
    check("Good deal" in page.inner_text("#gear") and "below similar ads" in page.inner_text("#gear"), "%s: a cheap ad is flagged as a good deal" % scheme)
    check("online 4 weeks" in page.inner_text("#gear"), "%s: ads say how long they've been online" % scheme)
    check("Price dropped" in page.inner_text("#gear") and page.locator("#gear .ad-price s").count() == 1, "%s: a price drop shows the old price" % scheme)
    page.locator('#gear [data-watch="mp-2"]').click(); page.wait_for_timeout(200)
    check("mp-2" in json.loads(page.evaluate("localStorage.getItem('radar-watch')")) and "Watching" in page.inner_text("#gear"), "%s: watching an ad keeps it on the phone and marks it" % scheme)
    page.click('#gearTypes .pill:has-text("Foils")'); page.wait_for_timeout(150)
    check(page.locator("#gear .ad").count() == 1 and "Check size" in page.inner_text("#gear"), "%s: gear type filter; unclear sizes say so" % scheme)
    page.click('#gearTypes .pill:has-text("All")'); page.locator("#gear [data-hide]").first.click(); page.wait_for_timeout(150)
    check(page.locator("#gear .ad").count() == 4, "%s: hiding an ad removes it" % scheme)
    check("show" in (page.get_attribute("#undoBar", "class") or ""), "%s: hiding an ad offers Undo" % scheme)
    page.click("#undoBtn"); page.wait_for_timeout(200)
    check(page.locator("#gear .ad").count() == 5, "%s: Undo brings the ad back" % scheme)
    page.locator("#gear [data-hide]").first.click(); page.wait_for_timeout(150)
    # rate ads: 👎 with a reason hides it and teaches the finds search; 👍 marks a good find
    n0 = page.locator("#gear .ad").count()
    page.locator('#gear [data-rate="down"]').first.click(); page.wait_for_selector("#sheet.show .rate-why", timeout=3000); page.wait_for_timeout(300)
    page.click('#sheetBody [data-why="price"]'); page.click("#rateSend"); page.wait_for_timeout(400)
    v = json.loads(page.evaluate("localStorage.getItem('radar-ad-votes')"))
    check(page.locator("#gear .ad").count() == n0 - 1 and list(v.values())[0]["r"] == ["price"] and list(v.values())[0]["v"] == "down", "%s: Not this asks why, hides the ad and keeps the reason" % scheme)
    page.locator('#gear [data-rate="up"]').first.click(); page.wait_for_selector("#sheet.show .rate-why", timeout=3000); page.wait_for_timeout(300)
    page.click("#rateSend"); page.wait_for_timeout(400)
    check(page.locator('#gear [data-rate="up"].on').count() == 1 and "Good find" in page.inner_text("#gear"), "%s: Good marks a good find" % scheme)
    page.locator("#wingBox").scroll_into_view_if_needed(); shot(page, "gear-%s.png" % scheme, False)
    check(page.locator("#wanted .want").count() == 1 and page.locator("#wanted .ad").count() == 3, "%s: Finds lists the car-seat search with its ads" % scheme)
    check("Check fit" in page.inner_text("#wanted") and "Match" in page.inner_text("#wanted"), "%s: Finds marks matches and unsure fits" % scheme)
    check("NL · Test sloperij" in page.inner_text("#wanted") and "3 months warranty" in page.inner_text("#wanted"), "%s: sloperij finds show the seller and warranty" % scheme)
    check(page.locator("#wanted [data-edit]").count() == 0, "%s: Finds shows ads without settings" % scheme)
    tune("You")
    check(page.locator("#sheetBody #searchList li").count() == 2 and page.is_visible("#sheetBody #wantBtn"), "%s: Tune lists the second-hand searches" % scheme)
    page.click('#searchList [data-edit="car-seats"]'); page.wait_for_selector("#sheet.show form", timeout=3000); page.wait_for_timeout(400)
    check(page.input_value('#sheetBody input[name="t"]') == "Leather seats for the test car", "%s: editing a search starts with its title" % scheme)
    page.fill('#sheetBody input[name="t"]', "Black leather seats"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(300)
    check("Black leather seats" in page.inner_text("#wanted") and "changed" in page.locator("#searchList").text_content(), "%s: the edited search shows at once" % scheme)
    check(page.locator("#hFinds + p.sub").count() == 0 and page.locator("#wanted .want-sub").count() == 0, "%s: Finds shows ads, not explanations" % scheme)
    page.click('#youJump [data-to="hFinds"]'); page.wait_for_timeout(900)
    check(abs(page.evaluate("document.getElementById('hFinds').getBoundingClientRect().top")) < 140, "%s: Finds button jumps to the section" % scheme)
    page.locator("#wanted").scroll_into_view_if_needed(); shot(page, "wanted-%s.png" % scheme, False)
    shot(page, "saved-%s.png" % scheme, False)
    shot(page, "saved-%s-full.png" % scheme)

    # Bucket list: edit a wish
    page.click("#tuneYou"); page.wait_for_selector("#sheet.show .tune-slot", timeout=3000); page.wait_for_timeout(350)
    check(page.is_visible("#sheetBody #bucketList") and page.is_visible("#sheetBody #bucketBtn"), "%s: Tune holds the bucket list and Add" % scheme)
    page.click('#bucketList [data-e="aurora"]'); page.wait_for_selector("#sheet.show form", timeout=3000); page.wait_for_timeout(400)
    check(page.input_value('#sheetBody input[name="t"]') == "See the northern lights", "%s: edit form starts with the wish" % scheme)
    page.fill('#sheetBody textarea[name="g"]', "Clear skies near a good wingfoil spot"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(300)
    check("near a good wingfoil spot" in page.locator("#bucketList").text_content() and "Changed" in page.locator("#bucketList").text_content(), "%s: edited wish shows at once" % scheme)

    # Watching
    check(page.locator("#watching .watch-box").count() == 4 and "Test Bank" in page.inner_text("#watch-bonuses") and "Holiday-rental registration rule" in page.inner_text("#watch-holiday") and "Important" in page.inner_text("#watch-holiday"), "%s: Watching shows the monitors and their items" % scheme)
    check("First check coming soon" in page.inner_text("#watch-houses") and "under Tune" in page.inner_text("#watch-houses") and page.locator("#watching #houseAreas").count() == 0, "%s: houses point to Tune for the choices" % scheme)
    tune("You")
    page.click('#houseAreas [data-area="coast"]'); page.wait_for_timeout(300); page.select_option("#housePrice", "750"); page.wait_for_timeout(300)
    hs = json.loads(page.evaluate("localStorage.getItem('radar-settings')"))["house"]
    check(hs["areas"] == ["coast"] and hs["price"] == "750", "%s: house choices kept %s" % (scheme, hs))
    page.click("#sheetClose"); page.wait_for_timeout(400)
    swipe(page, "#watch-holiday .watch-item", -160); page.wait_for_timeout(300)
    check(page.locator("#watch-holiday .watch-item").count() == 0, "%s: swiping hides a watched item" % scheme)
    page.click("#undoBtn"); page.wait_for_timeout(300)
    check(page.locator("#watch-holiday .watch-item").count() == 1, "%s: Undo brings it back" % scheme)
    page.click('#watch-bonuses [data-check="bonuses"]'); page.wait_for_timeout(1500)
    ck = [n for n in m.notes if n.get("label") == "radar-check"]
    check(len(ck) == 1 and '"check": "bonuses"' in unseal(ck[0]["body"]).replace('":"', '": "') and "bonuses" not in ck[0]["body"], "%s: Check now sends one sealed radar-check note" % scheme)
    check("Checking" in page.inner_text("#watch-bonuses") and page.locator('#watch-bonuses [data-check]:disabled').count() == 1, "%s: Check now shows it's checking" % scheme)
    shot(page, "watching-%s.png" % scheme)

    # Settings
    page.click("#setBtn"); page.wait_for_timeout(600)
    check(page.is_visible("#v-settings") and page.locator('.tab[data-v="saved"].on').count() == 1, "%s: Settings opens under You" % scheme)
    check(page.is_hidden("#connBox"), "%s: GitHub connect hidden on the Cloudflare site" % scheme)
    page.wait_for_timeout(400)
    st = page.inner_text("#status")
    check("New per run: 6 · 0 · 0" in st and "(stuck)" in st and "New per run: 5 · 4" in st, "%s: Settings shows what each search added and flags a stuck one" % scheme)
    check("Radar version" in page.inner_text("#appVersion"), "%s: version line in Settings" % scheme)
    check("radar-test-topic" in page.inner_text("#alertLine"), "%s: alert topic shown from the encrypted interests" % scheme)
    pushes = []
    page.route("**/ntfy.sh/**", lambda r: (pushes.append((r.request.method, r.request.url)), r.fulfill(status=200, headers=JSONH, body="{}")))
    page.click("#testPush"); page.wait_for_timeout(500)
    check(pushes == [("POST", "https://ntfy.sh/radar-test-topic")], "%s: test notification goes to the topic %s" % (scheme, pushes))
    page.unroute("**/ntfy.sh/**")
    check("this month" in page.inner_text("#status") and "Daily update" in page.inner_text("#status"), "%s: status shows spend and last runs" % scheme)
    check(page.locator("#notifyBox input[type=checkbox]").count() == 9, "%s: notification switches and quiet hours" % scheme)
    page.click("#quietOn"); page.wait_for_timeout(200)
    check(page.is_visible("#quietFrom") and page.input_value("#quietFrom") == "22" and page.input_value("#quietTo") == "7", "%s: quiet hours 22:00 to 07:00" % scheme)
    page.locator('details.nopts[data-k="wind"] summary').click(); page.select_option("#lvl-wind", "loud"); page.wait_for_timeout(200)
    check(page.locator('details.nopts[data-k="wind"]').get_attribute("open") is not None, "%s: options stay open after a change" % scheme)
    page.select_option("#optDays", "2"); page.wait_for_timeout(200)
    check("in the next 2 days" in page.inner_text("#notifyBox"), "%s: the wind alert line follows the look-ahead" % scheme)
    page.locator("#notifyBox [data-sport]").first.click(); page.wait_for_timeout(200)
    page.locator('details.nopts[data-k="deadlines"] summary').click(); page.select_option("#optRemind", "7-2"); page.wait_for_timeout(200)
    al = json.loads(page.evaluate("localStorage.getItem('radar-settings')"))["alerts"]
    check(al["quiet"]["on"] and al["level"]["wind"] == "loud" and al["wind"]["days"] == 2 and len(al["wind"]["sports"]) == 1 and al["remind"] == "7-2", "%s: notification options kept %s" % (scheme, al))
    shot(page, "settings-notify-%s.png" % scheme)
    page.locator('#notifyBox input[data-k="weekend"]').click(); page.click('#budgetBox [data-b="3"]'); page.wait_for_timeout(200)
    st = json.loads(page.evaluate("localStorage.getItem('radar-settings')"))
    check(st["notify"]["weekend"] is False and st["budget"] == 3, "%s: settings kept on the phone" % scheme)
    shot(page, "settings-%s.png" % scheme)
    page.locator("details.st-cost summary").click(); page.wait_for_timeout(200)
    ct = page.inner_text("details.st-cost")
    check("Daily update" in ct and "3 runs" in ct and "Asked from the phone" in ct and "Not split" in ct and "$0.91" in ct,
          "%s: cost per search adds up to the month total %r" % (scheme, ct))
    page.locator("details.st-cost").scroll_into_view_if_needed(); shot(page, "settings-cost-%s.png" % scheme)
    page.set_viewport_size({"width": 320, "height": 700}); page.wait_for_timeout(200)
    page.locator("details.st-cost").scroll_into_view_if_needed(); shot(page, "settings-cost-320-%s.png" % scheme)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(4500)
    sn = [n for n in m.notes if n.get("label") == "radar-settings"]
    check(sn and '"weekend": false' in unseal(sn[-1]["body"]).replace('":false', '": false'), "%s: settings sent sealed" % scheme)
    tr = [n for n in m.notes if n.get("label") == "radar-track"]
    check(tr and '"aurora"' in unseal(tr[-1]["body"]), "%s: wish edit sent sealed" % scheme)
    # Backup: Back up now sends a sealed radar-backup note; task.py keeps it encrypted; Restore writes it back
    check("Not sent yet" in page.inner_text("#backupBox"), "%s: backup card in Settings" % scheme)
    page.click("#backupNow"); page.wait_for_timeout(1500)
    bn = [n for n in m.notes if n.get("label") == "radar-backup"]
    check(bn and ('"gz"' in unseal(bn[-1]["body"]) or '"data"' in unseal(bn[-1]["body"])) and "Last sent" in page.inner_text("#backupBox"), "%s: Back up now sends a sealed backup" % scheme)
    if bn:
        sys.path.insert(0, os.path.join(SITE, "radar", "tools")); import task as T
        txt = unseal(bn[-1]["body"]); j = json.loads(txt[txt.index("{"):])
        T.PLAIN = tempfile.mkdtemp(); T.save_backup(j)
        bj = open(os.path.join(T.PLAIN, "backup.json")).read()
        check("radar-settings" in json.loads(bj)["data"], "%s: the backup holds the phone's settings" % scheme)
        js = "import {key, write} from %s; import {readFileSync} from 'fs'; write(key(), 'backup', readFileSync(0, 'utf8'));" % json.dumps(os.path.join(SITE, "radar", "tools", "vault.mjs"))
        subprocess.run(["node", "--input-type=module", "-e", js], input=bj, text=True, env=dict(os.environ, RADAR_KEY=PASS), check=True)
        page.evaluate("localStorage.removeItem('radar-settings')")
        page.evaluate("import('./js/data.js').then((m) => { m.D.config.backupAt = '2026-11-12T12:00:00Z'; })"); page.wait_for_timeout(200)
        page.click("#restoreNow"); page.wait_for_selector("#sheet.show #doRestore", timeout=4000); page.wait_for_timeout(300)
        page.click("#doRestore"); page.wait_for_timeout(2500)
        check(page.evaluate("localStorage.getItem('radar-settings')") is not None, "%s: Restore brings the settings back" % scheme)
        os.remove(os.path.join(SITE, "radar", "data", "backup.enc.json"))
        page.wait_for_selector(".tab[data-v=saved]", timeout=8000); page.wait_for_timeout(800)
        tab(page, "saved"); page.click("#setBtn"); page.wait_for_timeout(600)
    page.click("#setBack"); page.wait_for_timeout(200)
    check(page.is_visible("#v-saved"), "%s: back returns to You" % scheme)

    page.set_viewport_size({"width": 320, "height": 640})
    for v in TABS:
        tab(page, v)
        w = page.evaluate("Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)")
        check(w <= 320, "%s: no horizontal scroll on %s at 320 px (%d)" % (scheme, v, w))
    tab(page, "today")
    shot(page, "today-%s-320.png" % scheme, False)
    page.set_viewport_size({"width": 390, "height": 844})

    # Offline: data and wind fail, cached copy shown and explained
    page.unroute("**/api.open-meteo.com/**"); page.route("**/api.open-meteo.com/**", lambda r: r.abort())
    page.route("**/radar/data/*", lambda r: r.abort())
    page.click("#refresh"); page.wait_for_timeout(800)
    check("ffline" in page.inner_text("#fresh"), "%s: offline state explained" % scheme)
    check(page.locator("#todayWind .spot").count() == len(SPOTS), "%s: cached wind still shown offline" % scheme)
    check(not real_errors(errors), "%s: no JS errors %s" % (scheme, real_errors(errors)))
    ctx.close()


def around_suite(browser, site, scheme):
    ctx, page, errors = new_page(browser, site, scheme)
    m = Mocks(page)
    page.goto(site); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=5000)
    near(page)
    page.wait_for_selector("#around .pgroup", timeout=8000); page.wait_for_timeout(400)
    groups = page.locator("#around .pgroup h4").all_inner_texts()
    check(groups[:1] == ["Art & museums"] and "Zen & quiet places" in groups and "Food that may suit you" in groups and "Nature & viewpoints" in groups,
          "%s: Around me groups results %s" % (scheme, groups))
    txt = page.inner_text("#around")
    check("Plain diner" not in txt, "%s: restaurants without diet tags are left out" % scheme)
    check("Kyoto Station" not in txt and "Gion" not in txt, "%s: stations and districts from Wikipedia are left out" % scheme)
    check(txt.count("Kyoto National Museum") == 1, "%s: OpenStreetMap and Wikipedia duplicates merged" % scheme)
    check("Check with staff" in txt, "%s: food group says check with staff" % scheme)
    check(" m" in page.inner_text("#around .pl-km >> nth=0") or " km" in page.inner_text("#around .pl-km >> nth=0"), "%s: distances shown" % scheme)
    check("OpenStreetMap" in txt and "Wikipedia" in txt, "%s: sources named" % scheme)
    page.locator("#around .sheet, .sheet.around").first.scroll_into_view_if_needed()
    page.locator(".sheet.around").screenshot(path=os.path.join(OUT, "around-%s.png" % scheme))
    page.evaluate("document.querySelector('.sheet.around').scrollIntoView({block:'start'})"); page.wait_for_timeout(150)
    shot(page, "around-%s-screen.png" % scheme, False)
    # place sheet with a map link
    page.locator('#around .place:has-text("Green leaf")').click(); page.wait_for_timeout(450)
    href = page.get_attribute('#sheetBody a:has-text("Open in Maps")', "href") or ""
    check(href.startswith("https://www.google.com/maps/search/?api=1&query=35.004"), "%s: place sheet has a map link" % scheme)
    check("check with staff" in page.inner_text("#sheetBody"), "%s: food place sheet says check with staff" % scheme)
    shot(page, "place-%s.png" % scheme, False)
    page.keyboard.press("Escape"); page.wait_for_timeout(350)
    check(not real_errors(errors), "%s: no JS errors in Around me %s" % (scheme, real_errors(errors)))
    ctx.close()


def overpass_down_suite(browser, site):
    ctx, page, errors = new_page(browser, site)
    m = Mocks(page, overpass_up=False)
    page.goto(site); page.wait_for_timeout(600)
    near(page)
    page.wait_for_function("document.querySelector('#around') && /Wikipedia only/.test(document.querySelector('#around').innerText)", timeout=10000)
    check(sorted(set(m.overpass_hits)) == ["overpass-api.de", "overpass.kumi.systems", "overpass.private.coffee"], "Overpass down: all three mirrors tried %s" % m.overpass_hits)
    check(page.locator("#around .place").count() >= 3, "Overpass down: Wikipedia results still show")
    page.locator(".sheet.around").screenshot(path=os.path.join(OUT, "around-overpass-down.png"))
    check(not real_errors(errors), "Overpass down: no JS errors %s" % real_errors(errors))
    ctx.close()


def denied_suite(browser, site):
    ctx, page, errors = new_page(browser, site, geo=False)
    Mocks(page)
    page.goto(site); page.wait_for_timeout(600)
    near(page)
    page.wait_for_selector("#around .astatus.err", timeout=8000)
    t = page.inner_text("#around")
    check("Location Services" in t and "Safari Websites" in t, "location denied: says where to turn it on")
    check(page.is_enabled("#nearBtn"), "location denied: buttons usable again")
    page.locator(".sheet.around").screenshot(path=os.path.join(OUT, "around-denied.png"))
    ctx.close()


def scout_suite(browser, site, scheme):
    ctx, page, errors = new_page(browser, site, scheme)
    m = Mocks(page)
    page.goto(site); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=5000)
    check(page.locator("#hereBtn").count() == 0, "%s: one Look around button, no separate Scout" % scheme)
    near(page)
    page.wait_for_selector("#around .pgroup", timeout=8000)
    page.wait_for_selector("#scoutGo", timeout=5000); page.wait_for_timeout(300)
    check(len(m.notes) == 0, "%s: away from home Radar offers to ask Claude but sends nothing by itself" % scheme)
    check("You're in Kyoto" in page.inner_text("#around .scout"), "%s: the offer names the city" % scheme)
    page.click("#aCity"); page.wait_for_function("document.querySelector('#around h3') && document.querySelector('#around h3').innerText == 'Kyoto, Japan'", timeout=8000)
    page.wait_for_selector("#around .pgroup", timeout=8000); page.wait_for_timeout(300)
    check(page.locator("#around .place").count() >= 6, "%s: Whole city lists places right away" % scheme)
    check(len(m.notes) == 0, "%s: switching to Whole city sends nothing" % scheme)
    page.evaluate("window.dispatchEvent(new Event('online'))"); page.click('#panes [data-p="go"]'); page.wait_for_timeout(300)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); page.wait_for_timeout(200)
    tab(page, "today"); tab(page, "discover"); page.wait_for_timeout(200)
    check(page.is_visible("#tripBar") and "Kyoto" in page.inner_text("#tripBar"), "%s: away from home, trip mode follows Kyoto" % scheme)
    check("Kyoto" in page.inner_text("#doCity"), "%s: in trip mode the first place filter is the trip city" % scheme)
    page.click('#panes [data-p="near"]'); page.wait_for_timeout(150)
    page.evaluate("document.querySelector('.sheet.around').scrollIntoView({block:'start'})"); page.wait_for_timeout(150)
    shot(page, "scout-%s-screen.png" % scheme, False)
    page.click("#scoutGo")
    page.wait_for_function("/arrive within the hour/.test(document.querySelector('#around').innerText)", timeout=8000)
    check(len(m.notes) == 1, "%s: asking Claude sends one note (%d)" % (scheme, len(m.notes)))
    if m.notes:
        n = m.notes[0]
        check(n.get("label") == "radar-location" and n.get("title") == "Radar note" and set(n) == {"title", "body", "label"},
              "%s: note is {title, body, label} with radar-location and a generic title: %s" % (scheme, n.get("title")))
        check(n["body"].startswith("radar-sealed:v1:") and "Kyoto" not in n["body"], "%s: the location note is sealed" % scheme)
        t = unseal(n["body"]).split("\n")[0].replace("Title: ", "")
        check(t.startswith("I'm in Kyoto, Japan until 20") and CFG["focus"]["until"] in t, "%s: sealed note names the city and the focus end date: %s" % (scheme, t))
    check("arrive within the hour" in page.inner_text("#around .scout"), "%s: says picks arrive within the hour" % scheme)
    check("isn't switched on yet" in page.inner_text("#around .scout"), "%s: says why instant research didn't run (no Cloudflare key)" % scheme)
    page.locator(".sheet.around").screenshot(path=os.path.join(OUT, "scout-%s.png" % scheme))
    # changing the date sends one correction; looking again the same day does not resend
    page.fill("#scoutUntil", "2026-12-01"); page.dispatch_event("#scoutUntil", "change"); page.wait_for_timeout(500)
    check(len(m.notes) == 2 and "until 2026-12-01" in unseal(m.notes[-1]["body"]).split("\n")[0], "%s: changing the date sends an update" % scheme)
    page.click("#aNear"); page.wait_for_selector("#around .pgroup", timeout=8000); page.wait_for_timeout(600)
    check(len(m.notes) == 2 and "Claude is researching Kyoto" in page.inner_text("#around"), "%s: looking again the same day doesn't resend" % scheme)
    check(not real_errors(errors), "%s: no JS errors in Look around away %s" % (scheme, real_errors(errors)))
    ctx.close()


PICKS = {"items": [
    {"kind": "exhibition", "title": "Moss and stone: a garden show", "place": "Test museum", "city": "Kyoto", "start": None, "end": None, "summary": "A test pick.", "why": "Gardens", "url": "https://example.org/moss", "flags": [], "lat": 35.0, "lon": 135.77},
    {"kind": "restaurant", "title": "Quiet vegan kitchen", "place": "Gion", "city": "Kyoto", "start": None, "end": None, "summary": "Another test pick.", "why": "Food that suits", "url": "https://example.org/kitchen", "flags": ["check oats"], "lat": 35.0, "lon": 135.78},
    {"kind": "exhibition", "title": "<img src=x onerror=alert(1)>", "place": "", "city": "Kyoto", "start": None, "end": None, "summary": "Markup must stay text.", "why": "", "url": "javascript:alert(1)", "flags": [], "lat": None, "lon": None},
]}


def signin_suite(browser, site):
    """An expired Cloudflare Access sign-in: the site's own requests redirect to the login page."""
    ctx, page, errors = new_page(browser, site)
    m = Mocks(page)
    page.goto(site); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=5000)
    check(page.locator("#signin").is_hidden(), "signin: no bar while signed in")
    login = {"status": 302, "headers": {"Location": "https://example.cloudflareaccess.com/cdn-cgi/access/login"}}
    page.route("**/radar/index.html?v=*", lambda r: r.fulfill(**login))
    page.route("**/api/scout", lambda r: r.fulfill(**login))
    page.route("**/api/note", lambda r: r.fulfill(**login))
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_selector("#signin:not([hidden])", timeout=5000)
    check("sign-in has expired" in page.inner_text("#signin"), "signin: the bar says the sign-in expired")
    near(page); page.wait_for_selector("#scoutGo", timeout=8000)
    page.click("#scoutGo")
    page.wait_for_function("/once you sign in again/.test(document.querySelector('#around').innerText)", timeout=8000)
    check("waits on this phone" in page.inner_text("#around .scout"), "signin: the note waits on the phone")
    check(page.evaluate("JSON.parse(localStorage.getItem('radar-outbox')||'[]').length") == 1, "signin: the note stays in the outbox")
    shot(page, "signin.png", False)
    check(not real_errors(errors), "signin: no JS errors %s" % real_errors(errors))
    ctx.close()


def instant_suite(browser, site):
    ctx, page, errors = new_page(browser, site)
    m = Mocks(page)
    asked = []
    page.route("**/api/scout", lambda r: (asked.append(json.loads(r.request.post_data or "{}")), r.fulfill(status=200, headers=JSONH, body=json.dumps(PICKS))) if signed_ok(r.request, "/api/scout") else r.fulfill(status=401, headers=JSONH, body="{}"))
    page.goto(site); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=5000)
    near(page); page.wait_for_selector("#scoutGo", timeout=8000)
    page.click("#scoutGo")
    page.wait_for_function("/Claude's picks for Kyoto/.test(document.querySelector('#around').innerText)", timeout=8000)
    check(len(asked) == 1 and asked[0].get("city") == "Kyoto" and "profile" in asked[0] and "lat" not in json.dumps(asked[0]), "instant: asks /api/scout with the city and tastes, no position")
    check(page.locator("#around .picks .place").count() == 3, "instant: picks show right away")
    check(page.locator("#around .picks img").count() == 0, "instant: Claude's text can't become markup")
    page.wait_for_timeout(500)
    check(len(m.notes) == 1 and "Quiet vegan kitchen" in unseal(m.notes[0]["body"]), "instant: the sealed note carries the picks for the daily task")
    page.locator("#around .picks .place").first.click(); page.wait_for_selector("#sheet.show", timeout=3000); page.wait_for_timeout(400)
    check("Moss and stone" in page.inner_text("#sheetBody"), "instant: a pick opens its detail sheet")
    page.keyboard.press("Escape"); page.wait_for_timeout(350)
    tab(page, "discover"); page.click('#panes [data-p="go"]'); page.wait_for_timeout(150)
    check("Quiet vegan kitchen" in page.inner_text("#doAll") or "Quiet vegan kitchen" in page.inner_text("#decide"), "instant: picks join Discover")
    check(not real_errors(errors), "instant: no JS errors %s" % real_errors(errors))
    ctx.close()


def home_suite(browser, site):
    ctx, page, errors = new_page(browser, site, coords={"latitude": 52.0805, "longitude": 4.3120})
    m = Mocks(page)
    nomi = []
    page.route("**/nominatim.openstreetmap.org/**", lambda r: (nomi.append(1), r.fulfill(status=200, headers=JSONH, body=json.dumps(NOMINATIM))))
    page.goto(site); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=5000)
    near(page); page.wait_for_function("document.querySelector('#around .astatus') && !/Finding|Asking/.test(document.querySelector('#around .astatus').innerText)", timeout=8000)
    check(page.locator("#around .scout").count() == 0 and not nomi and not m.notes, "at home: no offer, no city lookup, nothing sent")
    check(not real_errors(errors), "at home: no JS errors %s" % real_errors(errors))
    ctx.close()


def notes_suite(browser, site, local):
    # Cloudflare site: add interest posts to /api/note
    ctx, page, errors = new_page(browser, site)
    m = Mocks(page)
    page.goto(site); page.wait_for_timeout(600)
    tab(page, "saved")
    page.click("#addBtn"); page.wait_for_selector("#sheet.show textarea"); page.wait_for_timeout(400)
    shot(page, "compose-light.png", False)
    page.fill("#sheetBody textarea", "Ólafur Arnalds concerts"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(500)
    check(len(m.notes) == 1 and m.notes[0]["label"] == "radar-interest" and m.notes[0]["title"] == "Radar note" and "Arnalds" not in json.dumps(m.notes[0]),
          "notes: Add an interest posts a sealed {title, body, label} to /api/note")
    check(m.notes and unseal(m.notes[0]["body"]).strip() == "Title: Add interest: Ólafur Arnalds concerts\n\nPlease add to Radar: Ólafur Arnalds concerts",
          "notes: the sealed note opens to the full text")
    # bucket wish
    page.click("#tuneYou"); page.wait_for_selector("#sheet.show .tune-slot", timeout=3000); page.wait_for_timeout(350)
    page.click("#bucketBtn"); page.wait_for_selector("#sheet.show input"); page.wait_for_timeout(400)
    page.fill('#sheetBody input[name="t"]', "Walk the Kumano Kodo"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(500)
    check(len(m.notes) == 2 and m.notes[1]["label"] == "radar-bucket", "notes: bucket wish posts radar-bucket")
    check("Walk the Kumano Kodo" in page.locator("#bucketList").text_content(), "notes: sent wish shows in the bucket list")
    # feedback
    tab(page, "discover"); page.click('#panes [data-p="read"]'); page.locator("#feed [data-a=down]").first.click(); page.wait_for_timeout(200)
    tab(page, "saved"); page.click("#fbSend2"); page.wait_for_timeout(500)
    check(len(m.notes) == 3 and m.notes[2]["label"] == "radar-feedback" and "-1 |" in unseal(m.notes[2]["body"]), "notes: reactions post radar-feedback")
    # offline: queued in the outbox, sent when back online
    ctx.set_offline(True)
    page.click("#addBtn"); page.wait_for_selector("#sheet.show textarea"); page.wait_for_timeout(400)
    page.fill("#sheetBody textarea", "Sauna in Den Haag"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(400)
    box = page.evaluate("JSON.parse(localStorage.getItem('radar-outbox')||'[]')")
    check(len(box) == 1 and box[0]["labels"] == ["radar-interest"], "outbox: offline note kept on the phone")
    check(page.is_visible("#outboxLine"), "outbox: Saved says a note is waiting")
    ctx.set_offline(False); page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(800)
    box = page.evaluate("JSON.parse(localStorage.getItem('radar-outbox')||'[]')")
    check(not box and len(m.notes) == 4 and "Add interest: Sauna in Den Haag" in unseal(m.notes[3]["body"]), "outbox: sent when back online")
    # online but the server isn't set up: the notice says why (not "back online"), and You says it too
    m.note_status = 503
    page.click("#addBtn"); page.wait_for_selector("#sheet.show textarea"); page.wait_for_timeout(400)
    page.fill("#sheetBody textarea", "Tea houses"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(500)
    said = page.inner_text("#say")
    check("RADAR_AUTH" in said and "back online" not in said, "notes: online failure names the real reason (%s)" % said)
    page.click("#addBtn"); page.wait_for_selector("#sheet.show textarea"); page.wait_for_timeout(400)
    page.fill("#sheetBody textarea", "Old maps"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(500)
    said = page.inner_text("#say")
    check("RADAR_AUTH" in said and "back online" not in said, "notes: with notes already waiting, the reason is still given")
    check("RADAR_AUTH" in page.inner_text("#outboxLine"), "notes: You says why notes are waiting")
    # a note the server rejects as malformed is dropped, so it can't block the rest
    m.note_status = 400
    page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(600)
    m.note_status = None
    page.click("#addBtn"); page.wait_for_selector("#sheet.show textarea"); page.wait_for_timeout(400)
    page.fill("#sheetBody textarea", "Kites"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(600)
    box = page.evaluate("JSON.parse(localStorage.getItem('radar-outbox')||'[]')")
    check(not box and "Add interest: Kites" in unseal(m.notes[-1]["body"]), "notes: a rejected note doesn't block the queue")
    check(not real_errors(errors), "notes: no JS errors %s" % real_errors(errors))
    ctx.close()

    # github.io / localhost: waits for a token, then sends through the GitHub API
    ctx, page, errors = new_page(browser, local)
    m = Mocks(page)
    page.goto(local); page.wait_for_timeout(600)
    tab(page, "saved"); page.click("#setBtn"); page.wait_for_timeout(300)
    check(page.is_visible("#connBox"), "github.io: Connect section shown")
    page.click("#setBack"); page.wait_for_timeout(200)
    page.click("#addBtn"); page.wait_for_selector("#sheet.show textarea"); page.wait_for_timeout(400)
    page.fill("#sheetBody textarea", "Noguchi"); page.click('#sheetBody button[type=submit]'); page.wait_for_timeout(400)
    check(not m.notes and len(page.evaluate("JSON.parse(localStorage.getItem('radar-outbox')||'[]')")) == 1, "github.io: note waits without a token")
    page.click("#setBtn"); page.wait_for_timeout(300)
    page.click("#connOpen"); page.fill("#connKey", "test-token-not-real"); page.click("#connSave"); page.wait_for_timeout(800)
    check(len(m.github) == 1 and m.github[0]["auth"] == "Bearer test-token-not-real" and m.github[0]["body"]["labels"] == ["radar-interest"], "github.io: queued note sent with the phone's token")
    check(m.github and "Noguchi" not in json.dumps(m.github[0]["body"]) and "Noguchi" in unseal(m.github[0]["body"]["body"]), "github.io: the note is sealed")
    check(not real_errors(errors), "github.io: no JS errors %s" % real_errors(errors))
    ctx.close()


def lock_suite(browser, site, scheme):
    ctx, page, errors = new_page(browser, site, scheme, unlocked=False)
    Mocks(page)
    page.goto(site); page.wait_for_selector("#lock.show", timeout=5000)
    shot(page, "lock-%s.png" % scheme, False)
    check(page.locator("#todayWind .spot").count() == 0, "%s: nothing is shown while locked" % scheme)
    page.fill("#lockPass", "wrong-pass-word"); page.click("#lockGo")
    page.wait_for_function("/isn't the Radar passphrase/.test(document.querySelector('#lockMsg').textContent)", timeout=8000)
    check(page.is_visible("#lock"), "%s: a wrong passphrase keeps Radar locked" % scheme)
    page.fill("#lockPass", " " + PASS.upper() + " "); page.click("#lockGo")
    page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=10000)
    check(not page.is_visible("#lock"), "%s: the right passphrase unlocks (spaces and capitals forgiven)" % scheme)
    stored = page.evaluate("JSON.parse(localStorage.getItem('radar-key'))")
    check(stored == KEYB64 and PASS not in json.dumps(page.evaluate("Object.assign({}, localStorage)")), "%s: the phone keeps the derived key, not the passphrase" % scheme)
    page.reload(); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=8000)
    check(not page.is_visible("#lock"), "%s: stays unlocked after a reload" % scheme)
    tab(page, "saved"); page.click("#setBtn"); page.wait_for_timeout(300); page.click("#lockBtn"); page.wait_for_selector("#lock.show", timeout=5000)
    left = page.evaluate("[localStorage.getItem('radar-key'), localStorage.getItem('radar-cache')]")
    check(left == [None, None], "%s: Lock removes the key and the decrypted copy" % scheme)
    check(not real_errors(errors), "%s: no JS errors in the lock flow %s" % (scheme, real_errors(errors)))
    ctx.close()


def roots_checks(page, scheme):
    """Roots (27 Dec): its own tab for communities, land and inner work; Wind sits behind Today."""
    check(page.locator(".tabs .tab").evaluate_all("els => els.map((e) => e.dataset.v)") == ["today", "discover", "roots", "work", "saved"], "%s: tab bar has Roots instead of Wind" % scheme)
    tab(page, "roots"); page.wait_for_timeout(200)
    t = page.inner_text("#roots")
    want = ["Food forest work exchange", "Village trial week in Shikoku", "Ecovillage open day", "Weekly evening sit", "Old stories, retold", "Silent Saturday", "Handpan sound bath", "Yoga and wing week"]
    check(all(x in t for x in want) and page.locator("#roots .item").count() == len(want), "%s: Roots shows its finds, meditation and retreats, also Japan (%d rows)" % (scheme, page.locator("#roots .item").count()))
    check("Last week's circle" not in t, "%s: a Roots event that has passed is gone" % scheme)
    check("<b>and</b>" in t and page.locator("#roots .clip b").count() == 0, "%s: text in a find can't become markup" % scheme)
    check("Every Wednesday evening" in t and "March to June" in t and "Podcast" in t and "Land and food" in t, "%s: rows say when, what and which theme" % scheme)
    ids = page.evaluate("async () => { const { D } = await import('./js/data.js'), m = await import('./js/roots.js'); return D.feed.items.filter((x) => /^roots-|^me-|^handpan-1|^course-yoga/.test(x.id)).map((x) => [x.id, m.typeOf(x), m.themeOf(x)]); }")
    check(["course-yoga", "learn", "inner"] in ids and ["me-1", "event", "inner"] in ids and ["roots-host", "stay", "land"] in ids, "%s: finds are sorted into kinds and themes" % scheme)
    in_disc = page.evaluate("""(w) => { const all = [...document.querySelectorAll('#v-discover .item h3, #v-discover .idea h3')].map((e) => e.textContent); return w.filter((x) => all.some((y) => y.includes(x))); }""", want)
    check(in_disc == [], "%s: nothing in Roots repeats in Discover %s" % (scheme, in_disc))
    check(page.evaluate("() => [...document.querySelectorAll('#regions .pill, #forRegions .pill')].every((b) => b.textContent !== 'Portugal')"), "%s: Roots places add no empty filters to Discover" % scheme)
    shot(page, "roots-%s.png" % scheme, False); shot(page, "roots-%s-full.png" % scheme)
    page.click('#rootsType [data-k="stay"]'); page.wait_for_timeout(200)
    check(page.locator("#roots .item").count() == 2, "%s: Roots filters stays" % scheme)
    page.click('#rootsTheme [data-k="inner"]'); page.wait_for_timeout(200)
    check(page.locator("#roots .item").count() == 0 and "Nothing like that" in page.inner_text("#roots"), "%s: an empty Roots filter says so" % scheme)
    page.click('#rootsTheme [data-k="all"]'); page.click('#rootsType [data-k="event"]'); page.wait_for_timeout(200)
    check(page.locator("#roots .item h3").all_inner_texts()[:2] == ["Silent Saturday", "Ecovillage open day"], "%s: events go by date" % scheme)
    page.click('#rootsType [data-k="all"]'); page.wait_for_timeout(200)
    page.locator('#roots .item:has-text("Food forest") .open').first.click(); page.wait_for_selector("#sheet.show", timeout=3000); page.wait_for_timeout(450)
    sh = page.inner_text("#sheetBody")
    check("20 h a week for a bed and meals" in sh and "Test Farm" in sh, "%s: a stay's details say what's asked and who hosts" % scheme)
    shot(page, "roots-sheet-%s.png" % scheme, False)
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    w = page.viewport_size; page.set_viewport_size({"width": 320, "height": 640}); page.wait_for_timeout(250)
    check(page.evaluate("document.documentElement.scrollWidth <= 320"), "%s: no sideways scroll on Roots at 320 px" % scheme)
    shot(page, "roots-%s-320.png" % scheme, False); page.set_viewport_size(w); page.wait_for_timeout(200)
    # Wind behind Today: there and back
    tab(page, "today"); page.wait_for_timeout(200)
    check("Ecovillage open day" in page.inner_text("#week"), "%s: This week picks a Roots event" % scheme)
    page.click("#todayWind"); page.wait_for_timeout(250)
    check(page.is_visible("#windAll") and page.locator('.tab.on').get_attribute("data-v") == "today", "%s: tapping the wind on Today opens the full forecast, Today stays lit" % scheme)
    shot(page, "wind-back-%s.png" % scheme, False)
    page.click("#windBack"); page.wait_for_timeout(250)
    check(page.is_visible("#todayWind") and not page.is_visible("#windAll"), "%s: the back button returns to Today" % scheme)


def homes_checks(page, scheme):
    """Holiday homes (28 Dec): under You, best first, nine scores in the row and the reasons in the sheet."""
    tab(page, "saved"); page.click('#youJump [data-to="hHomes"]'); page.wait_for_timeout(900)
    rows = page.locator("#homes .item")
    check(rows.locator("h3").all_inner_texts()[:3] == ["Granary house near the lagoon", "Stone ruin in a valley", "Flat by the harbour"] and rows.count() == 6, "%s: homes go best first, six at a time" % scheme)
    first = rows.first.inner_text().replace("\u00a0", " ")
    check("€60,000 · 90 m² house · 5,700 m² land · sea 8 km" in first and "3.4 of 5" in first and "Moeche" in first, "%s: a home shows price, sizes, place and total" % scheme)
    check(rows.first.locator(".hs li").evaluate_all("els => els.map((e) => e.innerText.replace(/\\s+/g, ' ').trim())") == ["Price 3", "Repairs 3", "Land 5", "Wingfoil 4", "Surf 5", "Nature 3", "Weather 4", "Flight 3", "Rental 2"], "%s: all nine scores show in the row" % scheme)
    ruin = page.locator('#homes .item:has-text("Stone ruin")')
    check("Nature ?" in " ".join(ruin.locator(".hs").inner_text().split()) and "(was €42,000)" in ruin.inner_text().replace("\u00a0", " "), "%s: an unknown score is a question mark, a price drop shows the old price" % scheme)
    check("60 m² apartment" in page.locator('#homes .item:has-text("Flat by")').inner_text().replace("\u00a0", " "), "%s: an apartment isn't called a house" % scheme)
    check("<b>and</b>" in first and rows.first.locator(".clip b").count() == 0, "%s: text in an ad can't become markup" % scheme)
    page.locator("#hHomes").evaluate("(e) => e.scrollIntoView({ block: 'start' })"); page.wait_for_timeout(200)
    shot(page, "homes-%s.png" % scheme, False)
    in_disc = page.evaluate("() => [...document.querySelectorAll('#v-discover h3, #week b')].filter((e) => /Granary|Stone ruin|Extra house/.test(e.textContent)).length")
    check(in_disc == 0 and page.evaluate("() => [...document.querySelectorAll('#regions .pill, #forRegions .pill')].filter((b) => b.textContent === 'Spain').length") <= 2, "%s: homes stay out of Discover" % scheme)
    page.click("#homes .more"); page.wait_for_timeout(200)
    check(page.locator("#homes .item").count() == 8, "%s: Show more shows every home" % scheme)
    page.locator('#homes .item:has-text("Granary") .open').click(); page.wait_for_selector("#sheet.show", timeout=3000); page.wait_for_timeout(450)
    sh = page.inner_text("#sheetBody")
    check(all("Reason for " + c in sh for c in ("price", "repairs", "land", "wing", "surf", "nature", "weather", "flight", "rental")) and "Roughly €92,000" in sh and "built 1988" in sh and "from the hamlet" in sh and "Usable, needs updating" in sh, "%s: the sheet gives a reason for every score and the all-in estimate" % scheme)
    shot(page, "homes-sheet-%s.png" % scheme, False)
    page.locator("#sheetBody .hs-list").evaluate("(e) => e.scrollIntoView({ block: 'start' })"); page.wait_for_timeout(150); shot(page, "homes-sheet2-%s.png" % scheme, False)
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    w = page.viewport_size; page.set_viewport_size({"width": 320, "height": 640}); page.wait_for_timeout(250)
    check(page.evaluate("document.documentElement.scrollWidth <= 320") and page.locator("#homes .hs li").evaluate_all("els => els.every((e) => e.scrollWidth <= e.clientWidth + 1 && e.getBoundingClientRect().height < 34)"), "%s: scores fit at 320 px without wrapping" % scheme)
    page.locator("#hHomes").evaluate("(e) => e.scrollIntoView({ block: 'start' })"); page.wait_for_timeout(150)
    shot(page, "homes-%s-320.png" % scheme, False); page.set_viewport_size(w); page.wait_for_timeout(200)
    # hide one, get it back, and save one
    page.locator('#homes .item:has-text("Flat by") [data-a="hide"]').click(); page.wait_for_timeout(250)
    check(page.locator('#homes .item:has-text("Flat by")').count() == 0, "%s: a hidden home leaves the list" % scheme)
    page.click("#showHidden"); page.wait_for_timeout(200); tab(page, "saved")
    check(page.locator('#homes .item:has-text("Flat by")').count() == 1, "%s: Show hidden items brings a hidden home back" % scheme)
    page.locator('#homes .item:has-text("Flat by") [data-a="hide"]').click(); page.click("#showHidden"); page.wait_for_timeout(200); tab(page, "saved")
    page.locator('#homes .item:has-text("Granary") [data-a="save"]').click(); page.wait_for_timeout(250)
    check("Granary house" in page.inner_text("#savedList") and "Repairs" in page.inner_text("#savedList"), "%s: a saved home keeps its scores under Saved" % scheme)
    page.locator('#homes .item:has-text("Granary") [data-a="save"]').click(); page.wait_for_timeout(250)
    audit(page, "after the homes checks")


def do_suite(browser, site, scheme):
    ctx, page, errors = new_page(browser, site, scheme)
    m = Mocks(page)
    page.goto(site); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=5000)
    # the Discover number counts ideas you haven't seen yet and goes once you open Discover
    tab(page, "roots"); page.wait_for_timeout(300)
    check("Handpan" in page.locator('.item:visible:has-text("Handpan sound bath") .flags').first.inner_text(timeout=3000), "%s: handpan shows carry a Handpan label" % scheme)
    # This week on Today, weather-aware Go, Share
    tab(page, "today"); page.wait_for_timeout(500)
    wk = page.inner_text("#week") if page.is_visible("#week") else ""
    check(page.is_visible("#weekHead") and "Moss garden open days" in wk and "Pottery wheel day" in wk and ("Wingfoil at" in wk or "Windsurf at" in wk), "%s: This week picks from Go, Courses and Wind" % scheme)
    check(page.locator("#week .mini").count() <= 8, "%s: This week shows at most 8" % scheme)
    shot(page, "week-%s.png" % scheme)
    tab(page, "discover"); page.click('#panes [data-p="go"]'); page.wait_for_timeout(400)
    check(page.is_visible("#goWx") and "today wet" in page.inner_text("#goWx"), "%s: Go names the weather per day" % scheme)
    check("Rain likely" in page.inner_text('#doAll .idea:has-text("Dawn in the dunes")'), "%s: outdoor ideas on a wet day say rain is likely" % scheme)
    page.evaluate("() => { window.__shared = null; navigator.share = (d) => { window.__shared = d; return Promise.resolve(); }; }")
    page.locator('#doAll .idea:has-text("Moss garden") .open').first.click(); page.wait_for_timeout(450)
    page.click('#sheetBody [data-a="share"]'); page.wait_for_timeout(200)
    sh = page.evaluate("() => window.__shared")
    check(sh and sh.get("title") == "Moss garden open days" and "Den Haag" in sh.get("text", ""), "%s: Share opens the phone's share sheet with title, date and place" % scheme)
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    page.click('#panes [data-p="foryou"]'); page.wait_for_timeout(200)

    roots_checks(page, scheme)
    homes_checks(page, scheme)
    # Courses pane
    tab(page, "discover"); page.click('#panes [data-p="learn"]'); page.wait_for_timeout(300)
    check(page.locator("#courses .item").count() == 2 and "Day course" in page.inner_text("#courses") and page.locator("#feed .item:has-text('Pottery wheel day')").count() == 0, "%s: Courses pane lists courses (not in Read & listen)" % scheme)
    page.click('#courseLen [data-k="week"]'); page.wait_for_timeout(200)
    check(page.locator("#courses .item").count() == 1 and "Downwind clinic week" in page.inner_text("#courses"), "%s: courses filter by length" % scheme)
    page.click('#courseLen [data-k="all"]'); page.click('#courseCat [data-k="making"]'); page.wait_for_timeout(200)
    check(page.locator("#courses .item").count() == 1 and "Pottery" in page.inner_text("#courses"), "%s: courses filter by kind" % scheme)
    page.click('#courseCat [data-k="all"]'); shot(page, "courses-%s.png" % scheme, False)
    # Link doesn't work: hides the item and tells the tasks
    page.locator("#courses .item .open").first.click(); page.wait_for_selector("#sheetBody [data-a=dead]", timeout=3000)
    page.click("#sheetBody [data-a=dead]"); page.wait_for_timeout(300)
    check(page.locator("#courses .item").count() == 1, "%s: Link doesn't work hides the item" % scheme)
    page.wait_for_timeout(4500)
    dn = [unseal(n["body"]) for n in m.notes if n.get("label") == "radar-track" and '"dead"' in unseal(n["body"])]
    check(dn and "course-pottery" in dn[-1], "%s: a broken link is reported in a tracker note" % scheme)
    page.click('#panes [data-p="foryou"]'); page.wait_for_timeout(200); tab(page, "today"); page.wait_for_timeout(200)
    # the page must sit still when nothing happens (a self-triggering loop froze the tabs on a real phone)
    page.evaluate("() => { window.__mut = 0; new MutationObserver((l) => { window.__mut += l.length; }).observe(document.body, {childList: true, subtree: true, characterData: true}); }")
    page.wait_for_timeout(2000)
    check(page.evaluate("window.__mut") < 5, "%s: the page is quiet when idle (%s changes in 2 s)" % (scheme, page.evaluate("window.__mut")))
    page.wait_for_timeout(300)
    def dn(): 
        t = page.locator(".tab[data-v=discover] .count")
        return int(t.inner_text().replace("+", "")) if t.count() else 0
    n0 = dn()
    check(n0 >= 1, "%s: Discover tab counts new things" % scheme)
    tab(page, "discover")
    for pn in page.locator("#panes [data-p]").all():
        pn.click(); page.wait_for_timeout(200)
        for _ in range(6):
            el = page.locator("#v-discover [data-fresh]:visible:has(.fresh:not(.seen))").first
            if not el.count(): break
            el.scroll_into_view_if_needed(); page.wait_for_timeout(1400)
    page.click('#panes [data-p="go"]'); page.wait_for_timeout(200)
    check(dn() < n0 and page.locator("#v-discover .fresh.seen:visible").count() >= 1, "%s: the Discover number drops as new things are seen (%d to %d)" % (scheme, n0, dn()))
    check("new:" in page.evaluate("document.getElementById('freshLine').innerText") or page.locator("#freshLine").get_attribute("hidden") is not None, "%s: Today's line lists new things" % scheme)
    all_text = page.inner_text("#pane-go")
    check("Big dance festival" not in all_text, "%s: far idea with a low fit stays out (Hague first)" % scheme)
    check("Infinity rooms retrospective" in all_text, "%s: far idea with a high fit shows" % scheme)
    check("Closed show" not in all_text, "%s: past ideas stay out" % scheme)
    check("Far-off plunge" not in all_text, "%s: far-off ideas that need no planning wait until they're close" % scheme)
    check("Far-off festival that sells out" in all_text and "Plan ahead" in all_text, "%s: far-off ideas that need booking show, marked Plan ahead" % scheme)
    first = page.inner_text("#decide .dcard h3")
    check(first == "Moss garden open days", "%s: the strongest Hague idea comes first (%s)" % (scheme, first))
    shot(page, "do-%s.png" % scheme, False)
    shot(page, "do-%s-full.png" % scheme)
    page.click("#decide .yes"); page.wait_for_timeout(500)
    check(page.inner_text("#decide .dcard h3") != first, "%s: yes moves to the next idea" % scheme)
    check("Moss garden open days" in page.inner_text("#doPlan"), "%s: yes lands on the yes list" % scheme)
    nxt = page.inner_text("#decide .dcard h3")
    page.click("#decide .no"); page.wait_for_timeout(500)
    later = page.inner_text("#decide .dcard h3")
    page.click("#decide .dlater"); page.wait_for_timeout(300)
    check(page.inner_text("#decide .dcard h3") != later, "%s: later moves an idea to the back" % scheme)
    check(nxt not in page.inner_text("#doAll"), "%s: no hides the idea from the list" % scheme)
    page.click("#doNoBtn"); page.wait_for_timeout(150)
    check(nxt in page.inner_text("#doAll"), "%s: said-no ideas can be shown again" % scheme)
    page.click("#doNoBtn")
    # yes/no in a list row saves the answer without opening the idea
    row = page.locator('#doAll .idea:has-text("Dawn in the dunes")')
    row.locator(".vote.y").click(); page.wait_for_timeout(300)
    check(not page.is_visible("#sheet .panel"), "%s: yes in a list row doesn't open the idea" % scheme)
    check("Dawn in the dunes" in page.inner_text("#doPlan"), "%s: yes in a list row saves it" % scheme)
    page.locator('#doAll .idea:has-text("Dawn in the dunes") .vote.y').click(); page.wait_for_timeout(200)
    page.locator('#doAll .idea:has-text("Dawn in the dunes") .where').click(force=True); page.wait_for_timeout(450)
    check(page.is_visible("#sheet .panel"), "%s: tapping the row itself opens the idea" % scheme)
    page.keyboard.press("Escape"); page.wait_for_timeout(350)
    page.click('#doCity .pill:has-text("Amsterdam")'); page.wait_for_timeout(150)
    check(page.locator("#doAll .idea").count() == 1, "%s: city filter" % scheme)
    pills = page.locator("#doCity .pill").all_inner_texts()
    check(pills == ["All", "Den Haag", "Rotterdam", "Amsterdam", "Utrecht", "Kyoto"], "%s: city filters come from the ideas, nearest first %s" % (scheme, pills))
    page.click('#doCity .pill:has-text("All")')
    page.click('#doWhen .pill:has-text("Always on")'); page.wait_for_timeout(150)
    check(page.locator("#doAll .idea").count() == 2 and "Dawn in the dunes" in page.inner_text("#doAll") and "Test kitchen" in page.inner_text("#doAll"), "%s: Always on shows undated ideas" % scheme)
    page.click('#doWhen .pill:has-text("Anytime")'); page.wait_for_timeout(150)
    # idea sheet with calendar
    page.locator('#doAll .idea:has-text("Infinity rooms") .open').click(); page.wait_for_selector("#sheet.show", timeout=3000); page.wait_for_timeout(400)
    check("Where" in page.inner_text("#sheetBody .facts") or "Date" in page.inner_text("#sheetBody .facts"), "%s: idea sheet shows facts" % scheme)
    with page.expect_download() as dl:
        page.click("#sheet [data-a=ics]")
    check(open(dl.value.path()).read().startswith("BEGIN:VCALENDAR"), "%s: idea goes to the calendar" % scheme)
    page.click("#sheetBody .vote.y"); page.wait_for_timeout(200)
    check("On my list" in page.inner_text("#sheetBody .react"), "%s: yes from the sheet updates it" % scheme)
    page.keyboard.press("Escape"); page.wait_for_timeout(350)
    check(page.locator("#doPlan .idea").count() == 2, "%s: yes list holds both" % scheme)
    with page.expect_download() as dl:
        page.click("#calAll")
    cal = open(dl.value.path()).read()
    check(cal.count("BEGIN:VEVENT") >= 1 and "Infinity rooms retrospective" in cal, "%s: Add my plans puts the yes list in one calendar file" % scheme)
    # answers teach Claude, sealed
    check("show" in (page.get_attribute("#fbBar", "class") or "") and "going to Radar" in page.inner_text("#fbText"), "%s: answers say they're going to Radar, with Undo" % scheme)
    page.wait_for_timeout(6800)
    fb = [n for n in m.notes if n.get("label") == "radar-feedback"]
    body = "\n".join(unseal(n["body"]) for n in fb)
    check(fb and "yes | do:calm | Moss garden open days" in body and "no | do:" in body, "%s: yes/no answers go to Claude by themselves, sealed" % scheme)
    # Undo takes an answer back before it leaves
    n0 = len(m.notes)
    page.locator('#doAll .idea:has-text("Dance premiere") .vote.n').click(); page.wait_for_timeout(300)
    page.click("#fbUndo"); page.wait_for_timeout(6800)
    check(len(m.notes) == n0 and "Dance premiere" in page.inner_text("#doAll"), "%s: Undo cancels the answer and nothing is sent" % scheme)
    swipe(page, '#doAll .idea[data-id="do-dance"]', 160); page.wait_for_timeout(400)
    check("Dance premiere" in page.inner_text("#doPlan"), "%s: swiping a row right says yes" % scheme)
    page.set_viewport_size({"width": 320, "height": 640}); tab(page, "discover"); page.click('#panes [data-p="go"]')
    w = page.evaluate("Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)")
    check(w <= 320, "%s: no horizontal scroll on Do at 320 px (%d)" % (scheme, w))
    shot(page, "do-%s-320.png" % scheme, False)
    check(not real_errors(errors), "%s: no JS errors in Do %s" % (scheme, real_errors(errors)))
    ctx.close()


def wind_place_suite(browser, site):
    """Wind › Where I am: forecast right away, nearby spots join, and asking again from the same spot searches nothing."""
    ctx, page, errors = new_page(browser, site, "light", coords={"latitude": 28.05, "longitude": -14.33})
    m = Mocks(page)
    calls = []
    def ov(route):
        if "sport" in route.request.url:
            calls.append(1)
            return route.fulfill(status=200, headers=JSONH, body=json.dumps({"elements": [{"type": "node", "id": 1, "lat": 28.06, "lon": -14.35, "tags": {"name": "Test kite beach", "sport": "kitesurfing"}}]}))
        return route.fallback()
    page.route("**/overpass-api.de/**", ov)
    page.goto(site); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=8000)
    tab(page, "wind"); page.click('#windPlace [data-wp="here"]')
    page.wait_for_function("[...document.querySelectorAll('#windAll .spot-name')].some(e => e.innerText == 'Test kite beach')", timeout=8000)
    names = page.locator("#windAll .spot-name").all_inner_texts()
    check(len(calls) == 1 and "Test kite beach" in names and len(names) == 2, "where I am: nearby spot plus the place itself %s" % names)
    chips = page.locator("#windPlace .pill").all_inner_texts()
    check(chips[:2] == ["Home spots", "Kyoto"] and page.locator('#windPlace .pill.on').inner_text() == "Kyoto", "where I am: the place is kept as a chip %s" % chips)
    page.set_viewport_size({"width": 320, "height": 640}); page.wait_for_timeout(200)
    check(page.evaluate("document.documentElement.scrollWidth <= 320"), "where I am: no sideways scroll at 320 px with a kept place")
    page.set_viewport_size({"width": 390, "height": 844})
    page.click('#windPlace [data-wp="home"]'); page.wait_for_timeout(600)
    page.click('#windPlace [data-wp="here"]'); page.wait_for_timeout(1500)
    check(len(calls) == 1 and "Test kite beach" in page.locator("#windAll .spot-name").all_inner_texts(), "where I am: same spot again searches nothing (%d searches)" % len(calls))
    page.reload(); page.wait_for_selector("#todayWind .spot:not(.skel)", timeout=8000); tab(page, "wind")
    check("Kyoto" in page.locator("#windPlace .pill").all_inner_texts(), "where I am: the kept place survives a reload")
    # Edit a kept place: remove a spot (Undo-able), then remove the whole place
    page.click('#windPlace [data-wp="edit"]'); page.wait_for_selector("#sheet.show .edit-spots", timeout=3000); page.wait_for_timeout(400)
    page.locator("#sheetBody [data-rm]").first.click(); page.wait_for_timeout(200)
    check("show" in (page.get_attribute("#undoBar", "class") or ""), "edit: removing a spot offers Undo")
    page.click("#sheetBody [data-rmplace]"); page.wait_for_timeout(800)
    check("Kyoto" not in page.locator("#windPlace .pill").all_inner_texts() and page.locator('#windPlace .pill.on').inner_text() == "Home spots", "edit: removing the place goes back to home spots")
    page.click("#undoBtn"); page.wait_for_timeout(800)
    check("Kyoto" in page.locator("#windPlace .pill").all_inner_texts(), "edit: Undo brings the place back")
    check(not errors, "where I am: no JavaScript errors %s" % errors[:2])
    ctx.close()


def run():
    static_checks()
    build_site()
    srv, port = serve()
    site = "http://radar.localhost:%d/radar/" % port
    local = "http://127.0.0.1:%d/radar/" % port
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:  # Playwright's own browser missing: use the preinstalled Chromium
            browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH", "/opt/pw-browsers/chromium"))
        for scheme in ("light", "dark"):
            lock_suite(browser, site, scheme)
            do_suite(browser, site, scheme)
            tabs_suite(browser, site, scheme)
            around_suite(browser, site, scheme)
            scout_suite(browser, site, scheme)
        overpass_down_suite(browser, site)
        wind_place_suite(browser, site)
        denied_suite(browser, site)
        home_suite(browser, site)
        instant_suite(browser, site)
        signin_suite(browser, site)
        notes_suite(browser, site, local)
        browser.close()
    srv.shutdown()
    shutil.rmtree(SITE, ignore_errors=True)
    print("\nScreenshots in " + OUT)
    if failures:
        print("%d check(s) failed" % len(failures)); sys.exit(1)
    check(AUDIT["runs"] >= 20, "the new-thing audit ran on tab switches (%d times)" % AUDIT["runs"])
    print("All checks passed")


if __name__ == "__main__":
    run()
