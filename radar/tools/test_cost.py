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
