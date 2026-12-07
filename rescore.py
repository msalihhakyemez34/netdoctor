"""Re-score an existing results folder with the current metrics (no API calls).

  python rescore.py results\\20261206-142214
"""
import csv
import json
import sys
from pathlib import Path

from evaluate import summarize
from netdoctor.metrics import score

d = Path(sys.argv[1])
rows, variants = [], []
for line in open(d / "traces.jsonl", encoding="utf-8"):
    if not line.strip():
        continue
    t = json.loads(line)
    res = {"diagnosis": t.get("diagnosis"), "steps": t.get("steps", 0),
           "tool_calls": t.get("tool_calls", []), "error": t.get("error")}
    rows.append({"variant": t["variant"], "scenario": t["scenario"], "run": t["run"],
                 **score(res, t["truth"]), "seconds": t.get("seconds", 0)})
    if t["variant"] not in variants:
        variants.append(t["variant"])
with open(d / "results.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
summary = "# NetDoctor results (re-scored)\n\n" + summarize(rows, variants)
(d / "summary.md").write_text(summary, encoding="utf-8")
print(summary)
