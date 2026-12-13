# Per-search cost ledger (13 Dec): by_task splits the month total, survives the 12-month trim. Run from the repo root.
import json, os, sys, tempfile
sys.path.insert(0, "radar/tools")
import task
tmp = tempfile.mkdtemp(); task.SPEND = os.path.join(tmp, "spend.json")
json.dump({"2026-11": 4.2, "2026-12": 1.6}, open(task.SPEND, "w"))
task.month = lambda: "2026-12"
task.record(0.05, "concerts"); task.record(0.03, "concerts"); task.record(0.02, "app")
led = json.load(open(task.SPEND))
assert abs(led["2026-12"] - 1.70) < 1e-9, led
assert led["by_task"]["2026-12"] == {"concerts": [2, 0.08], "app": [1, 0.02]}, led
assert task.budget_now()[0] == 1.70
for i in range(14): led[f"2025-{i%12+1:02d}"] = 1
json.dump(led, open(task.SPEND, "w")); task.record(0.01, "wing")
led = json.load(open(task.SPEND)); assert "by_task" in led and len([k for k in led if k != "by_task"]) == 12, led
print("cost ledger ok")
# Run diagnosis (13 Dec): only tool names, failure counts and Radar's own file names reach the public log.
h = tempfile.mkdtemp(); d = os.path.join(h, ".claude", "projects", "x"); os.makedirs(d)
L = [{"message": {"content": [{"type": "tool_use", "name": "WebSearch", "input": {"query": "secret artist"}},
                              {"type": "tool_use", "name": "Edit", "input": {"file_path": "/r/radar/.plain/interests.json"}},
                              {"type": "tool_use", "name": "Write", "input": {"file_path": "/tmp/private-name.json"}}]}},
     {"message": {"content": [{"type": "tool_result", "is_error": True, "content": "x"}]}}]
open(os.path.join(d, "s.jsonl"), "w").write("\n".join(json.dumps(x) for x in L) + "\nnot json\n")
r = task.tool_counts(h)
assert r == "Edit 1, WebSearch 1, Write 1; failed 1; wrote interests.json 1" and "secret" not in r and "private" not in r, r
print("run diagnosis ok")
