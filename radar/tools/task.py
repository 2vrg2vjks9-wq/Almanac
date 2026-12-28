#!/usr/bin/env python3
"""Runs the parts of a Radar task that need the passphrase or GitHub, so Claude never gets either.

Used by .github/workflows/radar-tasks.yml around a Claude Code run (Claude edits radar/.plain/ only):

  python3 radar/tools/task.py prepare <task>   unlock the vault into radar/.plain/, put the open notes for
                                               this task in radar/.plain/notes.json (opened), write the
                                               task's instructions to $RUNNER_TEMP/prompt.txt and its model
                                               and run=true|false to $GITHUB_OUTPUT
  python3 radar/tools/task.py finish <task>    if Claude succeeded: validate, encrypt and commit
                                               radar/data/*.enc.json, close the handled notes with "Done.",
                                               send the final message to the phone (ntfy); always wipe radar/.plain/

Tasks and their instructions live encrypted in the vault (tasks.enc.json). Needs PK (or RADAR_KEY) and
GITHUB_TOKEN; finish also reads $RUNNER_TEMP/out.json (claude --output-format json).
The Actions log of this public repo is world-readable: this script prints counts and fixed words only.
"""
import base64, datetime, glob, hashlib, json, os, re, shutil, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VAULT = os.path.join(ROOT, "radar", "tools", "vault.mjs")
PLAIN = os.path.join(ROOT, "radar", ".plain")
TMP = os.environ.get("RUNNER_TEMP") or "/tmp"
REPO = os.environ.get("GITHUB_REPOSITORY", "2vrg2vjks9-wq/Almanac")
DATA = ["interests", "feed", "taste", "things", "gear"]  # what a task may change (not "tasks")
SPEND = os.path.join(ROOT, "radar", "spend.json")  # API spend per month (amounts only, nothing personal)

# Low-cost mode (the owner's limit: about 5 euro a month on the API key). Haiku is cheap per token, so the
# real cost is web searches (1 cent each): every task gets a search allowance, a hard cap per run
# (claude --max-budget-usd) and a monthly budget paced over the month, so the total can't pass BUDGET.
# With the subscription token (CLAUDE_CODE_OAUTH_TOKEN) nothing is billed per use: the task's own model
# is used and the budget guard is off.
BUDGET = float(os.environ.get("RADAR_BUDGET_USD") or 5.0)
CHEAP = "claude-haiku-5-5"
LOW = {  # task: (cap per run in USD, web searches allowed; 0 = WebSearch switched off)
    "daily": (0.20, 9),   # raised 19 Nov: runs stopped early and added too little; the monthly guard still caps the total
    "inbox": (0.08, 4),
    "finds": (0.09, 0),
    "concerts": (0.10, 6),  # gigs for you (80 km), concerts and handpan (14 Dec)
    "work": (0.15, 7),
    "bucket": (0.08, 4),
    "watch": (0.10, 5),   # 14 Dec: bonuses get a fixed slot and more room when due
    "courses": (0.08, 4), # Wed and Sun: fun courses for Discover › Courses (10 Dec)
    "roots": (0.08, 4),   # Sundays: communities, regenerative land and inner work for the Roots tab (27 Dec)
    "homes": (0.08, 4),   # Saturdays: holiday homes for You › Holiday homes (28 Dec); scores come from homes.py, free
    "wing": (0.03, 0),    # quick wingfoil check, only when the free pre-check saw new ads (see wing_check)
}
STATUS = os.path.join(ROOT, "radar", "status.json")  # public run status for the app (dates, outcomes, spend; nothing personal)
# When the month's money runs low, these give way first, so the daily refresh and the work search keep running:
# a low-priority run only goes ahead while it leaves RESERVE of the paced budget for the others. Roots isn't one of them:
# it runs once a week, and in December the low-priority runs were skipped for two weeks in a row.
LOW_PRIORITY = {"finds", "concerts", "inbox", "watch", "courses"}
RESERVE = 0.25
SWITCHABLE = {"finds", "concerts", "work", "bucket", "watch", "courses", "roots", "homes"}
SWITCH_AS = {"wing": "finds"}  # the wingfoil watch follows the Second-hand finds switch  # tasks the owner can switch off in Settings (daily and inbox stay on)

# Tasks whose instructions live here instead of in the vault. Keep them free of personal details: they point
# at the encrypted interests for everything about the owner.
BUILTIN = {
    "homes": {
        "prompt": """Radar's holiday-home search: find homes for sale for You › Holiday homes. Radar scores them itself from the
facts you record, so your job is facts, not opinions: never write scores, totals or praise.

radar/homes.json holds the budget (EUR, for the purchase), `ask_max` and the areas with their towns and starting pages. The areas for
this run are listed at the end. Homes are items in radar/.plain/feed.json with kind "home" and:
id ("home-" + a short slug, never reused), area (the area's id), title (plain, e.g. "Stone house in a valley near Cedeira"),
place (hamlet or parish), city (the municipality), price (EUR, a number; `was` = the old price after a drop),
type (house | plot | apartment), house_m2, plot_m2 (numbers; leave out what the page doesn't say),
condition: ready (furnished or lived in), light (kitchen and bathroom there, needs updating), full (sound, but needs a
  full renovation), rebuild (a ruin, or the roof or structure must be redone), unknown (the page doesn't say),
nature: 5 = woods on or right next to the plot, 4 = quiet countryside the page describes, 3 = a rural hamlet or parish
  without more detail, 2 = the edge of a town, 1 = a street in town; nature_note = the words behind it, short,
built (year, when given), url (the ad's own page), summary (one or two sentences in your own words: rooms, water,
outbuildings, what must be done), flags (short warnings: "shared access", "no water connected", "check it was built
legally"; for a house built after 1975 on rural land always the last one), found = today for new ones.

What fits: a house with a big plot (1,000 m2 or more), in or next to woods and close to the sea (within about 15 km), comes
first; an apartment only when it is exceptional. Asking price up to `ask_max` in homes.json. Deep in nature, woods and
quiet count for more than size; when the page mentions woodland (monte, bosque, robles, pinar, eucaliptos, bosco), say so. Never add an empty rural plot unless
the page says a house may be built on it (urban or village land, or a permit): new homes on rural land are generally
banned there, while an old house may be rebuilt. €1-house schemes count when the town has houses on offer now: price 1,
condition rebuild, and the deposit and deadline for the works in the summary.

1. Check the homes already in feed.json for this run's areas on the pages below: update a changed price (keep the old one
   in `was`), and remove homes that are sold, reserved or no longer listed ("vendido", "reservado", "venduto").
2. Open this run's starting pages and the good pages in `interests.homes.sources` ([{name, url, area}]) with WebFetch, and
   ask for every ad's price, house and plot size, condition, place, whether it is sold, and its link. Local agents come
   first: their ads can be opened. On idealista read only the result pages, never the ad pages (/inmueble/, /imovel/,
   /immobile/: its rules forbid that); take the facts from the results and use the ad's address as `url` unopened.
   Use your web searches for agents and portals in areas without pages, and keep good ones in the list (at most 30).
3. Add the 3 to 8 best new homes. The same house is often advertised twice: add it once, with the local agent's page.
   Facts only from the page: a missing plot size or condition stays missing. Never add a url listed in feed.gone.
4. Set interests.homes.checked = today. Final message: exactly "Done." (Radar writes the notification itself).""",
        "quiet": ["Nothing new."],
    },
    "roots": {
        "prompt": """Radar's Roots search: find things around other ways to live for the owner of this Radar, for the Roots tab.

Three themes, nothing else (`cat`): community (ecovillages, intentional communities, co-living, new villages, shared
ownership), land (regenerative farming, food forests, permaculture, rewilding, natural building) and inner
(meditation, breathwork, silent retreats, circles and other practice, secular or from an established tradition).
Leave out the mystical side: channelling, astrology, "new earth" or energy-healing claims, plant-medicine or other drug
ceremonies, and anything promising to cure an illness.

Read radar/.plain/interests.json (about, focus for where the owner is now, work rhythm, taste and diet rules) and
radar/.plain/feed.json. Roots finds are feed items with kind "roots" and: id ("roots-" + a short slug), sub, cat, title,
org (host, community or author), place, city, region (nl, be, de, jp, eu or the country code), start and end
(YYYY-MM-DD) or `when` for something recurring ("Every Wednesday evening"), cost (short text: the price, or what's
asked and given, e.g. "25 h a week for a bed and meals"), summary (one or two sentences in your own words), why (which
part of the profile it fits), url (the page you opened), flags (short warnings), fit (1 to 5), found = today.
- sub "stay": work exchange (Workaway, WWOOF and the like), volunteering on the land, visitor or trial weeks and
  longer stays in a community. Anywhere in the world. Prefer stays that fit around remote work (a few hours a day,
  good internet), short enough to try (one to four weeks), and near wind, surf or nature. The summary says the hours
  asked, what you get, the shortest stay and the season, as far as the page says. Flags for what the owner should
  know first: "fee to join", "min 2 months", "shared room", "no reviews yet", "check diet".
- sub "event": open days, tours, work days, talks, sits, circles, festivals and gatherings. The home city and its
  surroundings first, then the rest of the Netherlands; abroad only for something really worth the trip.
- sub "read": a book, podcast, film or long article that inspires, good storytelling before handbooks. Set `format`
  (book | podcast | film | article), org = the author or show, region "all". Mix new and classic, and now and then a
  critical one: why communities fail counts too.
A retreat, workshop or course isn't a roots item: add it as a course (kind "course", id "course-" + slug, cat "mind" for
retreats and practice or "land" for permaculture, farming and natural building, length day | weekend | week, plus the
fields above); the app shows it in this tab too.

1. Remove roots items that have passed, are full or are no longer offered.
2. Open the pages saved in `interests.roots.sources` ([{name, url, cat}]) with WebFetch first. When the list is
   missing or short, start it with the ones below that work: gen-europe.org/events/ and ecovillage.org/events/
   (ecovillage events and tours), gen-nl.nl/agenda/ and gen-nl.nl/vacatures/ (Dutch ecovillages: agenda, places
   and people wanted), www.workaway.info/en/hostlist?all=1 and www.workaway.info/en/hostlist?country=PT&region=Alentejo
   (work exchange; each host has its own page /en/host/<number>), neos.life/calendar and neos.life/volunteer (a village and
   retreat centre in Alentejo), boeddhistischdagblad.nl/agenda/ (meditation days and retreats). Then use your
   searches for what's thin: something local, a stay somewhere new, something to read. Keep good pages in the
   list (at most 30).
3. Keep 15 to 30 live roots items spread over the three themes and the three kinds, at most 12 of them to read. Give
   fit 5 only to a clear match. Never invent prices, dates or reviews: leave out what the page doesn't say.
4. Final message: follow the push rule; name only something that clearly fits and has a date or a limited number of
   places.""",
        "quiet": ["Nothing new."],
    },
    "courses": {
        "prompt": """Radar's course scout: find fun things for the owner of this Radar to learn, for Discover › Courses.

Read radar/.plain/interests.json (about, the sports and taste, focus for where the owner is now) and
radar/.plain/feed.json. Courses are feed items with kind "course" and: id ("course-" + a short slug), title, org
(school or teacher), place, city, region (nl, be, de, jp, eu or the country code), start and end (YYYY-MM-DD) or
`when` for recurring courses ("Every Saturday", "Monthly, book a date"), price (short text), summary (one or two
sentences: what you do and learn), why (which part of the profile it fits), url (the page you opened), length (day |
weekend | week, where week = five days or more), cat, fit (1 to 5), found = today.
cat is one of: mind (yoga, zen and silent retreats, vipassana, forest bathing), water (wingfoil, windsurf and
sailing clinics, downwind coaching, skipper courses, freediving, surf camps, swimrun and open water), body
(breathwork, shiatsu or massage basics, contact improv, martial arts intensives), making (woodworking, welding,
furniture restoration, tiny house or natural building, van conversion, ceramics, glassblowing, silversmithing,
blacksmithing, knife making), craft (Japanese crafts: kintsugi, indigo dyeing, shodo, woodblock printing, washi,
joinery), repair (bike mechanics, outboard engines, electronics, repair skills), food (fermentation, foraging and
wild food, sourdough, Japanese cooking; check every food course against the diet rules in interests and skip those
that don't fit), land (permaculture design, regenerative farming, beekeeping, rewilding volunteering), creative
(photography, film, music production or DJing, improv theatre, writing, handpan or hang workshops and lessons:
add theme "handpan" to those), outdoor (wilderness first aid, bushcraft,
navigation, mountain and avalanche courses).
Formats, all wanted: day courses near Den Haag (the Randstad), weekends in the Netherlands, Belgium and Germany within
driving distance, week immersions abroad (prefer ones near good wind or surf, or that pair with a trip), and courses
in Japan while focus points there (region "jp"). Be creative and varied: mix the obvious with the unexpected, keep the
list around 15 to 30 live courses spread over the kinds and lengths, and give fit 5 only to courses that clearly match
the profile.

Skill level: for sports and skills the owner already does (see interests: the sports, wind section, hobbies), never
list beginner or intro courses; only intermediate and advanced coaching (for wingfoil and windsurf: downwinders, foil
pumping, jumps and tricks, strapless or race clinics, coaching camps). Beginner courses are fine for things that are
new to the owner.
1. Remove courses that have passed or are fully booked, and beginner courses for sports the owner already does. Never re-add a course in interests.reviewed that was answered
   no or hidden.
2. Open the course pages saved in `interests.courses.sources` ([{name, url, cat}]) with WebFetch first (schools,
   retreat centres, workshop platforms, makerspaces); then use your searches for kinds and formats that are thin in
   the list. Keep good pages in `interests.courses.sources` (at most 30).
3. Add at least 5 new real, current courses this run (pages you opened; dates and prices as the page says).
4. Final message: follow the push rule; name only courses that clearly fit and sell out or start soon.""",
        "quiet": ["Nothing new."],
    },
    "wing": {
        "prompt": """Quick wingfoil check: Radar's free pre-check found new ads on the marketplaces' search pages for the wingfoil
gear search. Be quick: this run has a very small budget.

radar/.plain/new_ads.json lists them: [{site, id, url?, page}]. `url` is the ad's own page when the pre-check saw it;
otherwise find that ad (by id) on `page`, the search page it came from. When the list is empty the pre-check couldn't
read the marketplaces: open the wingfoil search's pages yourself (its queries, newest first) and look for ads that
aren't in gear.json yet.

1. Open each new ad with WebFetch and judge it against the wingfoil rules in radar/.plain/interests.json `gear`
   (sizes, budget, brands, what fits) and the owner's ad ratings below.
2. Add every ad that fits to radar/.plain/gear.json `ads` in the usual format (search "wingfoil", site, country,
   type, brand, title, price as a number, size, location, posted, found = today, url = the ad's own page,
   match hit | maybe, note, shipping). Skip ads already there (same id or url) and ads rated down before.
3. A good find is an ad you marked `hit`, or one priced at least 20% under similar wingfoil ads in gear.json (same
   type, similar size). Your final message names only good finds (title, price, place, and "good deal" when it is
   one), most interesting first, each ending with its id in brackets. Maybes are saved but not named.""",
        "quiet": ["Nothing new."],
    },
    "watch": {
        "prompt": """Radar's monitors: keep an eye on a few things for the owner of this Radar and report what changed.

Read radar/.plain/interests.json. `watching` holds one entry per monitor: {checked, summary, items:[{id, title,
summary, url, date, important, found}], sources:[{name, url}]}; create it when missing. The monitors:
- holiday: holiday-rental rules and prices in the owner's holiday-home spots, the places named in the `D` array of
  casaviento/index.html in this repo (read that file). Watch changes to holiday-rental law and licences (regional and
  national: registration, moratoriums, zoning, taxes), and price per m2 and rental-income trends there.
- houses: new houses for sale matching `settings.house` (when it is missing, skip this monitor): areas (coast = The
  Hague's coast: Scheveningen, Duindorp, Kijkduin, Ockenburgh; wassenaar = Wassenaar, Katwijk, Noordwijk; westland =
  Monster, Ter Heijde, 's-Gravenzande, Hoek van Holland; delft = Delft, Rijswijk; leiden = Leiden, Voorschoten,
  Oegstgeest), price (500 = up to 500k, 750 = 500k to 750k, 1000 = 750k to 1M, 1000+ = above 1M euro), rooms (at
  least), outdoor (garden = must have a garden), type (house = no apartments). Use public listing pages that allow it (check robots.txt; never their APIs),
  newest first; give each listing's address area, asking price, rooms and plot/living m2 in its summary.
- newbuild: new-build projects in Zuid-Holland: sales starts, lotteries and registration deadlines (project and
  developer pages, municipal pages, new-build portals). Mark a registration deadline within 3 weeks important.
- policy: climate-finance and adaptation policy and the funding calendar: EU taxonomy and CSRD changes, EU Mission
  Adaptation, Horizon Europe Cluster 5, EIC, LIFE, Dutch Delta Programme, RVO and NWO calls. For funding calls, give the
  expected or actual opening date and deadline. Mark anything opening or closing within 4 weeks important.
- bonuses: sign-up and switching bonuses in the Netherlands that a careful person can collect at low risk (the owner's
  wish of 25 Nov, a weekly scan): energy supplier switching (overstap/welkomstbonus), bank account bonuses (ING, ABN
  AMRO, Rabobank, Knab, bunq, Revolut, N26 and others), broker and investment apps, crypto exchanges, credit cards,
  telecom and health-insurance switching, referral schemes and cashback platforms. Also free bets at sportsbooks
  licensed by the Kansspelautoriteit (check the KSA licence register; never unlicensed sites), the one gambling offer
  that can come out ahead when hedged across two licensed bookmakers (added 25 Nov at the owner's request): give the
  free-bet value, minimum odds, wagering and stake-returned rules, and a rough value after hedging, and skip offers
  whose terms make that negative. No casino deposit bonuses (wagering makes them lose on average).
  Where to look first (14 Dec: the monitor found nothing for weeks): providers' actievoorwaarden pages and PDFs
  (e.g. abnamro.nl actievoorwaarden, ing.nl, rabobank.nl, knab.nl, bunq.com, the Revolut terms PDFs on
  cdn.revolut.com, DEGIRO, Trading 212, Scalable Capital, Bux), and for energy the bonus overviews of keuze.nl
  (energie-met-cadeau), gaslicht.com and consumentenbond.nl (energie aanbiedingen). Prefer the provider's own terms
  page or PDF. Many bank pages only say "Javascript is required" to a page reader: then take the amount, end date and
  conditions from the terms PDF, the search result itself or a dated comparison page, and end the summary with
  "Unverified: from <site>". Energy welcome bonuses depend on usage and contract: give the range and the typical
  contract (1 or 3 years fixed). Never drop a real offer only because the provider page wouldn't load.
  When this monitor runs, list at least 3 current offers if that many exist (the best value for the effort first);
  if you find fewer, say in `summary` what you checked. Each item: provider and amount in the
  title (e.g. "Knab: EUR 100 for a new account"), and in the summary the conditions (deposit, direct debits, holding
  period, contract length, clawback, BKR registration for credit), the end date in `date` when there is one, and
  whether it is new or changed since last week. For brokers and crypto add "check your employer's personal-dealing
  rules first". Mark important: new offers worth EUR 100 or more, and offers ending within 2 weeks. Keep at most 6:
  the best value for the effort first. Check this monitor at most once a week: skip it when `checked` is less than
  7 days ago.

0. If radar/.plain/notes.json holds a radar-check note (JSON {"check": "<monitor>"}), the owner tapped "Check now":
   check only that monitor, right away, ignoring the weekly limit and the oldest-first rule, then go to step 4.
1. Otherwise: when bonuses was last checked 7 or more days ago (or never), check bonuses plus the one other monitor
   whose `checked` date is oldest; else the 2 oldest others (missing = never; houses only when settings.house is set).
   Spend at least half of your web searches on bonuses when it is due.
2. For each, open its `sources` first with WebFetch (no search needed), then use your web searches only to find new
   good pages; keep the best pages in `sources` (at most 8).
3. Keep at most 6 current items per monitor, newest first: add what's new, drop what has passed or no longer holds,
   keep ids stable for items that remain (new ids: monitor + "-" + a short slug). Each item: a plain title, a one or
   two sentence summary in your own words with the concrete facts, the url you opened, date (YYYY-MM-DD of the
   change, call or listing when known), important: true only when the owner should act or know soon, found = today
   for new items. Only what you opened; never invent.
4. Set `summary` to one plain sentence on where things stand, and `checked` = today, on each monitor you looked at.
5. Final message: follow the push rule; name only important new items.""",
        "quiet": ["Nothing new."],
        "labels": ["radar-check"],
    },
    "bucket": {
        "prompt": """Radar's bucket-list check: look for genuinely good moments for the owner's bucket-list wishes.

Read radar/.plain/interests.json: `about` says who this is for; `bucketlist` holds the wishes as
{id, title, good_time, where, added, checked?}. `good_time` says what would make it a good moment (season, price,
conditions, place); follow it closely.

1. Pick the 3 wishes whose `checked` date is oldest (missing = never checked; those first).
2. For each, find what's true right now: prices, seasons, dates, listings, openings, deals. Prefer opening pages
   directly with WebFetch (booking and flight-search pages, property listing searches, official season or event pages,
   organisers) and keep a short list of good pages per wish in `sources` ([{name, url}]) on the wish, so later runs
   can open them without searching. Use your web searches only to find those pages.
3. When something is a genuinely good moment, add a feed item to radar/.plain/feed.json: kind "bucket",
   bucket = the wish id, title, place, city, region, start/end when it applies, a summary with the concrete facts
   (price, dates, where), why = which part of good_time it meets, the url you opened, found = today, a unique id.
   Remove bucket items for these wishes that have passed or no longer hold. Don't invent: only what you opened.
4. Set `checked` = today (YYYY-MM-DD) on each wish you looked at, even when nothing was good. When a wish has a
   concrete price to watch (a flight, a ticket, a listing), keep the best one found as `price` = {amount, currency,
   what, at, url} on the wish. When a later check finds it clearly lower, that's a good moment: write a bucket item
   whose title starts with "Price drop:" and name the old and new price.
5. Your final message goes to the owner's phone: one or two plain sentences naming the good moments found, or exactly
   "No new bucket-list moments." when there were none.""",
        "quiet": ["No new bucket-list moments."],
    },
    "work": {
        "prompt": """Radar's work search: find freelance and work opportunities for the owner of this Radar.

Read radar/.plain/interests.json: `about`, `work` and `freelance` describe who this is for and what to look
for (field, kind of assignments, rates, languages, places, what to avoid). `settings.work` (when present) holds
the owner's own choices and wins over the rest: `order` (which kind matters most: freelance, job, call or event;
spend most effort there), `volume` (few = 2 to 3 new leads per run, fit 4+ only; mix = 3 to 5 per run, fit 3+;
wide = up to 8 per run), `formats` (remote, hybrid / onsite = in the Netherlands, abroad = only now and then, so
keep abroad roles rare and strong), `levels` (mid, senior; director = only when the fit is strong, at most one per
run) and `freelance` (time available: month = a few days a month, 1-2 or 3-5 days a week; skip assignments that need
more). Give every item a `fit` 1 to 5.
Always include regenerative economics (doughnut and wellbeing economy, circular and bioregional programmes, think
tanks and research roles) and regenerative finance (nature and biodiversity finance, regenerative agriculture funds,
community and ReFi funding, natural-capital roles) in the search: mark those items `theme: "regen"` and keep good
pages in `interests.freelance.sources` with what = "regenerative".
Always include Japan–Europe startup and climate-tech opportunities, in all three kinds: freelance assignments
(market-entry and soft-landing support, scouting, programme design, advisory for Japanese startups or corporates going
to Europe or European ones going to Japan), grant and funding calls (bilateral EU–Japan programmes, Horizon Europe
calls open to Japanese partners, Japanese and European innovation-agency calls for joint climate projects, accelerator
cohorts that bridge the two) and fixed jobs (Japanese climate-tech companies and corporate venture arms in Europe,
European climate-tech companies, funds and agencies building their Japan business, EU–Japan business centres and
chambers). Set `jpeu: true` on those items, region "jp" for roles based in Japan, "eu" or the country otherwise, and
keep good pages in `interests.freelance.sources` with what = "jpeu"; aim for 2 to 4 live items.
Always include wingfoil instructor and coaching work too (kind "freelance", sub "freelance", `theme: "wing"`):
weekend and part-time instructor work at kite, wing and windsurf schools on the Dutch coast and lakes; seasonal
stints at schools in windsurf destinations abroad (Canaries, Tarifa, Portugal, Greece, Sardinia and the like), with
the season's dates; and coaching at wing camps, clinics and events. Give the school or organiser as org, the
dates or season, what qualification they ask for, and the pay or what's offered (board and lodging) when the page
says it. Keep good pages (school vacancy pages, instructor job boards) in `interests.freelance.sources` with
what = "wingfoil"; aim for 1 to 3 live items.
Startup-ecosystem work is part of the normal search too (skip it only when `settings.work.startups.on` is false; when
`settings.work.startups` is missing, use every role, organisation, place and cross-border option below): look for it and mark those items `eco: true` with
`eco_role` mentor | programme | jury | coach: mentor or expert-in-residence pools, programme lead or manager roles,
jury / judge / selection-panel calls (pitch days, challenges, grant selection) and investor-readiness or fundraising
coaching. `orgs`: accelerators = climate accelerators and incubators and their cohort calls; funds = climate funds
and VCs (venture partner, scout, platform roles); public = innovation agencies, development finance institutions and
EU programmes; corporate = corporate venturing and open-innovation challenges. `places`: nl, eu, jpeu (programmes
bridging Japanese and European startups), online (remote mentoring and juries anywhere). `xb` (cross-border
programmes, where the owner has run accelerator programmes for foreign climate startups before): entry = soft-landing
and go-to-Europe programmes for foreign startups (eco_role entry); agencies = calls from trade, investment and
innovation agencies (Japanese and European) for programme partners, mentors or experts; jpcorp = open-innovation,
venture-arm and partnership roles at Japanese companies in Europe; tenders = calls for organisations or experts to
design or run an accelerator or startup programme (eco_role tender). Keep good accelerator,
fund and programme pages in `interests.freelance.sources` with what = "startups" and open them each run; aim for
2 to 4 live `eco` items. Then update radar/.plain/feed.json.

1. Remove work and freelance items whose deadline (or `end`) has passed, or that are clearly filled.
2. Sources: `interests.freelance.sources` is a list of pages worth checking every time (freelance platforms,
   tender and assignment boards, interim agencies, funders' calls, networks and newsletters in the owner's
   field). Open each with WebFetch. If the list is missing or has fewer than 8 good sources, use your web
   searches to find more that fit the profile, and save the good ones there as {name, url, what} so later
   runs can open them without searching. Drop sources that no longer list anything useful.
3. Add new items (aim for at least 6 live `freelance` items and a few `work` items in total; don't duplicate
   by url or title). Freelance: kind "freelance", sub "freelance", `end` and `deadline` = the date to apply by
   (YYYY-MM-DD) when known, org, format (in person / online / hybrid), region (nl, be, de, eu, uk, jp, all),
   a short summary, a `why` that names the match with the profile, the url you opened, and found = today.
   Jobs, calls and grants that fit: kind "work" with sub job | call | grant. Only include things you opened
   and that are open now.
3b. Companies the owner tracks: `interests.companies` [{name, bell, careers?}]. For each, open its `careers`
   page with WebFetch (the jobs or vacancies page; when it is missing, find it with at most one web search per
   company, at most 2 such searches per run, and save it as `careers`). List every open role and freelance or
   interim assignment there as an item (kind/sub as above) with org = the company name exactly as tracked and
   company = the same name, and score each with `fit` 1 to 5 against the profile AND the company's `look_for`
   (when set: e.g. seniority, field, place). Only fit 4 or 5 counts as relevant: give those a `why` naming the
   match in one sentence. Fit 1 to 3: a short neutral `why`, no flags. Remove that company's items that are no
   longer listed. Set `checked` (today) on each company you opened.
4. Your final message is sent to the owner's phone: one or two plain sentences naming the best new leads,
   or exactly "No new work leads." when nothing new was added. Name new roles with fit 4+ at tracked
   companies with bell: true first ("New at <company>: <role>"); never name roles with fit 3 or lower at tracked
   companies, and don't name roles at companies with bell: false unless they are among the best new leads.""",
        "quiet": ["No new work leads."],
    },
}
RULES = """Cost rules for this run (they come before everything below):
- You are on a small monthly budget. Use at most {n} web searches in this run{off}. Web pages you open with
  WebFetch cost almost nothing: prefer opening known pages (venue agendas, organisers, marketplace search
  pages, artist tour pages) over searching.
- Read and change the data files with small, targeted commands (python or jq on radar/.plain/*.json); don't
  print whole files. Keep the files valid JSON after every change, so a stopped run still leaves good data.
- Notes from the phone first, then a quick tidy (remove past items), then spend the rest of the run on NEW items:
  bringing new things is this run's main job. Keep going until you've met the minimum below or used every search
  and opened all known sources; your cap stops the run by itself, so don't stop early to save money.
- Every new item must be real and current (a page you opened), with found = today, and not already in the data,
  in interests.reviewed, rated down or answered "no" before.
- Every url must be the item's own page and must work when you open it (not a search result, home page or a page
  that says it's gone, sold or closed). Never add a url listed in feed.gone (pages that went offline); if a good
  source moved, find its new page.

"""


CONCERT_RULES = ("- Concerts: per artist keep only ONE concert item in feed.json, the nearest upcoming show (the app shows only\n"
                 "  that one); put the artist's other dates briefly in its summary (\"Also: 12 Mar Utrecht, 3 Apr Antwerp\") and\n"
                 "  set `artist` to the artist's name. When it passes, the next date becomes the item.\n"
                 "- Every show of an artist in interests.concertAlerts.artists that isn't in concertAlerts.notified yet\n"
                 "  (artist|YYYY-MM-DD|city): add it to notified and name it in your final message, which goes to the phone,\n"
                 "  as \"Concert: <artist>, <venue>, <city>, <date>\". Name the nearest show first.\n")
EXTRA = {  # added to the cost rules, per task (generic: nothing about the owner)
    "finds": "- Web search is switched off for this task. Open the marketplaces' own search pages with WebFetch instead,\n"
             "  one per query in interests.wanted[].queries (when a search has none, e.g. after the owner edited it, write\n"
             "  2 or 3 short queries per site into it from its title and look_for first), and ask WebFetch\n"
             "  for every ad's title, price, location, date and link:\n"
             "    Marktplaats:   https://www.marktplaats.nl/q/<query>/\n"
             "    2dehands:      https://www.2dehands.be/q/<query>/\n"
             "    Kleinanzeigen: https://www.kleinanzeigen.de/s-<query>/k0   (words joined with -)\n"
             "    Vinted:        https://www.vinted.nl/catalog?search_text=<query>&order=newest_first   (every search;\n"
             "                   site \"vinted\", country \"nl\"; use vinted.be / vinted.de and that country when the search\n"
             "                   is for Belgium or Germany. Write a search's `vinted` queries when it has none yet.)\n"
             "  plus any `sources` pages a search lists. Their /lrp/api/ endpoints are off-limits (robots.txt).\n"
             "- Every ad's `url` must be the ad's own page (Marktplaats/2dehands: /v/... with a<id> or m<id>; Kleinanzeigen:\n"
             "  /s-anzeige/...; Vinted: /items/<id>-...), never the search page. When WebFetch leaves a link out, ask it again for just the href of\n"
             "  that ad by title, or open the search page sorted newest or a narrower query. Existing ads whose url is a\n"
             "  search page: find their own link first this run. Don't write notes about missing links.\n"
             "- Keep ads that still fit, drop ones no longer listed, add new ones. For every ad record `posted`\n"
             "  (YYYY-MM-DD; turn 'Vandaag'/'Heute'/'Gisteren'/'Gestern' and Vinted's 'x dagen geleden' into dates) and the price as a number, so the\n"
             "  app can show how long it has been for sale and compare prices.\n"
             "- interests.watch lists ads the owner watches for a price drop ({adId: {url, title, price, search}}).\n"
             "  Open each url every run; keep that ad in gear.json (same id) even if it no longer fits the filters. When\n"
             "  the price is lower than before, set `was` to the previous price; when the ad is gone, set `gone: true`.\n"
             "  Name every price drop in your final message (it goes to the phone).\n",
    "inbox": "- A note may carry \"Picked ideas\" (JSON that Radar's instant research already found). Open each url;\n"
             "  add the ones that hold up to radar/.plain/things.json `ideas` with a new unique id (\"m-\" + a short slug),\n"
             "  found = today, and drop the rest. Picked city items go to feed.json in the same way.\n",
}
EXTRA["inbox"] += ("- A radar-ask note holds JSON {\"ask\": \"bucket-brainstorm\", \"around\", \"have\"}: suggest 8 bucket-list wishes that\n"
                   "  fit the owner (interests `about`, sports, art, places, taste; a mix of big and small, near and far, some\n"
                   "  surprising; none already in `have` or bucketlist), each {title, good_time, where, why}, and write them to\n"
                   "  interests.suggestions.bucket = {at: now (ISO), around, items: [...]}. No web search needed for this.\n"
                   "- A \"Do: more ideas\" interest note: find 5 to 8 things to do now (Den Haag first, the note says what\n"
                   "  of, and where: a place or coordinates means there, not Den Haag; then set trip = true) and add them to\n"
                   "  things.json `ideas` with new unique ids, found = today, fresh = true.\n"
                   "- A \"Read & listen: more\" note: add 5 new feed items of the kinds it names (release, story,\n"
                   "  news) that fit the owner's taste, each with a url you opened and found = today.\n")
EXTRA["inbox"] += ("- A new bucket-list wish: add it to interests.bucketlist with a new id and do a first check right away\n"
                   "  (good moments now, a few good pages in `sources`, `checked` = today).\n")
EXTRA["inbox"] += ("- A city note (radar-location) or a Do request for a place away from home: also look for padel there (courts\n"
                   "  to book, open matches to join, on Playtomic or club pages) and add them as things ideas with cat \"sport\".\n")
EXTRA["inbox"] += ("- A \"Concert check: <artist>\" note (the owner just followed the artist or switched its alert on): make sure the\n"
                   "  artist is in interests.artists and concertAlerts.artists, find their upcoming shows (own concerts and festival\n"
                   "  slots) in the Netherlands, Belgium or Germany near the border, and follow the concert alert rules below.\n")
EXTRA["inbox"] += CONCERT_RULES
EXTRA["daily"] = EXTRA["inbox"]
EXTRA["wing"] = EXTRA["finds"]
# Handpan and hang (the owner's wish of 11 Dec): concerts, sound baths, gatherings and jams; workshops go to Courses.
HANDPAN_RULES = ("- Handpan and hang: also look for live handpan/hang music: concerts and festival slots by handpan players (kind\n"
                 "  \"concert\"), sound baths, sound journeys and yoga or meditation with live handpan (kind \"meditation\"), and\n"
                 "  handpan gatherings, meetups, jams and festivals (kind \"concert\"), in the Netherlands, Belgium and Germany\n"
                 "  and, while interests.focus is active, around that place (Japan items get region \"jp\"). Set theme \"handpan\"\n"
                 "  on each; keep good pages (players, venues, gathering sites, event calendars) in\n"
                 "  interests.handpan.sources [{name, url}] (at most 20) and open those first. Aim for 2 to 4 live items.\n"
                 "  Name a new handpan show in your final message only when it's within about 80 km of where the owner is\n"
                 "  (Den Haag, or the focus place) and its tickets or places are limited, with its [id].\n")
# You › Gigs for you (the owner's wish of 14 Dec, replacing the artist suggestions of 12 Dec): gigs nearby by acts
# that sound like the followed artists. Only good fits, no fixed number. Kept in interests.suggestions.music.
GIG_RULES = ("- Gigs for you (do this FIRST, before concerts and handpan): keep interests.suggestions.music = {at, items: [...]}\n"
             "  and set `at` = today every run, also when you found nothing good. Look for gigs in the next 8 weeks within\n"
             "  about 80 km of Den Haag (Den Haag, Delft, Leiden, Haarlem, Rotterdam, Amsterdam, Utrecht), by acts the owner\n"
             "  doesn't follow (not in interests.artists or concertAlerts.artists: those are the concert check's job) whose\n"
             "  sound clearly matches one or more followed artists. Include small venues and cafe gigs, not only big halls,\n"
             "  and live handpan/hang gigs and sound baths (handpan: true). Open venue agendas directly (e.g. Paard, Musicon,\n"
             "  De Nieuwe Regentes, Korzo, Amare, Gebr. de Nobel, Patronaat, Rotown, BIRD, Lantaren Venster, Worm, Bimhuis,\n"
             "  Paradiso, Melkweg, Tolhuistuin, Bitterzoet, TivoliVredenburg, EKKO, ACU) and keep the agenda pages that work\n"
             "  in interests.gigSources [{name, url}] (at most 30); open those first next time.\n"
             "  ONLY THE GOOD ONES: add a gig only when you checked the act (its own page, Bandcamp, a streaming page or the\n"
             "  venue's description) and it clearly fits; adding none is fine, never pad. Learn from interests.musicFeedback\n"
             "  (v 2 = followed, 1 = more like this, -1 = not for me: never suggest those acts or close look-alikes again).\n"
             "  Each item: id (\"g-\" + short slug of act and date, never reused), name (the act), about (one line: their\n"
             "  sound and where they're from), date (YYYY-MM-DD), time? (\"20:30\"), venue, city, url (the event or ticket\n"
             "  page, opened), price? (short, e.g. \"EUR 15\" or \"free\"), small? (true for small venues and cafe gigs),\n"
             "  handpan?, based (followed artists it sounds like), found = today. Skip a gig whose url is already a feed item.\n"
             "  Remove past gigs and items without a date (the old artist suggestions); keep at most 25.\n"
             "  Name a gig in your final message only when it's within 3 days or nearly sold out, with its [id].\n")
EXTRA["concerts"] = GIG_RULES + CONCERT_RULES + HANDPAN_RULES
EXTRA["inbox"] += ("- A city note (radar-location): also look for handpan/hang concerts, sound baths and gatherings there during the\n"
                   "  stay (theme \"handpan\", rules as in the concerts task).\n")
# Which Settings switch silences a task's push (the owner turns them on and off on the phone).
PUSH = {"daily": "daily", "inbox": "daily", "finds": "finds", "wing": "finds", "concerts": "concerts", "work": "work", "bucket": "daily", "watch": "watch", "courses": "daily", "roots": "daily", "homes": "watch"}


def say(msg):
    print("radar-task: " + msg, flush=True)


def vault(*args, stdin=None):
    r = subprocess.run(["node", VAULT] + list(args), input=stdin, capture_output=True, text=True)
    if r.returncode:
        say("the vault refused (%s): check the PK secret" % args[0])
        sys.exit(1)
    return r.stdout


def gh(method, path, body=None):
    req = urllib.request.Request("https://api.github.com/repos/" + REPO + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                                          "Accept": "application/vnd.github+json", "User-Agent": "radar-task"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def output(**kv):
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
        for k, v in kv.items():
            f.write("%s=%s\n" % (k, v))


def tasks():
    return json.load(open(os.path.join(PLAIN, "tasks.json")))


# Wind › Windsurf trips: the app estimates flight costs; the daily run checks live fares for the top 3 flight trips
# (tools/trips.py writes them to radar/.plain/trips.json with the app's rules) and the app shows them (interests.fares).
FARES = """Live fares for the Windsurf trips on the Wind tab (do this last, briefly):
radar/.plain/trips.json lists up to 3 windsurf trips by plane ({spot, name, air, out, back}). For each, find the
cheapest return fare for one person with hand luggage from a Dutch airport (AMS, RTM or EIN) to `air`, leaving `out`
and returning `back` (a day either side is fine; then use those dates). Prefer opening fare pages with WebFetch
(airline sites such as transavia.com, ryanair.com, klm.nl, vueling.com, or Google Flights / Skyscanner result pages);
use at most 1 web search for all three. Only record a price you saw on a page. Write interests.fares =
{"at": now (ISO), "items": [{"spot", "out", "back", "from": IATA code, "price": number in EUR, "airline", "url"}]}
(replace the old list; leave a trip out when no fare was found). Don't mention fares in your final message."""


# You › Finds: the owner rates shown ads; the finds task learns from it (interests.adFeedback, see apply_ad_feedback).
AD_FEEDBACK = """The owner's ratings of ads you showed (interests.adFeedback, per search id; "wingfoil" is the gear search):
each has the ad's title t, price p, site, v = up (a good find) or down (not for me) and reasons r: price = too expensive
(or, for up, a good price), far = too far away, near = close by, size = wrong size, model = wrong model or type
(for up: the right model), condition, seller = the seller or ad looked off. Learn from them before you pick ads:
find more like the "up" ones and rank them first; for "down" reasons tighten that search (price: stay well under that
price; far: closer to home or shipping only; size, model: skip that size or model; condition: skip worn or broken
items; seller: skip similar listings). Never add an ad that was rated down again (same id or same listing), and
mark ads that match the "up" pattern as hit. When a search's ratings show a clear pattern, also update that
search's look_for in interests.wanted (or interests.gear for wingfoil) in a few plain words."""


# The owner's rule (19 Nov): every run has to bring new things, not only tidy. Minimum new items per run.
QUOTA = {
    "daily": "Minimum for this run: at least 6 new ideas in things.json (Den Haag first, at least 2 marked fresh) and at "
             "least 4 new feed items across music, art, food, books and film, stories and meditation. Use the sources "
             "you saved before (open their agenda pages) and spread your searches over different kinds.",
    "work": "Minimum for this run: at least 4 new leads in feed.json (jobs, freelance, calls, grants or events; startup "
            "and accelerator work and regenerative economics or finance count), each with a real deadline or date when "
            "the page gives one. Open saved sources first, then search for new ones.",
    "finds": "Minimum for this run: at least 4 new ads across the searches (marked hit or maybe honestly), from the "
             "marketplaces' own search pages; check each search's queries, and try 2 extra wordings when a search "
             "finds nothing.",
    "bucket": "Minimum for this run: for each wish you check, at least 1 concrete, current option (a dated event, trip, "
              "offer or listing) as a bucket feed item, unless the page you opened shows there is truly none.",
    "roots": "Minimum for this run: at least 6 new items, with at least 2 stays, 1 event in or near the owner's home city and "
             "1 thing to read, watch or listen to.",
}


# Every task's final message becomes a push, so it has to be worth one (the owner's rule: no useless notifications).
PUSH_RULE = """The push rule (overrides any other wording about your final message): your final message is sent to the
owner's phone as a notification. Only write one when this run added something the owner would want to act on or know
today: name at most 3 new things, one per line, each as its title with a few words on why or by when, ending with the
thing's id in square brackets (its id in feed, things, gear or watching, e.g. "... apply by 30 Nov [wk-gcf-call]").
Otherwise answer exactly "Nothing new." Never report routine work (past items removed, sources updated, pages
checked, lists tidied, counts), never name things in interests.pushed or interests.reviewed (already pushed, or
already seen by the owner in the app), and no greetings or sign-offs."""
QUIET = ("nothing new", "no new ", "no changes", "nothing to report", "all up to date")


def data_ids():
    """Every "id" in the decrypted data (feed, things, gear, interests incl. watching/bucketlist)."""
    ids = set()
    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("id"), str):
                ids.add(o["id"].strip())
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for f in glob.glob(os.path.join(PLAIN, "*.json")):
        try:
            walk(json.load(open(f)))
        except Exception:
            pass
    return ids


def filter_push(res):
    """Drop lines naming something already pushed (any task, last 60 days) or already seen, opened, saved, tracked or
    hidden in the app (interests.reviewed / tracked), then strip the [id] tags. Remembers what goes out in
    interests.pushed {id or line key: day}. Returns the text to push ("" = nothing left).
    Hard rule (the owner's: no useless notifications): a line only goes out when it ends with the [id] of a thing that
    is really in the data, so reports like "I checked X and found nothing" can never become a push."""
    path = os.path.join(PLAIN, "interests.json")
    try:
        it = json.load(open(path))
    except Exception:
        return ""
    real = data_ids()
    today = datetime.date.today()
    cut = (today - datetime.timedelta(days=60)).isoformat()
    pushed = {k: v for k, v in (it.get("pushed") or {}).items() if isinstance(v, str) and v >= cut}
    known = set(pushed) | set((it.get("reviewed") or {}).keys()) | set((it.get("tracked") or {}).keys())
    keep = []
    for line in str(res or "").splitlines():
        m = re.search(r"\[([^\[\]]{1,80})\]\s*$", line)
        text = re.sub(r"\s*\[[^\[\]]{1,80}\]\s*$", "", line).strip()
        if not text or text.lower().startswith(QUIET):
            continue
        lk = "t:" + re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()[:60]
        ids = [m.group(1).strip()] if m else []
        if not ids or ids[0] not in real:
            continue  # no id, or not a real item: a report about the run, not a new thing
        if any(i in known for i in ids) or lk in known:
            continue
        keep.append(text)
        for k in ids + [lk]:
            pushed[k] = today.isoformat()
    if len(pushed) > 400:
        pushed = dict(sorted(pushed.items(), key=lambda kv: kv[1])[-400:])
    it["pushed"] = pushed
    json.dump(it, open(path, "w"), ensure_ascii=False, indent=1)
    out = "\n".join(keep).strip()
    return "" if out.lower().startswith(QUIET) else out


def worth_pushing(name, res, key):
    """False for empty or 'nothing new' replies, and for a message already pushed today (same task, same text):
    a catch-up run and a late scheduled run can otherwise push twice. Only a short hash is kept (status.json is public)."""
    r = " ".join(str(res or "").split())
    if not r or r.lower().startswith(QUIET) or len(r) < 12:
        return False
    h = hashlib.sha1(r.lower().encode()).hexdigest()[:12]
    try:
        st = json.load(open(STATUS))
    except Exception:
        st = {}
    pushed = st.setdefault("pushed", {})
    today = datetime.date.today().isoformat()
    seen = pushed.get(key) if isinstance(pushed.get(key), dict) else {}
    if seen.get("day") == today and h in (seen.get("hashes") or []):
        return False
    seen = {"day": today, "hashes": ((seen.get("hashes") or []) if seen.get("day") == today else []) + [h]}
    pushed[key] = seen
    try:
        json.dump(st, open(STATUS, "w"), indent=1)
    except Exception:
        pass
    return True


def trip_fares():
    """Run the trip scout for the daily task; True when there are flight trips to price."""
    try:
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "trips.py")], check=True, timeout=120)
        return bool(json.load(open(os.path.join(PLAIN, "trips.json"))))
    except Exception:  # no forecast today: skip the fare check
        say("trip scout: no forecast, skipping fares")
        return False


# Wingfoil watch (the owner's wish, 23 Nov: scan wingfoil gear often and push good finds at once, but keep it
# affordable). An hourly run first reads the marketplaces' search pages itself, without Claude (free): only when it
# sees ads it hasn't seen before does Claude run, on just those ads, with a tiny cap and at most WING_RUNS a day.
# When the pages can't be read (blocked or changed), it falls back to a Claude check every WING_FALLBACK_H hours.
# Ad ids seen are kept encrypted in interests.gearSeen {id: day}; interests.gearScan {day, runs} counts the runs.
WING_RUNS = 6
WING_ADS = 10
WING_FALLBACK_H = 4
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
WING_DEFAULT = ["wingfoil", "wing foil", "foilwing"]


def wing_pages(it):
    """(site, url) for each query of the wingfoil search, newest first where the site allows it."""
    from urllib.parse import quote
    g = it.get("gear") if isinstance(it.get("gear"), dict) else {}
    w = next((x for x in it.get("wanted") or [] if isinstance(x, dict) and x.get("id") == "wingfoil"), {})
    qs = w.get("queries") or g.get("queries") or {}
    def per(site):
        v = qs.get(site) if isinstance(qs, dict) else qs
        v = [x for x in (v or []) if isinstance(x, str) and x.strip()] if isinstance(v, list) else []
        return (v or WING_DEFAULT)[:3]
    out = []
    for q in per("marktplaats"):
        out.append(("marktplaats", "https://www.marktplaats.nl/q/%s/" % quote(q.lower()).replace("%20", "+")))
    for q in per("2dehands"):
        out.append(("2dehands", "https://www.2dehands.be/q/%s/" % quote(q.lower()).replace("%20", "+")))
    for q in per("kleinanzeigen"):
        out.append(("kleinanzeigen", "https://www.kleinanzeigen.de/s-%s/k0" % quote(q.lower()).replace("%20", "-")))
    for q in per("vinted"):
        out.append(("vinted", "https://www.vinted.nl/catalog?search_text=%s&order=newest_first" % quote(q.lower())))
    return out


AD_RE = {
    "marktplaats": [r'(?:href=|"vipUrl":)"(/v/[^"?#]*?/([am]\d{6,})[^"?#]*)', r'"itemId":"([am]\d{6,})"'],
    "2dehands": [r'(?:href=|"vipUrl":)"(/v/[^"?#]*?/([am]\d{6,})[^"?#]*)', r'"itemId":"([am]\d{6,})"'],
    "kleinanzeigen": [r'(?:href|data-href)="(/s-anzeige/[^"?#]*?/(\d{6,})[^"?#]*)"', r'data-adid="(\d{6,})"'],
    "vinted": [r'(?:https://www\.vinted\.nl)?(/items/(\d{6,})[^"\\?#\s]*)', r'data-testid="product-item-id-(\d{6,})'],
}
HOST = {"marktplaats": "https://www.marktplaats.nl", "2dehands": "https://www.2dehands.be",
        "kleinanzeigen": "https://www.kleinanzeigen.de", "vinted": "https://www.vinted.nl"}


def ad_ids(site, text):
    """{id: url or ""} for the ads on a search page (or in a url)."""
    found = {}
    full, bare = AD_RE[site]
    for m in re.finditer(full, text):
        found[m.group(2)] = HOST[site] + m.group(1)
    for m in re.finditer(bare, text):
        found.setdefault(m.group(1), "")
    return found


def wing_check(it, gear):
    """Free pre-check: (run, new ads, reason). Prints counts only."""
    today = datetime.date.today().isoformat()
    scan = it.get("gearScan") if isinstance(it.get("gearScan"), dict) else {}
    runs = scan.get("runs", 0) if scan.get("day") == today else 0
    if runs >= WING_RUNS:
        return False, [], "daily limit reached"
    seen = it.get("gearSeen") if isinstance(it.get("gearSeen"), dict) else {}
    have = set(seen)
    for a in (gear or {}).get("ads") or []:
        if isinstance(a, dict) and a.get("site") in AD_RE:
            have |= set(ad_ids(a["site"], str(a.get("url") or "")))
    new, read = [], 0
    for site, url in wing_pages(it):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "nl,en;q=0.8"})
            with urllib.request.urlopen(req, timeout=20) as r:
                text = r.read(3_000_000).decode("utf-8", "ignore")
        except Exception:
            continue
        ids = ad_ids(site, text)
        if not ids:
            continue
        read += 1
        for i, u in ids.items():
            if i not in have:
                have.add(i)
                new.append({"site": site, "id": i, "url": u or None, "page": url})
    say("wingfoil pre-check: %d page(s) read, %d new ad(s)" % (read, len(new)))
    if not seen and read:  # first run: remember what is listed now (the morning finds covers those)
        it["gearSeen"] = {n["id"]: today for n in new}
        return False, [], "first look"
    if not read:
        last = ((status().get("tasks") or {}).get("wing") or {}).get("at") or ""
        try:
            age = (datetime.datetime.utcnow() - datetime.datetime.strptime(last[:19], "%Y-%m-%dT%H:%M:%S")).total_seconds() / 3600
        except Exception:
            age = 99
        return (age >= WING_FALLBACK_H), [], "pages unreadable"
    return bool(new), new[:WING_ADS], "new ads" if new else "nothing new"


# --- Freep (the owner's wish of 11 Dec: public-sector interim assignments from freep.nl) --------------------------
# Freep has no feed, API or usable search URL, so the work task's prepare step reads four category pages itself (free,
# no Claude): it takes the open assignments (links before the "recently filled" heading), keeps those whose title slug
# matches FREEP_WORDS and that weren't offered before, and writes them to radar/.plain/freep.json. Claude only opens
# those few pages (no web searches). Slugs already offered are kept encrypted in interests.freepSeen {slug: day, 60 days}.
FREEP = "https://www.freep.nl"
FREEP_PAGES = ["beleid-en-adviesdiensten", "financieel-economisch", "omgevingsdiensten", "ruimtelijke-ontwikkeling"]
FREEP_WORDS = re.compile(r"klimaat|duurza|energie|warmte|water|adapta|circula|natuur|biodivers|groen|transitie|"
                         r"financ|fonds|subsid|invest|innovat|econo|impact|startup|ondernem", re.I)
FREEP_MAX = 10
FREEP_LINK = re.compile(r'href="(?:https?://(?:www\.)?freep\.nl)?/opdracht/([a-z0-9][a-z0-9-]{2,150})/?"', re.I)
FREEP_FILLED = re.compile(r"vervuld", re.I)


def freep_open(text):
    """Slugs of the open assignments on one Freep category page, in page order."""
    m = FREEP_FILLED.search(text)
    text = text[:m.start()] if m else text
    out = []
    for s in FREEP_LINK.findall(text):
        s = s.lower()
        if s not in out:
            out.append(s)
    return out


def freep_scan(it, feed, fetch=None):
    """New matching Freep assignments [{url, title, page}]; updates it["freepSeen"]. Prints counts only."""
    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "nl,en;q=0.8"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(3_000_000).decode("utf-8", "ignore")
    fetch = fetch or get
    today = datetime.date.today().isoformat()
    cut = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()
    seen = {k: v for k, v in (it.get("freepSeen") or {}).items() if isinstance(v, str) and v >= cut}
    have = set(seen)
    for x in (feed or {}).get("items") or []:
        m = FREEP_LINK.search('href="%s"' % (x.get("url") or "")) if isinstance(x, dict) else None
        if m:
            have.add(m.group(1).lower())
    new, read = [], 0
    for page in FREEP_PAGES:
        try:
            slugs = freep_open(fetch("%s/opdrachten/%s" % (FREEP, page)))
        except Exception:
            continue
        if slugs:
            read += 1
        for s in slugs:
            if s in have or not FREEP_WORDS.search(s):
                continue
            have.add(s)
            new.append({"url": "%s/opdracht/%s" % (FREEP, s), "title": re.sub(r"-\d+$", "", s).replace("-", " "), "page": page})
    new = new[:FREEP_MAX]
    for n in new:
        seen[n["url"].rsplit("/", 1)[1]] = today
    it["freepSeen"] = dict(sorted(seen.items(), key=lambda kv: kv[1])[-800:])
    say("freep pre-scan: %d page(s) read, %d new match(es)" % (read, len(new)))
    return new


FREEP_RULES = """Freep (freep.nl, interim assignments in the Dutch public sector): radar/.plain/freep.json lists new
assignments whose titles matched the owner's fields, found by a free pre-scan of Freep's category pages. Open each url
with WebFetch (no web searches needed). Add the ones that are still open and fit the profile (fit 3 or more) as kind
"freelance", sub "freelance", region "nl", org = the organisation on the page, the hours per week and maximum rate in
`cost` (e.g. "32 h/week, max €110/h"), `end` and `deadline` = the date to respond by when the page gives one, and a `why`
that names the match. Skip the rest without comment. Don't add freep.nl to interests.freelance.sources: the pre-scan
covers it."""


# --- Dead links (the owner's wish of 10 Dec: no more links to pages that are gone) -------------------------------
# `links` runs before every task run (radar-tasks.yml), at most once every LINK_EVERY hours, with no Claude and no
# cost. It opens each link in feed, things, gear and watching that wasn't checked in the last LINK_RECHECK days and
# removes items whose page is gone. Gone = 404/410, or a removed-ad page; softer signs (the domain no longer resolves,
# a deep link that now lands on the home page, a "page not found" title) need two checks on different days.
# Blocked, rate-limited or slow pages count as alive. Removed feed items go to `feed.gone` (60 days) so the app keeps
# saved ones, marked "Page gone", and the tasks never add those links again. The phone can report a link too
# ("Link doesn't work" in the details sheet, `dead` in radar-track): apply removes it at once.
LINK_EVERY, LINK_RECHECK, LINK_MAX = 20, 3, 260
GONE_TEXT = re.compile(r"niet meer beschikbaar|advertentie is verwijderd|advertentie is niet|nicht mehr verf[üu]gbar|"
                       r"anzeige ist nicht mehr|annonce n.est plus|no longer available|listing (?:has been |was )?removed|"
                       r"item (?:has been |was )?(?:sold|removed)|job (?:is )?no longer|vacature is (?:niet meer|gesloten)|"
                       r"position has been filled|this page (?:does not|doesn.t) exist", re.I)
NOT_FOUND_TITLE = re.compile(r"\b404\b|not found|niet gevonden|nicht gefunden|introuvable|page (?:does not|doesn.t) exist|"
                             r"pagina bestaat niet|seite existiert nicht", re.I)


def link_state(url):
    """'dead', 'soft' (needs a second look) or 'ok' for one link."""
    import socket, urllib.error, urllib.parse
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "nl,en;q=0.8"})
        with urllib.request.urlopen(req, timeout=15) as r:
            final, body = r.geturl(), r.read(200000).decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return "dead" if e.code in (404, 410) else "ok"
    except urllib.error.URLError as e:
        return "soft" if isinstance(getattr(e, "reason", None), socket.gaierror) else "ok"
    except Exception:
        return "ok"
    a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(final)
    m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    title = re.sub(r"\s+", " ", m.group(1)) if m else ""
    head = title + " " + re.sub(r"<[^>]+>", " ", body[:60000])[:6000]
    if GONE_TEXT.search(title) or (GONE_TEXT.search(head) and len(a.path) > 1 and not re.search(r"/(search|zoeken|q)/", a.path)):
        return "dead" if re.search(r"marktplaats|2dehands|kleinanzeigen|vinted", a.netloc) else "soft"
    if len(a.path.strip("/")) > 1 and b.path.strip("/") in ("", "en", "nl", "de", "index.html", "home") and not b.query:
        return "soft"
    if NOT_FOUND_TITLE.search(title) or re.search(r"/(404|not-found|niet-gevonden|error)(/|\.|$)", b.path, re.I):
        return "soft"
    return "ok"


NO_CHECK = re.compile(r"^https?://(?:www\.)?idealista\.", re.I)  # its robots.txt forbids opening ads; the homes run checks its lists


def link_items(it, feed, things, gear):
    """(list, item) pairs for every item with a web link."""
    out = [(feed.get("items"), x) for x in feed.get("items") or []]
    out += [(things.get("ideas"), x) for x in things.get("ideas") or []]
    out += [(gear.get("ads"), x) for x in gear.get("ads") or []]
    for w in ((it.get("watching") or {}).values() if isinstance(it.get("watching"), dict) else []):
        if isinstance(w, dict):
            out += [(w.get("items"), x) for x in w.get("items") or []]
    return [(l, x) for l, x in out if isinstance(l, list) and isinstance(x, dict) and str(x.get("url") or "").startswith("http")]


def drop_dead(it, feed, things, gear, urls=(), ids=()):
    """Remove items whose url or id is listed; keep removed feed items in feed.gone. Returns how many went."""
    urls, ids, n = set(urls), {str(i) for i in ids}, 0
    today = datetime.date.today().isoformat()
    gone = [g for g in (feed.get("gone") or []) if isinstance(g, dict) and str(g.get("day", "")) >= (datetime.date.today() - datetime.timedelta(days=60)).isoformat()]
    for lst, x in link_items(it, feed, things, gear) + [(feed.get("items"), x) for x in feed.get("items") or [] if isinstance(x, dict)]:
        hit = x.get("url") in urls or str(x.get("id")) in ids or ("f-" + str(x.get("id"))) in ids
        if hit and x in lst:
            lst.remove(x); n += 1
            if lst is feed.get("items"):
                gone.append(dict(x, gone=True, day=today))
    feed["gone"] = gone[-200:]
    dead = it.get("deadLinks") if isinstance(it.get("deadLinks"), dict) else {}
    for u in urls:
        dead[hashlib.sha256(u.encode()).hexdigest()[:12]] = today
    cut = (datetime.date.today() - datetime.timedelta(days=180)).isoformat()
    it["deadLinks"] = {k: v for k, v in dead.items() if v >= cut}
    return n


def plain_data():
    def load(n, d):
        f = os.path.join(PLAIN, n + ".json")
        return json.load(open(f)) if os.path.exists(f) else d
    return load("interests", {}), load("feed", {"items": []}), load("things", {"ideas": []}), load("gear", {"ads": []})


def save_plain(it, feed, things, gear):
    for n, d in (("interests", it), ("feed", feed), ("things", things), ("gear", gear)):
        if n == "interests" or os.path.exists(os.path.join(PLAIN, n + ".json")) or d.get("gone"):
            json.dump(d, open(os.path.join(PLAIN, n + ".json"), "w"), indent=1, ensure_ascii=False)


def links():
    """Check links and remove items whose page is gone (see above). Commits the data when anything changed."""
    from concurrent.futures import ThreadPoolExecutor
    st = status()
    last = (st.get("links") or {}).get("at", "")
    if last and datetime.datetime.utcnow() - datetime.datetime.fromisoformat(last) < datetime.timedelta(hours=LINK_EVERY):
        return
    vault("unlock")
    try:
        it, feed, things, gear = plain_data()
        chk = it.get("linkCheck") if isinstance(it.get("linkCheck"), dict) else {}
        today = datetime.date.today()
        due = {}
        for _, x in link_items(it, feed, things, gear):
            if NO_CHECK.match(x["url"]):
                continue
            u = x["url"]; k = hashlib.sha256(u.encode()).hexdigest()[:12]
            c = chk.get(k) if isinstance(chk.get(k), list) else ["", 0]
            if not c[0] or (today - datetime.date.fromisoformat(c[0])).days >= LINK_RECHECK or c[1]:
                due[u] = (k, c)
        todo = sorted(due, key=lambda u: due[u][1][0])[:LINK_MAX]
        with ThreadPoolExecutor(10) as ex:
            states = dict(zip(todo, ex.map(link_state, todo)))
        dead = set()
        for u, s in states.items():
            k, c = due[u]
            strikes = (c[1] + 1 if c[0] != today.isoformat() else c[1]) if s == "soft" else 0
            if s == "dead" or strikes >= 2:
                dead.add(u)
            chk[k] = [today.isoformat(), strikes]
        live = {hashlib.sha256(x["url"].encode()).hexdigest()[:12] for _, x in link_items(it, feed, things, gear)}
        it["linkCheck"] = {k: v for k, v in chk.items() if k in live and k not in {due[u][0] for u in dead}}
        n = drop_dead(it, feed, things, gear, urls=dead) if dead else 0
        save_plain(it, feed, things, gear)
        os.remove(os.path.join(PLAIN, "tasks.json"))
        vault("lock")
        st = status(); st["links"] = {"at": datetime.datetime.utcnow().replace(microsecond=0).isoformat(), "checked": len(states), "removed": n}
        json.dump(st, open(STATUS, "w"), indent=1)
        say("links: %d checked, %d removed" % (len(states), n))
        files = ["radar/data/%s.enc.json" % n for n in DATA] + ["radar/status.json"]
        subprocess.run(["git", "add", "--"] + files, cwd=ROOT, check=True)
        if subprocess.run(["git", "diff", "--cached", "--quiet", "--"] + files, cwd=ROOT).returncode == 0:
            return
        subprocess.run(["git", "-c", "user.name=Radar", "-c", "user.email=radar@users.noreply.github.com",
                        "commit", "-q", "-m", "Radar links"], cwd=ROOT, check=True)
        for _ in range(3):
            if git("pull", "-q", "--rebase", "origin", "main").returncode == 0 and git("push", "-q", "origin", "HEAD:main").returncode == 0:
                return
        say("couldn't save the link check; it runs again next time")
    finally:
        shutil.rmtree(PLAIN, ignore_errors=True)


def save_quietly(name, files=("radar/data/interests.enc.json",)):
    """Encrypt and commit data without a Claude run (the wingfoil watch's first look, homes when money is short)."""
    os.remove(os.path.join(PLAIN, "tasks.json"))
    vault("lock")
    files = list(files)
    subprocess.run(["git", "add", "--"] + files, cwd=ROOT, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet", "--"] + files, cwd=ROOT).returncode == 0:
        return
    subprocess.run(["git", "-c", "user.name=Radar", "-c", "user.email=radar@users.noreply.github.com",
                    "commit", "-q", "-m", "Radar %s" % name], cwd=ROOT, check=True)
    for _ in range(3):
        if git("pull", "-q", "--rebase", "origin", "main").returncode == 0 and git("push", "-q", "origin", "HEAD:main").returncode == 0:
            return
    say("couldn't save the first look; it tries again next run")


# --- Holiday homes (28 Dec): the free part around Claude's run, see homes.py ------------------------------------
def homes_module():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import homes
    return homes


def homes_prepare():
    """Add hand-found homes, measure new areas and score everything, before (and also without) a Claude run. Keeps the
    list as it stood in .plain/homes_before.json. The log gets counts and the measured figures of public areas only."""
    H = homes_module()
    it, feed, things, gear = plain_data()
    n = H.starters(it, feed)
    m = H.climate(it)
    lst = H.tidy(it, feed)
    if n:
        feed["updated"] = datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    save_plain(it, feed, things, gear)
    json.dump(lst, open(os.path.join(PLAIN, "homes_before.json"), "w"), ensure_ascii=False)
    say("homes: %d in the list, %d added by hand, %d area(s) measured" % (len(lst), n, m))
    for name, e in H.probe():
        say("homes probe %s: hamlet %s (%s, %s), woods %s%%, sea %s km" % (name, e["hamlet"], e["lat"], e["lon"], e["woods"], e["sea"]))
    mine = {s["id"] for s in H.load().get("starters") or []}  # hand-found ones are public in homes.json already
    for h in [h for h in lst if h["id"] in mine]:
        say("homes %s: %s, woods %s%%, sea %s km, total %s, %s" % (h["id"], "hamlet" if h["env"]["hamlet"] else "town only", h["env"]["woods"], h["env"]["sea"], h["total"], "".join(str(x["s"] or "?") for x in h["scores"])))
    for k, c in sorted(it["homes"]["climate"].items()):
        say("homes climate %s: %s" % (k, ", ".join("%s %s" % (x, c.get(x)) for x in ("wing", "winter", "summer", "rain", "swell"))))


def homes_finish():
    """Score what Claude recorded; returns the push text."""
    H = homes_module()
    it, feed, things, gear = plain_data()
    try:
        before = json.load(open(os.path.join(PLAIN, "homes_before.json")))
    except Exception:
        before = []
    lst = H.tidy(it, feed, before=before)
    save_plain(it, feed, things, gear)
    ids = {b.get("id") for b in before}
    say("homes: %d in the list, %d new, %d taken off" % (len(lst), sum(1 for h in lst if h["id"] not in ids), len(ids - {h["id"] for h in lst})))
    return H.push_text(lst, ids)


def prepare(name):
    vault("unlock")
    snapshot_ids()
    if name == "homes":
        homes_prepare()
    if name == "wing":
        ip, gp = os.path.join(PLAIN, "interests.json"), os.path.join(PLAIN, "gear.json")
        it = json.load(open(ip))
        gear = json.load(open(gp)) if os.path.exists(gp) else {}
        go, new, why = wing_check(it, gear)
        if go and settings().get("tasks", {}).get("finds") is False:
            go, why = False, "switched off"
        if go:
            today = datetime.date.today().isoformat()
            cut = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()
            seen = {k: v for k, v in (it.get("gearSeen") or {}).items() if isinstance(v, str) and v >= cut}
            for n in new:
                seen[n["id"]] = today
            it["gearSeen"] = dict(sorted(seen.items(), key=lambda kv: kv[1])[-1500:])
            scan = it.get("gearScan") if isinstance(it.get("gearScan"), dict) else {}
            it["gearScan"] = {"day": today, "runs": (scan.get("runs", 0) if scan.get("day") == today else 0) + 1}
            json.dump(new, open(os.path.join(PLAIN, "new_ads.json"), "w"), indent=1)
        json.dump(it, open(ip, "w"), ensure_ascii=False, indent=1)
        say("wingfoil: %s" % why)
        if not go:
            if why == "first look":
                save_quietly("wing")  # keep the ads listed now, so only later ones count as new
            output(run="false", model=CHEAP, cap="", nosearch="true")
            return
    t = tasks().get(name) or BUILTIN.get(name)
    if not isinstance(t, dict):
        say("unknown task"); sys.exit(1)
    if name == "inbox":  # requests from the app that need Claude now (brainstorm), when Cloudflare has no Claude key
        t = dict(t, labels=list(t.get("labels", [])) + ["radar-ask"])
    notes = []
    for label in t.get("labels", []):
        for i in gh("GET", "/issues?state=open&per_page=100&labels=" + label):
            if "pull_request" in i or any(n["number"] == i["number"] for n in notes):
                continue
            notes.append({"number": i["number"], "label": label, "text": vault("open", "-", stdin=i.get("body") or "").strip()})
    notes.sort(key=lambda n: n["number"])
    json.dump(notes, open(os.path.join(PLAIN, "notes.json"), "w"), indent=1, ensure_ascii=False)
    open(os.path.join(TMP, "notes.txt"), "w").write(" ".join(str(n["number"]) for n in notes))
    snap = {}
    for n in DATA:
        f = os.path.join(PLAIN, n + ".json")
        if os.path.exists(f):
            snap[n] = content_hash(json.load(open(f)))
    json.dump(snap, open(os.path.join(TMP, "snap.json"), "w"))
    run = bool(notes) or not t.get("needs_notes")
    fares = name == "daily" and trip_fares()
    billed = os.environ.get("SUBSCRIPTION") != "true"
    cap, searches = LOW.get(name, (0.05, 2))
    prompt = t["prompt"]
    if billed:
        rules = RULES.format(n=searches, off=" (WebSearch is switched off: open pages directly)" if not searches else "")
        prompt = rules.rstrip("\n") + "\n" + EXTRA.get(name, "") + "\n" + prompt
        if run:
            spent, allowed = budget_now()
            manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"  # started by hand: skip the reserve (13 Dec), keep the cap
            need = spent + cap + (allowed * RESERVE if name in LOW_PRIORITY and not notes and not manual else 0)
            if need > allowed:
                say("budget: $%.2f of $%.2f used this month, $%.2f allowed so far: skipping this run" % (spent, budget(), allowed))
                set_status(name, "skipped: budget")
                run = False
    if run and (name in SWITCHABLE or name in SWITCH_AS) and settings().get("tasks", {}).get(SWITCH_AS.get(name, name)) is False:
        say("switched off in Settings")
        run = False
    if fares:
        prompt += "\n\n" + FARES
    if name in ("finds", "wing"):
        prompt += "\n\n" + AD_FEEDBACK
    if name == "work" and run:
        it, feed, _, _ = plain_data()
        try:
            fp = freep_scan(it, feed)
        except Exception:
            fp = []
            say("freep pre-scan: failed")
        json.dump(it, open(os.path.join(PLAIN, "interests.json"), "w"), ensure_ascii=False, indent=1)
        if fp:
            json.dump(fp, open(os.path.join(PLAIN, "freep.json"), "w"), indent=1, ensure_ascii=False)
            prompt += "\n\n" + FREEP_RULES
    if name == "homes":
        prompt += "\n\n" + "\n".join("This run: %s (area id %s; towns: %s)\n%s" % (a["name"], a["id"], a["towns"], "\n".join("  " + u for u in a["pages"]) or "  no pages yet: search for agents")
                                      for a in homes_module().this_run())
    if name in QUOTA:
        prompt += "\n\n" + QUOTA[name]
    if name != "homes":  # its push is written by homes.py
        prompt += "\n\n" + PUSH_RULE
    open(os.path.join(TMP, "prompt.txt"), "w").write(prompt)
    output(model=CHEAP if billed else (t.get("model") or "claude-sonnet-5-5"), run=str(run).lower(),
           cap=("%.2f" % cap) if billed else "", nosearch="true" if billed and not searches else "false")
    say("%d note(s); %s" % (len(notes), ("running Claude (%s)" % ("low-cost" if billed else "subscription")) if run else "nothing to do"))
    if name == "homes" and not run:  # no money or switched off: hand-found homes and fresh scores still go live
        os.remove(os.path.join(PLAIN, "homes_before.json"))
        save_quietly(name, ["radar/data/interests.enc.json", "radar/data/feed.enc.json", "radar/status.json"])


STAMPED = ["feed", "things", "taste", "gear"]  # files whose `updated` the app shows ("updated 3 days ago")


def content_hash(d):
    import hashlib
    d = dict(d) if isinstance(d, dict) else d
    if isinstance(d, dict):
        d.pop("updated", None)
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def stamp():
    """Set `updated` to now on every shown data file whose content this run changed (Claude often forgets,
    and the app would keep saying "updated 39 days ago")."""
    import datetime
    try:
        snap = json.load(open(os.path.join(TMP, "snap.json")))
    except Exception:
        snap = {}
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    n = 0
    for name in STAMPED:
        f = os.path.join(PLAIN, name + ".json")
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        if isinstance(d, dict) and content_hash(d) != snap.get(name):
            d["updated"] = now
            json.dump(d, open(f, "w"), indent=1, ensure_ascii=False)
            open(f, "a").write("\n")
            n += 1
    say("stamped as updated: %d file(s)" % n)


def status():
    try:
        d = json.load(open(STATUS))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


# --- Quality report (the owner's wish of 11 Dec): how many new things each run added, and an alert when a
# search is stuck. status.json `quality` {task: [{at, added, ok}] (last 8)} is public: counts only. A broken key or
# empty credit pushes at once (once a day); any other search that failed or added nothing twice in a row pushes
# once every 3 days. Inbox, apply and the wingfoil watch are left out (finding nothing there is normal).
QUALITY_SKIP = {"inbox", "apply", "wing"}
TASK_LABEL = {"daily": "daily update", "finds": "second-hand finds", "concerts": "concerts and handpan", "work": "work search",
              "bucket": "bucket list", "watch": "Watching", "courses": "courses", "roots": "Roots search", "homes": "holiday-home search"}
RUN_ERROR = {"kind": "none"}


def item_ids():
    """Keys of every item in the data (feed, ideas, ads, Watching), to count what a run added."""
    ids = set()
    for n, key in (("feed", "items"), ("things", "ideas"), ("gear", "ads")):
        try:
            d = json.load(open(os.path.join(PLAIN, n + ".json")))
        except Exception:
            continue
        ids |= {n + ":" + str(x["id"]) for x in d.get(key) or [] if isinstance(x, dict) and x.get("id") is not None}
    try:  # music suggestions live in interests (You › Gigs for you)
        sg = (json.load(open(os.path.join(PLAIN, "interests.json"))).get("suggestions") or {}).get("music") or {}
        ids |= {"music:" + str(x["id"]) for x in sg.get("items") or [] if isinstance(x, dict) and x.get("id")}
    except Exception:
        pass
    try:
        w = json.load(open(os.path.join(PLAIN, "interests.json"))).get("watching") or {}
        for k, m in (w.items() if isinstance(w, dict) else []):
            for x in (m.get("items") or []) if isinstance(m, dict) else []:
                if isinstance(x, dict):
                    ids.add("w:%s:%s" % (k, x.get("id") or x.get("url") or x.get("title")))
    except Exception:
        pass
    return ids


def snapshot_ids():
    try:
        json.dump(sorted(item_ids()), open(os.path.join(TMP, "radar-ids.json"), "w"))
    except Exception:
        pass


def added_count():
    try:
        before = set(json.load(open(os.path.join(TMP, "radar-ids.json"))))
    except Exception:
        return None
    return len(item_ids() - before)


def quality(d, name, ok, added):
    """Add this run to status `quality` and push when the search is stuck (see above)."""
    import datetime
    if name in ("apply",):
        return
    q = d.setdefault("quality", {})
    runs = (q.get(name) or [])[-7:] + [{"at": datetime.date.today().isoformat(), "added": added if added is not None else 0, "ok": ok}]
    q[name] = runs
    today = datetime.date.today()
    sent = d.setdefault("alerted", {})
    kind = str(RUN_ERROR.get("kind", "none")).lower()
    key_bad = kind in ("auth", "credit") or "api key" in kind or "x-api-key" in kind
    msg, akey, every = None, name, 3
    if not ok and key_bad:
        msg = ("Radar can't reach Claude: the API key was refused, so no search can run. Make a new key at "
               "console.anthropic.com and save it as ANTHROPIC_API_KEY in the Almanac repo (Settings, Secrets, Actions).")
        if kind == "credit":
            msg = "Radar's searches stopped: the Anthropic account is out of credit. Top it up at console.anthropic.com (Billing)."
        akey, every = "key", 1
    elif name not in QUALITY_SKIP and len(runs) >= 2 and all((not r["ok"]) or not r["added"] for r in runs[-2:]):
        failed = all(not r["ok"] for r in runs[-2:])
        msg = "Radar's %s %s in its last 2 runs. It keeps trying; Settings shows each search's results." % (
            TASK_LABEL.get(name, name), "didn't finish" if failed else "found nothing new")
    if not msg:
        return
    last = sent.get(akey)
    if last and (today - datetime.date.fromisoformat(last)).days < every:
        return
    sent[akey] = today.isoformat()
    try:
        notify(msg)
    except Exception:
        pass


def set_status(name, result, cost=None, added=None):
    """Record a task's last run for the app's status card and the catch-up: when, how it went, what it cost.
    Only dates, fixed outcome words and amounts: the file is public."""
    import datetime
    d = status()
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    t = d.setdefault("tasks", {})
    e = {"at": now, "result": result}
    if cost is not None:
        e["cost"] = round(cost, 3)
    if added is not None:
        e["added"] = added
    t[name] = e
    if result in ("ok", "failed"):
        quality(d, name, result == "ok", added)
    d["month"] = month()
    d["spent"] = round(float(ledger().get(month(), 0)), 3)
    d["by_task"] = (ledger().get("by_task") or {}).get(month()) or {}
    d["budget"] = budget()
    d["mode"] = "subscription" if os.environ.get("SUBSCRIPTION") == "true" else "api"
    d["updated"] = now
    json.dump(d, open(STATUS, "w"), indent=1, sort_keys=True)
    open(STATUS, "a").write("\n")


def mark_run(name):
    """Kept for older callers: a run happened today (the catch-up reads status.json)."""
    pass


def month():
    return subprocess.run(["date", "-u", "+%Y-%m"], capture_output=True, text=True).stdout.strip()


def ledger():
    try:
        return json.load(open(SPEND))
    except Exception:
        return {}


def settings():
    """The owner's Settings (from the phone, applied by `task.py apply`): {notify:{...}, budget, tasks:{...}}."""
    try:
        return json.load(open(os.path.join(PLAIN, "interests.json"))).get("settings") or {}
    except Exception:
        return {}


def budget():
    try:
        b = float(settings().get("budget") or 0)
        if 1 <= b <= 100:
            return b
    except Exception:
        pass
    return BUDGET


def budget_now():
    """Spend so far this month, and how much may be spent by today (the budget paced evenly over the month,
    one day ahead), so a busy week can't use up the month."""
    import calendar, datetime
    d = datetime.datetime.utcnow()
    days = calendar.monthrange(d.year, d.month)[1]
    spent = float(ledger().get(month(), 0))
    b = budget()
    return spent, min(b, b * (d.day + 1) / days)


def record(cost, task=None):
    """Add a billed run's cost to the ledger and commit it (even when the run failed: the money is spent).
    `by_task` {month: {task: [runs, cost]}} feeds the per-search breakdown in Settings (amounts only)."""
    led = ledger()
    led[month()] = round(float(led.get(month(), 0)) + cost, 4)
    bt = led.pop("by_task", None) or {}
    if task:
        m = bt.setdefault(month(), {})
        r = m.get(task) or [0, 0]
        m[task] = [int(r[0]) + 1, round(float(r[1]) + cost, 4)]
    led = {k: led[k] for k in sorted(led)[-12:]}
    if bt:
        led["by_task"] = {k: bt[k] for k in sorted(bt)[-3:]}
    json.dump(led, open(SPEND, "w"), indent=1)
    open(SPEND, "a").write("\n")


def run_facts():
    """Log only non-personal facts about Claude's run (outcome, turns, cost, error kind) so failures and
    spend can be seen in the public log without exposing anything Claude read or wrote."""
    try:
        out = json.load(open(os.path.join(TMP, "out.json")))
    except Exception:
        out = {}
    try:
        err = open(os.path.join(TMP, "claude.err")).read().lower()
    except Exception:
        err = ""
    text = (err + " " + str(out.get("result") or "")[:500]).lower()
    kind = "none"
    for k, words in (("credit", ("credit balance", "billing")), ("rate limit", ("rate_limit", "rate limit", "429")),
                     ("overloaded", ("overloaded", "529")), ("auth", ("authentication", "invalid x-api-key", "401")),
                     ("usage limit", ("usage limit",)), ("context", ("prompt is too long",)),
                     ("model", ("not_found_error", "model:", "invalid model", "issue with the selected model"))):
        failed = out.get("is_error") or out.get("subtype") != "success"
        if failed and any(w in text for w in words):
            kind = k
            break
    if kind == "none" and out.get("is_error") and out.get("num_turns", 9) <= 1 and not out.get("total_cost_usd"):
        # failed before Claude did any work: the message is an API or CLI error, never data, so it's safe to show
        kind = "api: " + " ".join(str(out.get("result") or err or "?").split())[:160]
    cost = out.get("total_cost_usd")
    RUN_ERROR["kind"] = kind
    say("run: outcome=%s turns=%s cost=%s error=%s" % (
        out.get("subtype", "no output"), out.get("num_turns", "?"),
        ("$%.2f" % cost) if isinstance(cost, (int, float)) else "?", kind))
    say("run tools: " + tool_counts())


def tool_counts(home=None):
    """Which tools Claude used and how often, from Claude Code's own transcript on the runner (13 Dec: the music run
    saved nothing and the log couldn't say why). Only tool names, failure counts and the base names of Radar's own
    data files it wrote: never queries, URLs or content, because this log is public."""
    import collections, glob
    files = sorted(glob.glob(os.path.join(home or os.path.expanduser("~"), ".claude", "projects", "*", "*.jsonl")),
                   key=os.path.getmtime)
    if not files:
        return "no transcript"
    use, bad, wrote = collections.Counter(), 0, collections.Counter()
    for line in open(files[-1], errors="replace"):
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except Exception:
            continue
        for c in content if isinstance(content, list) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use":
                use[str(c.get("name"))[:30]] += 1
                f = os.path.basename(str((c.get("input") or {}).get("file_path") or ""))
                if c.get("name") in ("Write", "Edit", "MultiEdit") and f in {n + ".json" for n in DATA}:
                    wrote[f] += 1
            elif c.get("type") == "tool_result" and c.get("is_error"):
                bad += 1
    return "%s; failed %d; wrote %s" % (", ".join("%s %d" % kv for kv in sorted(use.items())) or "none", bad,
                                         ", ".join("%s %d" % kv for kv in sorted(wrote.items())) or "nothing")


def music_facts():
    """Counts only: followed artists and music suggestions after a concerts run."""
    try:
        it = json.load(open(os.path.join(PLAIN, "interests.json")))
    except Exception:
        return "interests unreadable"
    n = lambda v: len(v) if isinstance(v, (list, dict)) else 0
    sg = ((it.get("suggestions") or {}).get("music") or {})
    return "artists followed %d, concert alerts %d, music suggestions %d, feedback %d" % (
        n(it.get("artists")), n((it.get("concertAlerts") or {}).get("artists")), n(sg.get("items")), n(it.get("musicFeedback")))


def result():
    try:
        out = json.load(open(os.path.join(TMP, "out.json")))
        if out.get("is_error") or out.get("subtype") != "success":
            return None
        return str(out.get("result") or "").strip()
    except Exception:
        return None


def stopped_at_cap():
    try:
        out = json.load(open(os.path.join(TMP, "out.json")))
    except Exception:
        return False
    return "budget" in str(out.get("subtype", "")).lower()


def save_spend():
    """Commit only the spend ledger (used when a billed run failed and nothing else is saved)."""
    files = [f for f in ("radar/spend.json", "radar/status.json") if os.path.exists(os.path.join(ROOT, f))]
    if not files:
        return
    subprocess.run(["git", "add", "--"] + files, cwd=ROOT)
    if subprocess.run(["git", "diff", "--cached", "--quiet", "--"] + files, cwd=ROOT).returncode == 0:
        return
    subprocess.run(["git", "-c", "user.name=Radar", "-c", "user.email=radar@users.noreply.github.com",
                    "commit", "-q", "-m", "Radar spend"], cwd=ROOT)
    for _ in range(3):
        if git("pull", "-q", "--rebase", "origin", "main").returncode == 0 and git("push", "-q", "origin", "HEAD:main").returncode == 0:
            return


def git(*args):
    tok = base64.b64encode(("x-access-token:" + os.environ["GITHUB_TOKEN"]).encode()).decode()
    return subprocess.run(["git", "-c", "http.https://github.com/.extraheader=AUTHORIZATION: basic " + tok] + list(args),
                          cwd=ROOT, capture_output=True, text=True)


def notify(text, key="status", urgent=False):
    """Push Claude's message (or a status notice) through push.py: honours the phone's on/off switch, importance
    and quiet hours for `key` (status notices use the default importance and can't be switched off)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import push
    try:
        cfg = json.load(open(os.path.join(PLAIN, "interests.json")))
    except Exception:
        cfg = {}
    if urgent:  # good wingfoil finds: loud, and straight through quiet hours (the owner's choice)
        return push.send(cfg, key, "Radar · good find", text[:1000], "surfer", click=None, urgent=True)
    return push.send(cfg, key, "Radar", text[:1000], "satellite", click=None)


def finish(name):
    try:
        res = result()
        t = (tasks().get(name) if os.path.exists(os.path.join(PLAIN, "tasks.json")) else None) or BUILTIN.get(name, {})
        ran = os.path.exists(os.path.join(TMP, "out.json"))
        if ran:
            run_facts()
            if name == "concerts":
                say("music: " + music_facts())
            if os.path.exists(os.path.join(TMP, "billed")):
                try:
                    cost = float(json.load(open(os.path.join(TMP, "out.json"))).get("total_cost_usd"))
                except Exception:
                    cost = float(os.environ.get("CAP") or 0.1)  # unknown: count the whole cap
                record(cost, name)
        cost_now = None
        if ran:
            try:
                cost_now = float(json.load(open(os.path.join(TMP, "out.json"))).get("total_cost_usd"))
            except Exception:
                cost_now = None
        if not ran:
            say("Claude didn't run"); return
        if res is None and stopped_at_cap():
            res = ""  # stopped at its spending cap: keep what it saved so far (still validated below)
            say("stopped at the cost cap: saving what it finished")
        if res is None:
            say("Claude didn't finish: nothing saved, notes stay open")
            set_status(name, "failed", cost_now, 0)  # quality() pushes when the key is refused or it keeps failing
            save_spend()
            sys.exit(1)
        # validate what Claude left, then encrypt (only changed files are rewritten)
        for f in glob.glob(os.path.join(PLAIN, "*.json")):
            try:
                json.load(open(f))
            except Exception:
                say("a data file isn't valid JSON: nothing saved, notes stay open")
                set_status(name, "failed", cost_now)
                save_spend()
                notify("Radar's %s task left broken data, so nothing was saved; it tries again next time." % name)
                sys.exit(1)
        # Claude may only change the data: its instructions (tasks.json) are never re-encrypted from what it
        # left, and only the known data files are committed; anything else it touched is thrown away.
        os.remove(os.path.join(PLAIN, "tasks.json"))
        if name == "homes":
            res = homes_finish()
            b = os.path.join(PLAIN, "homes_before.json")
            if os.path.exists(b):
                os.remove(b)
        stamp()
        res = filter_push(res)  # drop what was pushed or seen before; saved in interests before the lock
        set_status(name, "ok", cost_now, added_count())
        worth = worth_pushing(name, res, PUSH.get(name, name))  # before the commit, so the push hash is saved
        vault("lock")
        files = ["radar/data/%s.enc.json" % n for n in DATA] + [f for f in ("radar/spend.json", "radar/status.json")
                                                                   if os.path.exists(os.path.join(ROOT, f))]
        subprocess.run(["git", "add", "--"] + files, cwd=ROOT, check=True)
        changed = subprocess.run(["git", "diff", "--cached", "--quiet", "--"] + files, cwd=ROOT).returncode != 0
        if changed:
            subprocess.run(["git", "-c", "user.name=Radar", "-c", "user.email=radar@users.noreply.github.com",
                            "commit", "-q", "-m", "Radar %s %s" % (name, subprocess.run(["date", "+%F"], capture_output=True, text=True).stdout.strip())],
                           cwd=ROOT, check=True)
            subprocess.run(["git", "reset", "-q", "--hard", "HEAD"], cwd=ROOT, check=True)
            subprocess.run(["git", "clean", "-fdq"], cwd=ROOT, check=True)
            ok = False
            for _ in range(3):
                if git("pull", "-q", "--rebase", "origin", "main").returncode == 0 and git("push", "-q", "origin", "HEAD:main").returncode == 0:
                    ok = True; break
            if not ok:
                say("couldn't push the update: notes stay open")
                notify("Radar's %s task couldn't save its update; it tries again next time." % name)
                sys.exit(1)
        closed = 0
        for num in open(os.path.join(TMP, "notes.txt")).read().split():
            gh("POST", "/issues/%s/comments" % num, {"body": "Done."})
            gh("PATCH", "/issues/%s" % num, {"state": "closed", "state_reason": "completed"})
            closed += 1
        quiet = res in (t.get("quiet") or []) or settings().get("notify", {}).get(PUSH.get(name, name)) is False \
            or not worth
        sent = False if quiet else notify(res, PUSH.get(name, name), urgent=name == "wing")
        say("saved: %s; notes closed: %d; notification: %s" % ("yes" if changed else "no changes", closed, "sent" if sent else "none"))
    finally:
        shutil.rmtree(PLAIN, ignore_errors=True)


APPLY_LABELS = ["radar-settings", "radar-track", "radar-backup"]


def _name(x):
    return (x if isinstance(x, str) else (x.get("name") or x.get("artist") or "") if isinstance(x, dict) else "").strip()


def apply_artists(it, ch):
    """Follow or unfollow artists from the phone: {add: [names], remove: [names], alerts: {name: bool}}.
    interests.artists keeps its own shape (names or {name, ...}); concert alerts use concertAlerts.artists."""
    arts = it.get("artists") if isinstance(it.get("artists"), list) else []
    ca = it.get("concertAlerts") if isinstance(it.get("concertAlerts"), dict) else {}
    alerts = ca.get("artists") if isinstance(ca.get("artists"), list) else []
    low = lambda xs: {_name(x).lower() for x in xs}
    for n in [str(x).strip()[:80] for x in (ch.get("remove") or [])[:50] if str(x).strip()]:
        arts = [x for x in arts if _name(x).lower() != n.lower()]
        alerts = [x for x in alerts if _name(x).lower() != n.lower()]
    for n in [str(x).strip()[:80] for x in (ch.get("add") or [])[:50] if str(x).strip()]:
        if n.lower() not in low(arts):
            arts.append({"name": n} if arts and isinstance(arts[0], dict) else n)
        if n.lower() not in low(alerts):
            alerts.append({"name": n} if alerts and isinstance(alerts[0], dict) else n)
    for n, on in list((ch.get("alerts") or {}).items())[:50]:
        n = str(n).strip()[:80]
        if on and n.lower() not in low(alerts):
            alerts.append({"name": n} if alerts and isinstance(alerts[0], dict) else n)
        if not on:
            alerts = [x for x in alerts if _name(x).lower() != n.lower()]
    it["artists"] = arts
    ca["artists"] = alerts
    it["concertAlerts"] = ca


BACKUP_KEYS = ("radar-saved", "radar-reactions", "radar-hidden", "radar-do", "radar-do-view", "radar-gear-hidden", "radar-work",
               "radar-settings", "radar-watch", "radar-go-seen", "radar-work-seen", "radar-places", "radar-wanted-edits",
               "radar-wind-place", "radar-follow", "radar-bucket-edits", "radar-bucket-sent", "radar-companies",
               "radar-scout-hidden", "radar-ad-votes", "radar-welcomed")


def save_backup(j):
    """{v, at, gz: base64 gzip of {key: json string}} or {v, at, data}: keep only known keys whose values are JSON,
    and write radar/.plain/backup.json, which `vault lock` encrypts as data/backup.enc.json."""
    import gzip
    data = j.get("data")
    if j.get("gz"):
        try:
            data = json.loads(gzip.decompress(base64.b64decode(j["gz"])).decode("utf-8"))
        except Exception:
            return
    if not isinstance(data, dict):
        return
    keep = {}
    for k, v in data.items():
        if k in BACKUP_KEYS and isinstance(v, str) and len(v) < 400000:
            try:
                json.loads(v)
                keep[k] = v
            except Exception:
                pass
    if keep:
        at = str(j.get("at") or "")[:20] or datetime.datetime.utcnow().isoformat()[:19] + "Z"
        json.dump({"v": 1, "at": at, "data": keep}, open(os.path.join(PLAIN, "backup.json"), "w"))
        return at


def apply_ad_feedback(it, items):
    """Ratings of shown ads: [{search, id, t, p, site, v: up|down|clear, r: [reasons]}]. Kept per search in
    interests.adFeedback {search: [{id, t, p, site, v, r, at}]}, the latest 40, newest last; `clear` takes one back."""
    fb = it.get("adFeedback") if isinstance(it.get("adFeedback"), dict) else {}
    ok_r = {"price", "far", "size", "model", "condition", "seller", "near"}
    for x in items[:60]:
        if not isinstance(x, dict):
            continue
        s, i, v = str(x.get("search") or "wingfoil")[:40], str(x.get("id") or "")[:80], x.get("v")
        if not i or v not in ("up", "down", "clear"):
            continue
        lst = [e for e in (fb.get(s) or []) if isinstance(e, dict) and e.get("id") != i]
        if v != "clear":
            e = {"id": i, "t": str(x.get("t") or "")[:120], "v": v, "r": [r for r in (x.get("r") or []) if r in ok_r][:6],
                 "at": datetime.date.today().isoformat()}
            if isinstance(x.get("p"), (int, float)):
                e["p"] = x["p"]
            if x.get("site"):
                e["site"] = str(x["site"])[:20]
            lst.append(e)
        fb[s] = lst[-40:]
    it["adFeedback"] = {k: v for k, v in fb.items() if v}


def apply_companies(it, ch):
    """Companies tracked in Work: {add: [{name, bell, url?, look_for?}], remove: [names], bell: {name: bool},
    edit: {oldName: {name, url, look_for}}}. interests.companies = [{name, bell, careers?, look_for?, added}]; the work
    task fills in `careers` when it finds the page. An edit with an empty url clears `careers` so the task finds it."""
    cos = [c for c in (it.get("companies") or []) if isinstance(c, dict) and c.get("name")]
    find = lambda n: next((c for c in cos if c["name"].lower() == n.lower()), None)
    for n in [str(x).strip()[:80] for x in (ch.get("remove") or [])[:50] if str(x).strip()]:
        cos = [c for c in cos if c["name"].lower() != n.lower()]
    for a in (ch.get("add") or [])[:50]:
        n = str((a or {}).get("name") or "").strip()[:80] if isinstance(a, dict) else ""
        if not n:
            continue
        c = find(n)
        if not c:
            c = {"name": n, "added": datetime.date.today().isoformat()}
            cos.append(c)
        c["bell"] = bool(a.get("bell", True))
        u = str(a.get("url") or "")[:300]
        if re.match(r"^https?://", u):
            c["careers"] = u
        if str(a.get("look_for") or "").strip():
            c["look_for"] = str(a["look_for"]).strip()[:400]
    for old, e in list((ch.get("edit") or {}).items())[:50]:
        c = find(str(old).strip()[:80])
        if not c or not isinstance(e, dict):
            continue
        n = str(e.get("name") or "").strip()[:80]
        if n and not (n.lower() != c["name"].lower() and find(n)):
            c["name"] = n
        u = str(e.get("url") or "")[:300]
        if re.match(r"^https?://", u):
            c["careers"] = u
        elif "url" in e:
            c.pop("careers", None)
        lf = str(e.get("look_for") or "").strip()[:400]
        if lf:
            c["look_for"] = lf
        elif "look_for" in e:
            c.pop("look_for", None)
    for n, on in list((ch.get("bell") or {}).items())[:50]:
        c = find(str(n).strip()[:80])
        if c:
            c["bell"] = bool(on)
    it["companies"] = cos


def apply():
    """Apply the phone's Settings and Work tracker notes without Claude: they are plain JSON, so a script can
    merge them into the encrypted interests (settings, tracked) and add the cost of instant research to the
    spend ledger. Runs at the start of every task run, and right away when such a note arrives."""
    notes = []
    for label in APPLY_LABELS:
        for i in gh("GET", "/issues?state=open&per_page=50&labels=" + label):
            if "pull_request" not in i:
                notes.append((i["number"], label, i.get("body") or ""))
    if not notes:
        return
    notes.sort()
    vault("unlock")
    try:
        f = os.path.join(PLAIN, "interests.json")
        it = json.load(open(f))
        spend = 0.0
        done = []
        dead_urls, dead_ids = set(), set()
        for num, label, body in notes:
            text = vault("open", "-", stdin=body)
            j = None
            try:
                j = json.loads(text[text.index("{"):]) if "{" in text else None
            except Exception:
                j = None
            done.append(num)
            if not isinstance(j, dict):
                continue
            if label == "radar-backup":  # Settings › Backup: the phone's saves, kept encrypted as data/backup.enc.json
                at = save_backup(j)
                if at:
                    it["backupAt"] = at  # tells the app a backup exists (and when) without fetching it
                continue
            if label == "radar-settings":
                cur = it.get("settings") if isinstance(it.get("settings"), dict) else {}
                for k in ("notify", "tasks"):
                    if isinstance(j.get(k), dict):
                        cur[k] = {str(a)[:20]: bool(b) for a, b in list(j[k].items())[:20]}
                try:
                    b = float(j.get("budget"))
                    if 1 <= b <= 100:
                        cur["budget"] = round(b, 2)
                except Exception:
                    pass
                hs = j.get("house")
                if isinstance(hs, dict):  # You › Watching › houses: fixed choices only
                    cur["house"] = {
                        "areas": [x for x in (hs.get("areas") or []) if x in ("coast", "wassenaar", "westland", "delft", "leiden")],
                        "price": hs.get("price") if hs.get("price") in ("500", "750", "1000", "1000+") else "",
                        "rooms": hs.get("rooms") if hs.get("rooms") in (3, 4, 5) else None,
                        "outdoor": hs.get("outdoor") if hs.get("outdoor") in ("garden", "any") else "any",
                        "type": hs.get("type") if hs.get("type") in ("house", "any") else "any",
                    }
                    if not cur["house"]["areas"]:
                        cur.pop("house")
                al = j.get("alerts")
                if isinstance(al, dict):  # Settings › notification options: fixed choices only (see push.py)
                    q = al.get("quiet") if isinstance(al.get("quiet"), dict) else {}
                    hr = lambda v, d: v if isinstance(v, int) and 0 <= v <= 23 else d
                    ws = al.get("wind") if isinstance(al.get("wind"), dict) else {}
                    cur["alerts"] = {
                        "quiet": {"on": bool(q.get("on")), "from": hr(q.get("from"), 22), "to": hr(q.get("to"), 7)},
                        "level": {str(k)[:20]: v for k, v in list((al.get("level") or {}).items())[:20] if v in ("loud", "normal", "silent")},
                        "remind": al.get("remind") if al.get("remind") in ("3-1", "7-2", "1", "7-3-1") else "3-1",
                        "wind": {"sports": [str(x)[:20] for x in (ws.get("sports") or [])[:6]],
                                 "minHours": ws.get("minHours") if ws.get("minHours") in (1, 2, 3, 4, 5, 6) else None,
                                 "days": ws.get("days") if ws.get("days") in (1, 2, 3) else 3},
                    }
                w = j.get("work")
                if isinstance(w, dict):  # Work › Your work search: fixed choices only
                    pick = lambda v, ok: v if v in ok else ""
                    cur["work"] = {
                        "order": pick(w.get("order"), ("date", "freelance", "job", "call", "event")) or "date",
                        "volume": pick(w.get("volume"), ("few", "mix", "wide")),
                        "freelance": pick(w.get("freelance"), ("month", "1-2", "3-5")),
                        "formats": [x for x in (w.get("formats") or []) if x in ("remote", "hybrid", "onsite", "abroad")],
                        "levels": [x for x in (w.get("levels") or []) if x in ("mid", "senior", "director")],
                    }
                    e = w.get("startups") if isinstance(w.get("startups"), dict) else {}
                    cur["work"]["startups"] = {
                        "on": bool(e.get("on")),
                        "roles": [x for x in (e.get("roles") or []) if x in ("mentor", "programme", "jury", "coach")],
                        "orgs": [x for x in (e.get("orgs") or []) if x in ("accelerators", "funds", "public", "corporate")],
                        "places": [x for x in (e.get("places") or []) if x in ("nl", "eu", "jpeu", "online")],
                        "xb": [x for x in (e.get("xb") or []) if x in ("entry", "agencies", "jpcorp", "tenders")],
                    }
                it["settings"] = cur
            else:
                if isinstance(j.get("work"), dict):
                    keep = {}
                    for k, v in list(j["work"].items())[:200]:
                        if isinstance(v, dict) and v.get("state") in ("interested", "applied", "skip"):
                            keep[str(k)[:80]] = {x: str(v.get(x) or "")[:300] for x in ("state", "title", "deadline", "url", "org", "at")}
                    it["tracked"] = keep
                if isinstance(j.get("bucket"), dict) and isinstance(it.get("bucketlist"), list):
                    for bid, ch in list(j["bucket"].items())[:50]:
                        if not isinstance(ch, dict):
                            continue
                        for w in it["bucketlist"]:
                            if isinstance(w, dict) and str(w.get("id")) == str(bid):
                                if ch.get("remove"):
                                    w["_remove"] = True
                                for k in ("title", "good_time", "where"):
                                    if isinstance(ch.get(k), str) and ch[k].strip():
                                        w[k] = ch[k].strip()[:400]
                    it["bucketlist"] = [w for w in it["bucketlist"] if not (isinstance(w, dict) and w.get("_remove"))]
                if isinstance(j.get("watch"), dict):
                    keep = {}
                    for k, v in list(j["watch"].items())[:50]:
                        if isinstance(v, dict) and str(v.get("url", "")).startswith("http"):
                            keep[str(k)[:80]] = {x: v.get(x) for x in ("url", "title", "price", "search", "t")}
                    it["watch"] = keep
                if isinstance(j.get("homeSpots"), dict) and isinstance(it.get("wind"), dict) and isinstance(it["wind"].get("spots"), list):
                    hs = j["homeSpots"]
                    rm = {str(x) for x in (hs.get("removed") or [])[:50]}
                    order = [str(x) for x in (hs.get("order") or [])[:50]]
                    sp = [x for x in it["wind"]["spots"] if isinstance(x, dict) and str(x.get("id")) not in rm]
                    if sp:  # never leave the alert without spots
                        sp.sort(key=lambda x: order.index(str(x.get("id"))) if str(x.get("id")) in order else 1000 + it["wind"]["spots"].index(x))
                        it["wind"]["spots"] = sp
                if isinstance(j.get("wanted"), dict) and isinstance(it.get("wanted"), list):
                    for wid, ch in list(j["wanted"].items())[:30]:
                        if not isinstance(ch, dict):
                            continue
                        for w in it["wanted"]:
                            if isinstance(w, dict) and str(w.get("id")) == str(wid):
                                if ch.get("remove"):
                                    w["_remove"] = True
                                for k in ("title", "look_for", "fit", "budget", "where"):
                                    if isinstance(ch.get(k), str) and ch[k].strip():
                                        w[k] = ch[k].strip()[:500]
                                if ch.get("look_for") or ch.get("title"):
                                    w.pop("queries", None)  # the finds task builds new queries from the new description
                    it["wanted"] = [w for w in it["wanted"] if not (isinstance(w, dict) and w.get("_remove"))]
                if isinstance(j.get("artists"), dict):
                    apply_artists(it, j["artists"])
                if isinstance(j.get("companies"), dict):
                    apply_companies(it, j["companies"])
                if isinstance(j.get("adFeedback"), list):
                    apply_ad_feedback(it, j["adFeedback"])
                if isinstance(j.get("music"), list):  # You › Gigs for you: follow 2, like 1, not for me -1
                    fb = it.get("musicFeedback") if isinstance(it.get("musicFeedback"), list) else []
                    for x in j["music"][:60]:
                        if isinstance(x, dict) and x.get("id") and x.get("v") in (-1, 0, 1, 2):
                            fb = [y for y in fb if y.get("id") != str(x["id"])[:90]]
                            if x["v"]:
                                fb.append({"id": str(x["id"])[:90], "name": str(x.get("name") or "")[:80], "v": x["v"], "at": datetime.date.today().isoformat()})
                    it["musicFeedback"] = fb[-120:]
                if isinstance(j.get("dead"), list):  # "Link doesn't work" in the details sheet
                    for d in j["dead"][:50]:
                        if isinstance(d, dict):
                            if str(d.get("url") or "").startswith("http"):
                                dead_urls.add(str(d["url"])[:500])
                            if d.get("id"):
                                dead_ids.add(str(d["id"])[:90])
                if isinstance(j.get("seen"), list):  # things the owner has seen or opened in the app
                    rv = it.get("reviewed") if isinstance(it.get("reviewed"), dict) else {}
                    day = datetime.date.today().isoformat()
                    for k in j["seen"][:500]:
                        k = str(k)[:90].split(":", 1)[-1]
                        if k:
                            rv[k] = day
                    cut = (datetime.date.today() - datetime.timedelta(days=90)).isoformat()
                    it["reviewed"] = dict(sorted(((k, v) for k, v in rv.items() if v >= cut), key=lambda kv: kv[1])[-1500:])
                try:
                    c = float(j.get("spend") or 0)
                    if 0 < c < 2:
                        spend += c
                except Exception:
                    pass
        json.dump(it, open(f, "w"), indent=1, ensure_ascii=False)
        if dead_urls or dead_ids:
            it, feed, things, gear = plain_data()
            say("reported links: %d removed" % drop_dead(it, feed, things, gear, urls=dead_urls, ids=dead_ids))
            save_plain(it, feed, things, gear)
        os.remove(os.path.join(PLAIN, "tasks.json"))
        vault("lock")
        if spend:
            record(spend, "app")  # Claude calls made from the phone (Ask, brainstorm)
        files = ["radar/data/%s.enc.json" % n for n in DATA] + (["radar/spend.json"] if os.path.exists(SPEND) else []) + \
            (["radar/data/backup.enc.json"] if os.path.exists(os.path.join(ROOT, "radar", "data", "backup.enc.json")) else [])
        subprocess.run(["git", "add", "--"] + files, cwd=ROOT, check=True)
        if subprocess.run(["git", "diff", "--cached", "--quiet", "--"] + files, cwd=ROOT).returncode != 0:
            subprocess.run(["git", "-c", "user.name=Radar", "-c", "user.email=radar@users.noreply.github.com",
                            "commit", "-q", "-m", "Radar settings"], cwd=ROOT, check=True)
            ok = False
            for _ in range(3):
                if git("pull", "-q", "--rebase", "origin", "main").returncode == 0 and git("push", "-q", "origin", "HEAD:main").returncode == 0:
                    ok = True; break
            if not ok:
                say("couldn't save settings: notes stay open"); return
        for num in done:
            gh("POST", "/issues/%s/comments" % num, {"body": "Done."})
            gh("PATCH", "/issues/%s" % num, {"state": "closed", "state_reason": "completed"})
        say("applied %d settings or tracker note(s)" % len(done))
    finally:
        shutil.rmtree(PLAIN, ignore_errors=True)


# --- One follow-up (13 Dec): Haiku sometimes ends a run "successfully" with money left and the task's minimum unmet
# (the music run searched, read, and saved nothing twice). Then the same session is resumed once with a short,
# concrete reminder, within what's left of the run's cap. Counts only; runs on the plain files before they're sealed.
FOLLOWUP_MIN = 0.04  # the owner's choice (14 Dec): resuming re-reads the whole session, so it needs real room


def missing(name):
    """A reminder for what the run still owes, or "" when it's done."""
    if name == "roots":
        return roots_missing()
    if name == "homes":
        return homes_missing()
    if name not in ("concerts", "watch"):
        return ""
    try:
        it = json.load(open(os.path.join(PLAIN, "interests.json")))
    except Exception:
        return ""
    today = datetime.date.today().isoformat()
    if name == "watch":  # 14 Dec: the bonus scan stopped before saving, weeks in a row
        return watch_missing(it, today)
    if str(((it.get("suggestions") or {}).get("music") or {}).get("at", ""))[:10] == today:
        return ""
    return ("You stopped before the gig scan was saved: interests.suggestions.music.at isn't today (%s). Do the "
            "\"Gigs for you\" step now (only good fits; none is fine), save it to radar/.plain/interests.json with "
            "at = today (valid JSON), then finish with the same kind of final message as before." % today)


def roots_missing():
    """The Roots search runs once a week, so a run that saved almost nothing costs a whole week: resume it once."""
    today = datetime.date.today().isoformat()
    try:
        items = json.load(open(os.path.join(PLAIN, "feed.json"))).get("items") or []
    except Exception:
        return ""
    n = sum(1 for x in items if isinstance(x, dict) and str(x.get("id", "")).startswith(("roots-", "course-")) and str(x.get("found", ""))[:10] == today)
    if n >= 3:
        return ""
    return ("You stopped with %d new find(s) saved in radar/.plain/feed.json (found = %s); this search runs only once a week. "
            "Save what you already opened and found as items now, in the roots format, then add more from the pages listed "
            "in step 2 until there are at least 6 (valid JSON), and finish with the same kind of final message as before." % (n, today))


def homes_missing():
    """Holiday homes run once a week too: resume once when the check wasn't recorded and hardly anything was added."""
    today = datetime.date.today().isoformat()
    try:
        done = str((json.load(open(os.path.join(PLAIN, "interests.json"))).get("homes") or {}).get("checked") or "")[:10] == today
        items = json.load(open(os.path.join(PLAIN, "feed.json"))).get("items") or []
        had = {b.get("id") for b in json.load(open(os.path.join(PLAIN, "homes_before.json")))}
    except Exception:
        return ""
    n = sum(1 for x in items if isinstance(x, dict) and x.get("kind") == "home" and x.get("id") not in had)
    if done or n >= 3:
        return ""
    return ("You stopped with %d new home(s) saved in radar/.plain/feed.json and interests.homes.checked isn't today (%s). Save "
            "the homes you already read as items now, in the home format (facts only), open the pages of this run you haven't "
            "read yet, set interests.homes.checked = today (valid JSON), then finish with exactly \"Done.\"" % (n, today))


def watch_missing(it, today):
    W = it.get("watching") if isinstance(it.get("watching"), dict) else {}
    want = None
    try:  # "Check now" asked for one monitor
        for n in json.load(open(os.path.join(PLAIN, "notes.json"))) or []:
            m = re.search(r'"check"\s*:\s*"(\w+)"', json.dumps(n).replace('\\"', '"'))
            if m:
                want = m.group(1)
    except Exception:
        pass
    if not want:
        last = str((W.get("bonuses") or {}).get("checked") or "")[:10]
        try:
            due = not last or (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(last)).days >= 7
        except ValueError:
            due = True
        want = "bonuses" if due else None
    if not want or str((W.get(want) or {}).get("checked") or "")[:10] == today:
        return ""
    return ("You stopped before the %s monitor was saved: interests.watching.%s.checked isn't today (%s). Check it now "
            "as the watch instructions say (current offers or changes, each with the page you opened), save it to "
            "radar/.plain/interests.json with checked = today (valid JSON), then finish with the same kind of final "
            "message as before." % (want, want, today))


def followup(name):
    out_f = os.path.join(TMP, "out.json")
    try:
        first = json.load(open(out_f))
    except Exception:
        return
    sid, cost = first.get("session_id"), float(first.get("total_cost_usd") or 0)
    msg = missing(name)
    cap = float(os.environ.get("CAP") or 0)
    left = round(cap - cost, 3) if cap else None
    if not sid or not msg or first.get("is_error") or first.get("subtype") != "success" or (left is not None and left < FOLLOWUP_MIN):
        return
    say("follow-up: the run's minimum isn't met; resuming once" + (" within $%.2f" % left if left is not None else ""))
    cmd = ["claude", "-p", "--resume", sid, "--model", os.environ.get("MODEL") or CHEAP, "--output-format", "json",
           "--dangerously-skip-permissions"]
    if left is not None:
        cmd += ["--max-budget-usd", "%.2f" % left]
    if os.environ.get("NOSEARCH") == "true":
        cmd += ["--disallowedTools", "WebSearch"]
    r = subprocess.run(cmd, input=msg, capture_output=True, text=True, cwd=ROOT)
    try:
        second = json.loads(r.stdout)
    except Exception:
        say("follow-up: no output (exit %d)" % r.returncode)
        return
    second["total_cost_usd"] = round(cost + float(second.get("total_cost_usd") or 0), 4)
    second["num_turns"] = int(first.get("num_turns") or 0) + int(second.get("num_turns") or 0)
    json.dump(second, open(out_f, "w"))
    say("follow-up: done; still missing: %s" % ("nothing" if not missing(name) else "yes"))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "followup":  # inside the Claude step: plain files are already open
        followup(sys.argv[2]); sys.exit(0)
    if not (len(sys.argv) == 3 and sys.argv[1] in ("prepare", "finish")) and sys.argv[1:] not in (["apply"], ["links"]):
        print(__doc__); sys.exit(2)  # (followup is handled above)
    if not (os.environ.get("PK") or os.environ.get("RADAR_KEY")):
        say("no passphrase: add the PK secret"); sys.exit(1)
    if sys.argv[1] == "apply":
        apply()
    elif sys.argv[1] == "links":
        links()
    else:
        (prepare if sys.argv[1] == "prepare" else finish)(sys.argv[2])
