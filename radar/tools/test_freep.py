#!/usr/bin/env python3
"""Tests the free Freep pre-scan in task.py (no network: pages are made up)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import task

PAGE = """<h2>Nieuwste opdrachten</h2>
<a href="/opdracht/adviseur-duurzaamheid-en-mobiliteit">Adviseur duurzaamheid</a>
<a href="https://www.freep.nl/opdracht/inhuur-senior-adviseur-waterkwaliteit/">Waterkwaliteit</a>
<a href="/opdracht/senior-java-developer-14">Java</a>
<a href="/opdracht/planeconoom-149">Planeconoom</a>
<a href="/opdracht/planeconoom-149">Planeconoom again</a>
<h2>Recent vervulde opdrachten</h2>
<a href="/opdracht/strategisch-innovatiemanager-2">Filled</a>"""

ok = True
def check(name, cond):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    ok = ok and cond

slugs = task.freep_open(PAGE)
check("open assignments only, in order, no duplicates",
      slugs == ["adviseur-duurzaamheid-en-mobiliteit", "inhuur-senior-adviseur-waterkwaliteit", "senior-java-developer-14", "planeconoom-149"])

it = {"freepSeen": {"planeconoom-149": "2000-01-01"}}  # too old: forgotten
feed = {"items": [{"url": "https://www.freep.nl/opdracht/inhuur-senior-adviseur-waterkwaliteit"}]}
calls = []
def fetch(url):
    calls.append(url)
    if url.endswith("financieel-economisch"):
        raise OSError("blocked")
    return PAGE
new = task.freep_scan(it, feed, fetch)
urls = [n["url"] for n in new]
check("four category pages read", len(calls) == 4)
check("matches by title, skips IT and items already in the feed",
      urls == ["https://www.freep.nl/opdracht/adviseur-duurzaamheid-en-mobiliteit", "https://www.freep.nl/opdracht/planeconoom-149"])
check("title made from the slug", new[1]["title"] == "planeconoom")
check("offered slugs remembered", set(it["freepSeen"]) == {"adviseur-duurzaamheid-en-mobiliteit", "planeconoom-149"})
check("second scan finds nothing new", task.freep_scan(it, feed, fetch) == [])
check("unreadable pages don't fail", task.freep_scan({}, {}, lambda u: (_ for _ in ()).throw(OSError())) == [])
sys.exit(0 if ok else 1)
