"""Follow-up (13 Dec, 14 Dec: gig scan): a run that ends without saving the gig scan is resumed once, within what's left of its cap.
Uses a fake `claude` on PATH. Run from the repo root: python3 radar/tools/test_followup.py"""
import datetime, json, os, stat, sys, tempfile
sys.path.insert(0, "radar/tools")
import task
fk = tempfile.mkdtemp(); b = os.path.join(fk, "claude")
open(b, "w").write("""#!/bin/sh
cat > %(f)s/stdin.txt; echo "$@" > %(f)s/args.txt
python3 -c "
import json,datetime,os
p=os.environ['PLAIN_T']+'/interests.json'; it=json.load(open(p)); d=datetime.date.today().isoformat()
it['suggestions']['music']['at'] = d; json.dump(it,open(p,'w'))"
echo '{"subtype":"success","is_error":false,"total_cost_usd":0.02,"num_turns":5,"session_id":"S1"}'
""" % {"f": fk})
os.chmod(b, 0o755); os.environ["PATH"] = fk + ":" + os.environ["PATH"]
task.TMP = tempfile.mkdtemp(); task.PLAIN = tempfile.mkdtemp(); os.environ["PLAIN_T"] = task.PLAIN
os.environ.update(CAP="0.09", MODEL="claude-haiku-5-5", NOSEARCH="false")
d = datetime.date.today().isoformat()
json.dump({"suggestions": {"music": {"at": "2026-12-06", "items": []}}}, open(task.PLAIN + "/interests.json", "w"))
json.dump({"subtype": "success", "is_error": False, "total_cost_usd": 0.05, "num_turns": 13, "session_id": "S0"}, open(task.TMP + "/out.json", "w"))
assert "gig scan" in task.missing("concerts") and task.missing("daily") == ""
task.followup("concerts")
o = json.load(open(task.TMP + "/out.json")); a = open(fk + "/args.txt").read()
assert o["total_cost_usd"] == 0.07 and o["num_turns"] == 18, o
assert "--resume S0" in a and "--max-budget-usd 0.04" in a, a
assert task.missing("concerts") == ""
open(fk + "/args.txt", "w").write(""); task.followup("concerts"); assert open(fk + "/args.txt").read() == "", "no second follow-up"
print("follow-up ok")
# too little left under the cap: no follow-up (owner's choice, 14 Dec: at least $0.04)
json.dump({"suggestions": {"music": {"at": "2026-12-06"}}}, open(task.PLAIN + "/interests.json", "w"))
json.dump({"subtype": "success", "is_error": False, "total_cost_usd": 0.07, "num_turns": 9, "session_id": "S2"}, open(task.TMP + "/out.json", "w"))
task.followup("concerts"); assert open(fk + "/args.txt").read() == "", "no follow-up with $0.02 left"
print("follow-up threshold ok")
# Watching (14 Dec): the bonus scan, when due, must be saved, else one follow-up
old = (datetime.date.today() - datetime.timedelta(days=9)).isoformat()
json.dump({"watching": {"bonuses": {"checked": old}, "policy": {"checked": d}}}, open(task.PLAIN + "/interests.json", "w"))
open(task.PLAIN + "/notes.json", "w").write("[]")
assert "bonuses monitor" in task.missing("watch")
json.dump({"watching": {"bonuses": {"checked": d}}}, open(task.PLAIN + "/interests.json", "w"))
assert task.missing("watch") == ""
json.dump({"watching": {"bonuses": {"checked": (datetime.date.today() - datetime.timedelta(days=2)).isoformat()}}}, open(task.PLAIN + "/interests.json", "w"))
assert task.missing("watch") == "", "bonuses not due: nothing owed"
json.dump([{"title": "x", "body": '{"check": "houses"}'}], open(task.PLAIN + "/notes.json", "w"))
assert "houses monitor" in task.missing("watch"), "Check now: that monitor is owed"
print("watch follow-up ok")
# Roots (27 Dec): a weekly run that saved almost nothing is resumed once
rt = lambda n, day=d: json.dump({"items": [{"id": "roots-%d" % i, "kind": "roots", "found": day} for i in range(n)]}, open(task.PLAIN + "/feed.json", "w"))
rt(1); assert "1 new find" in task.missing("roots")
rt(9, old); assert "0 new find" in task.missing("roots")
rt(3); assert task.missing("roots") == ""
print("Roots follow-up ok")
