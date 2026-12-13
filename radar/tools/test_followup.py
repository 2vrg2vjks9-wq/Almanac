"""Follow-up (13 Dec): a run that ends with the music minimum unmet is resumed once, within what's left of its cap.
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
it['suggestions']['music']['items'] += [{'id':'m-%%d' %% i,'found':d} for i in range(4)]; json.dump(it,open(p,'w'))"
echo '{"subtype":"success","is_error":false,"total_cost_usd":0.02,"num_turns":5,"session_id":"S1"}'
""" % {"f": fk})
os.chmod(b, 0o755); os.environ["PATH"] = fk + ":" + os.environ["PATH"]
task.TMP = tempfile.mkdtemp(); task.PLAIN = tempfile.mkdtemp(); os.environ["PLAIN_T"] = task.PLAIN
os.environ.update(CAP="0.09", MODEL="claude-haiku-5-5", NOSEARCH="false")
d = datetime.date.today().isoformat()
json.dump({"suggestions": {"music": {"items": [{"id": "m-old", "found": "2026-12-01"}, {"id": "m-x", "found": d}]}}}, open(task.PLAIN + "/interests.json", "w"))
json.dump({"subtype": "success", "is_error": False, "total_cost_usd": 0.05, "num_turns": 13, "session_id": "S0"}, open(task.TMP + "/out.json", "w"))
assert "1 of 5" in task.missing("concerts") and task.missing("daily") == ""
task.followup("concerts")
o = json.load(open(task.TMP + "/out.json")); a = open(fk + "/args.txt").read()
assert o["total_cost_usd"] == 0.07 and o["num_turns"] == 18, o
assert "--resume S0" in a and "--max-budget-usd 0.04" in a, a
assert task.missing("concerts") == ""
open(fk + "/args.txt", "w").write(""); task.followup("concerts"); assert open(fk + "/args.txt").read() == "", "no second follow-up"
print("follow-up ok")
