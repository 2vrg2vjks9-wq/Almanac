"""Unit test for the quality report and stuck alerts in task.py (no network, no real data): python3 radar/tools/test_quality.py"""
import os, sys, json, tempfile, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import task
sent = []
task.notify = lambda text, key="status", urgent=False: sent.append(text)
d = {}
task.RUN_ERROR["kind"] = "none"
task.quality(d, "courses", True, 5); task.quality(d, "courses", True, 0)
assert not sent, sent
task.quality(d, "courses", True, 0)
assert len(sent) == 1 and "found nothing new" in sent[0], sent
task.quality(d, "courses", False, 0)
assert len(sent) == 1, "only once every 3 days"
task.quality(d, "inbox", True, 0); task.quality(d, "inbox", True, 0)
assert len(sent) == 1, "inbox never alerts"
task.RUN_ERROR["kind"] = "api: Invalid API key · Fix external API key"
task.quality(d, "daily", False, 0)
assert len(sent) == 2 and "API key" in sent[1], sent
task.quality(d, "work", False, 0)
assert len(sent) == 2, "key alert once a day"
assert [r["added"] for r in d["quality"]["courses"]] == [5, 0, 0, 0] and len(json.dumps(d)) < 2000
# added_count compares ids before and after a run
tmp = tempfile.mkdtemp(); task.PLAIN = tmp; task.TMP = tmp
json.dump({"items": [{"id": "a"}]}, open(os.path.join(tmp, "feed.json"), "w"))
task.snapshot_ids()
json.dump({"items": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}, open(os.path.join(tmp, "feed.json"), "w"))
assert task.added_count() == 2
json.dump({"suggestions": {"music": {"items": [{"id": "m-a"}, {"id": "m-b"}]}}}, open(os.path.join(tmp, "interests.json"), "w"))
assert task.added_count() == 4, "music suggestions count as new"
print("quality tests ok")
