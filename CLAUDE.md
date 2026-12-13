# Almanac

GitHub Pages site (served from `main`) with the owner's home-screen apps: `radar/`, `polder/`, `fuerteventura/`, `nakasendo/`, `curiosity/`, `enso/`, `proxima/`, `loam/`, `commons/`, `casaviento/`, `hanasu/`, `stoa/`.

## Safety check — required for every app, every change

The owner asked for this on all current and future apps. The repo is public and the apps run on his phone.

1. **Automatic:** `tools/safety_check.py` runs as a PreToolUse hook before every Artifact publish and blocks it on secrets, scripts or requests to hosts outside its allowlist, or eval-style code. Also run it by hand before pushing any app: `python3 tools/safety_check.py <app>/*.html <app>/*.js <app>/*.json`. Adding a host to `ALLOWED_HOSTS` needs a reason in the comment.
2. **Manual review** (a script can't judge these), before publishing or pushing:
   - Every place text reaches the page as HTML (`innerHTML`, string-built markup) escapes or sanitises it, especially text from users, pasted input, shared storage (`db`), other viewers, or Claude (`sample`). Prefer `textContent`.
   - Prompts sent to Claude from a page can't be steered by other viewers into doing something harmful, and Claude's replies are treated as untrusted text.
   - No personal data (names, emails, precise locations, notification topics that act as passwords) is committed to the public repo; say what leaves the device (e.g. location sent to an API) and when.
   - Offline service workers only cache same-site files and fonts.
3. **Report it:** tell the owner what was checked and anything found, fixed or left as is.

## Look at it as the owner would — required for every app, every change

The owner asked (11 Dec) that Claude catches usability slips itself instead of waiting for him to notice them. Before
shipping, open the screenshots (light and dark, 390 px and 320 px) and walk through the change as a user:
- Every signal leads somewhere: a number, dot, "New" mark, badge or banner must point at something you can find on that
  screen (or one tap away), must count the same thing everywhere it appears, and must clear when that thing is seen.
- Nothing covers anything: floating pills, bars and toasts don't sit on buttons, headers or each other; check with a
  sheet open and with the Undo bar showing.
- Nothing is reachable only by accident: no new feature hidden behind settings, no item that can never be scrolled to.
- Labels, tags and buttons line up and don't wrap awkwardly at 320 px; text reads clearly in dark mode.
- When something new can go out of sync (counts, lists in two places, cached copies), add a test that compares them.
Fix what you find in the same change and mention it in the report.

## Apps edited directly in the repo

- Polder, Nakasendō and Fuerteventura have no artifact source: edit `<app>/index.html` directly, run the safety check, then commit and push.
- Casa Viento (`casaviento/`) is a holiday-home calculator: edit `casaviento/index.html` directly (no artifact). Spot data lives in the `D` array (price per m², AirROI rental figures, rules, flight), each with dated sources in `S`; when refreshing figures, update the source label date too. Wind, temperature, rain and swell are computed on the phone from Open-Meteo archive/marine data (2023–2025) and cached in `casa-viento-clim-v1`; settings in `casa-viento-v1`. Bump `CACHE` in `casaviento/sw.js` if the offline file list changes.
- Fuerteventura (`fuerteventura/`) was built from the Polder template. Fact ids are array positions stored in readers' kept/seen lists: append new facts at the end of `FACTS`, never insert or reorder. Its "Things to do" list (`TODO`, filtered by the area chip, "done" marks stored by array position) is append-only too. Its storage keys start with `fuerte-almanac-`; bump `CACHE` in `fuerteventura/sw.js` when it changes.

- Hanasu (`hanasu/`) is a speaking-first Japanese course (no artifact: a Claude artifact can't use the iPhone microphone). Edit `hanasu/index.html` (UI) and `hanasu/core.js` (content, FSRS-5 scheduling, planner, scripted café) directly, then run `node hanasu/tools/test.mjs` and the safety check. Design rules from the owner: no English on screen (only the long-press `data-en` hint, counted in `hints`), meaning through real photos, never emoji (from Open Images, CC BY 2.0 Flickr photos, cropped to 480 px squares in `hanasu/img/<key>.jpg`, each credited in `hanasu/img/credits.json`, which settings lists; add new ones there and to `PICS`), hearing drills in many voices, kana first and kanji later, and a wabi-sabi look (12 Dec: washi paper, sumi ink, bengara rust and moss, Shippori Mincho for Japanese, slightly uneven corners, muted photos, an ensō at the end; no bright colours). Ids are stable strings stored in `hanasu-v1` progress: never rename or reuse one; give `pitch` (H/L per mora) only when certain. The café partner is Claude via `functions/api/hanasu.js` (Haiku, signed with the proof key from Radar's passphrase; only on the Cloudflare site, which stays behind Cloudflare Access: an expired sign-in shows シナリオ · ログイン ↻ in the café and the service worker never caches a login redirect), the script otherwise. Every fixed line it speaks (`spokenLines()` in core.js) plays from bundled clips in `hanasu/snd/` (Open JTalk with the CC BY 3.0 voices Mei and Takumi, credited in credits.json), because the browser's own speech stays silent in the iPhone home-screen app; after adding or changing content run `hanasu/tools/voices.py` (its header says how; the test fails on a missing clip). Only Claude's live café replies use the browser's speech. Bump `CACHE` in `hanasu/sw.js` and add new pictures to its list when files change (clips are cached from snd/index.json automatically).

- Stoa (`stoa/`) is a personal development app with three coaches (no artifact): a trainer (full-body A/B programme, double progression, weekly cardio target, autoregulation from the morning check-in, benchmarks every 6 weeks), an orthomolecular coach kept strictly evidence-based (lab results against conservative ranges, supplement stack checked against EU/EFSA upper limits and interactions, never iron or megadoses on a hunch, food first, 30 plants a week) and a business coach (12-week plan with lead measures and execution score, FIRE maths). Logic lives in `stoa/core.js` (test: `node stoa/tools/test.mjs`), the page in `stoa/index.html`; every count on Today, the tabs and Week comes from `weekStats()`, so keep it that way. Data stays on the phone in localStorage `stoa-v1` (backup/restore in settings); health and money data are never committed. "Ask a coach" goes to `functions/api/stoa.js` (Haiku, low effort, signed with Radar's passphrase proof key, 20 questions a day, Cloudflare site only); the app shows the exact text sent under "What the coach sees". Bump `CACHE` in `stoa/sw.js` when its file list changes.

## Apps published from Claude artifacts

| App | Source | Claude artifact (always publish with this `url`) |
|---|---|---|
| Curiosity Almanac | `curiosity/app.html` | https://claude.ai/artifact/NPb3KSCWDTx3Uvf3Ueh78Y |
| Ensō | `enso/app.html` + `enso/poems.json` | https://claude.ai/artifact/9sKwQdx8Kb1V4krY24QSer (publish poems.json via `files`) |
| Proxima | `proxima/app.html` | https://claude.ai/artifact/3VdbgkQe44VAjUWEogZTau |
| Loam | `loam/app.html` | https://claude.ai/artifact/7rFuYhUQpBfZAoGohbEsKN |
| The New Commons | `commons/app.html` + `commons/` icons, manifest, sw.js | https://claude.ai/artifact/B6bq6hV2bhp8g9MS5VDKWb |

- `<app>/index.html` is generated from `<app>/app.html` by `python3 tools/build_app.py <app>`, which keeps the home-screen wrapper (icons, manifest, service worker) at the top of index.html. Don't edit index.html by hand.
- The PostToolUse hook in `.claude/settings.json` runs `tools/after_publish.sh` after every Artifact publish of an `app.html`: it rebuilds index.html, commits (plus `enso/poems.json`) and pushes to `main`.
- Curiosity fact ids are array positions, and readers' kept/read progress is stored by id: append new facts (and their `MORE` entries) at the end of the arrays, never insert or reorder.
- Ensō poem ids are stored in readers' "kept" lists: give new poems the next free id, never renumber. Only public-domain texts, or fresh translations of pre-modern originals (note: "translated for Ensō").
- Proxima invention ids are array positions stored in readers' kept/seen lists: append new inventions at the end of `ALL`, never insert or reorder. Keep the "Seeds today" notes factual.
- Loam project ids are array positions stored in readers' kept, seen (Discover) and tried lists: append new projects at the end of `ALL`, never insert or reorder. Only include projects that are running now, and keep figures rounded and sourced from the project or the press. Mark new-science, new-technology and new-law projects with `fx: true` (the ⚡ Frontier filter). Always republish Loam with `capabilities: {sample: {}}` (its Ask Claude box, which only sends that project's text and the reader's question).
- Proxima's lab (artifact only, owner only): once the owner has seen nearly everything, Claude invents 3 more per tap, after a confirm, at most 3 batches a day (`LAB_DAILY`, counted in db `labmeta/usage`), at most 9 waiting. Drafts wait in db `lab/<id>`; approved ones move to `catalogue/<id>` and show in the artifact as id `g-<id>`. db rules make everything owner-write-only and `lab`/`labmeta` owner-read-only. Always republish with `capabilities: {sample: {}, user: {}, db: {rules: [{path: "", read: "view", write: "owner"}, {path: "lab", read: "owner", write: "owner"}, {path: "labmeta", read: "owner", write: "owner"}]}}`.
- To bring approved lab inventions to the home-screen app ("sync Proxima"): read `catalogue` with ArtifactData, fact-check each entry, append it to the end of `ALL` with `gid: "<doc id>"` plus its `plain`/`wow`/`ideas` in `POP`, publish, then set `synced: true` on those docs. The page skips db entries whose gid is already in `ALL` and moves readers' kept/seen marks over.
- The New Commons (`commons/`) is modelled on the DEEL car-sharing co-ops and Co-oto: a group of friends shares a cabin, boat, chalet, surf house or van. Tabs: Home (what's free, check-out log after each stay), Book (shared calendar, no overlaps, max stay from the charter), Money (monthly advance from each member's estimated nights; settle-up on real nights used, member expenses credited), Crew (members, estimates, charter acceptance), Start (ambassador path: name, things, members, estimates, charter, six-month trial, co-op; each thing keeps the buy-or-rent "Numbers" calculator). In Claude the data is shared through `db` (collections `commons/main` doc, `things`, `members`, `bookings`, `trips`, `expenses`, `settlements`; members store the viewer's `user.id()`, never names, except people added by name). Always republish with `capabilities: {db: {}, user: {scopes: ["profile"]}}`. On GitHub Pages there is no db: everything stays in localStorage `new-commons-v2` (the v1 plans are carried over once). The default figures are examples, labelled as such. Bump `CACHE` in `commons/sw.js` if the offline file list changes.
