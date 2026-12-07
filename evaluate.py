"""Run the experiment: every prompt variant x every scenario (x N runs).

Examples:
  python evaluate.py --agent baseline                 # rule-based sanity check, no API needed
  python evaluate.py                                  # all 4 prompt variants, 1 run each
  python evaluate.py --variants zero_shot refined --runs 3 --delay 5

Results go to results/<timestamp>/: results.csv, traces.jsonl and summary.md
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import time
from datetime import datetime
from pathlib import Path

from netdoctor.agent import make_client, run_agent
from netdoctor.baseline import run_baseline
from netdoctor.metrics import score
from netdoctor.prompts import VARIANTS
from netdoctor.simulator import NetState, Simulator
from netdoctor.tools import SimulatedBackend

ROOT = Path(__file__).parent


def load_scenarios(ids=None, sets=None):
    data = json.loads((ROOT / "scenarios.json").read_text(encoding="utf-8"))
    data = [s for s in data if not sets or s.get("set", "basic") in sets]
    return [s for s in data if not ids or s["id"] in ids or s["id"].split("_")[0] in ids]


def is_daily_quota(err: str) -> bool:
    e = err.lower()
    return "429" in e and ("per day" in e or "perday" in e)


def summarize(rows, variants):
    lines = ["Failed runs (API errors) are left out of accuracy and averages.",
             "Evidence: misattributed = real value credited to the wrong tool; "
             "fabricated = value that appears in no tool output.", "",
             "| Variant | Accuracy | Avg. tool calls | Misattributed evidence | Fabricated evidence | Failed runs |",
             "|---|---|---|---|---|---|"]
    for v in variants:
        allr = [x for x in rows if x["variant"] == v]
        r = [x for x in allr if not x["error"]]
        fails = len(allr) - len(r)
        if not r:
            lines.append(f"| {v} | - | - | - | - | {fails} |")
            continue
        acc = sum(x["correct"] for x in r) / len(r)
        calls = sum(x["n_tool_calls"] for x in r) / len(r)
        ev = sum(x["evidence_items"] for x in r)
        mis = sum(x.get("misattributed_evidence", 0) for x in r)
        fab = sum(x.get("fabricated_evidence", 0) for x in r)
        lines.append(f"| {v} | {acc:.0%} ({sum(x['correct'] for x in r)}/{len(r)}) | {calls:.1f} | "
                     f"{(mis / ev if ev else 0):.0%} ({mis}/{ev}) | {(fab / ev if ev else 0):.0%} ({fab}/{ev}) | {fails} |")
    lines += ["", "## Per scenario (correct runs / total runs)", ""]
    scen = sorted({x["scenario"] for x in rows})
    lines.append("| Scenario | " + " | ".join(variants) + " |")
    lines.append("|---" * (len(variants) + 1) + "|")
    for s in scen:
        cells = []
        for v in variants:
            r = [x for x in rows if x["variant"] == v and x["scenario"] == s and not x["error"]]
            if not r:
                cells.append("-")
                continue
            wrong = sorted({x["predicted"] for x in r if not x["correct"]})
            cells.append(f"{sum(x['correct'] for x in r)}/{len(r)}" + (f" ({', '.join(wrong)})" if wrong else ""))
        lines.append(f"| {s} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["llm", "baseline"], default="llm")
    ap.add_argument("--variants", nargs="*", default=list(VARIANTS))
    ap.add_argument("--scenarios", nargs="*", help="e.g. S01 H03 (default: all in the chosen sets)")
    ap.add_argument("--set", nargs="*", default=["basic"], dest="sets",
                    help="scenario sets to run: basic, hard (default: basic)")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL"))
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--delay", type=float, default=0, help="seconds to wait between runs (free API tiers)")
    ap.add_argument("--resume", help="results folder of an unfinished experiment to continue")
    a = ap.parse_args()

    variants = ["baseline"] if a.agent == "baseline" else a.variants
    if a.agent == "llm":
        if not a.model:
            raise SystemExit("Set LLM_MODEL (or pass --model). See README.md.")
        client = make_client()
    scenarios = load_scenarios(a.scenarios, a.sets)

    fields = ["variant", "scenario", "run", "truth", "predicted", "correct", "steps", "n_tool_calls",
              "evidence_items", "unsupported_evidence", "misattributed_evidence", "fabricated_evidence", "confidence", "error", "seconds"]
    rows = []
    if a.resume:
        out_dir = Path(a.resume)
        with open(out_dir / "results.csv", encoding="utf-8") as f:
            for x in csv.DictReader(f):
                for k in ("run", "correct", "steps", "n_tool_calls", "evidence_items", "unsupported_evidence",
                          "misattributed_evidence", "fabricated_evidence"):
                    x[k] = int(x.get(k) or 0)
                x["seconds"] = float(x["seconds"])
                if not x["error"]:          # failed runs are tried again
                    rows.append(x)
        print(f"Resuming {out_dir}: {len(rows)} finished runs kept, they will be skipped.")
    else:
        out_dir = ROOT / "results" / datetime.now().strftime("%Y%m%d-%H%M%S")
        out_dir.mkdir(parents=True, exist_ok=True)
    done = {(x["variant"], x["scenario"], x["run"]) for x in rows}

    def save():
        with open(out_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    stop = False
    with open(out_dir / "traces.jsonl", "a", encoding="utf-8") as traces:
        for v in variants:
            for sc in scenarios:
                for run in range(1, a.runs + 1):
                    if stop or (v, sc["id"], run) in done:
                        continue
                    backend = SimulatedBackend(Simulator(NetState.from_dict(sc["state"]), seed=f"{sc['id']}-{run}"))
                    t0 = time.time()
                    try:
                        if v == "baseline":
                            res = run_baseline(sc["complaint"], backend)
                        else:
                            res = run_agent(client, a.model, VARIANTS[v], sc["complaint"], backend,
                                            temperature=a.temperature)
                    except Exception as e:
                        res = {"diagnosis": None, "steps": 0, "tool_calls": [], "error": f"{type(e).__name__}: {e}"}
                    row = {"variant": v, "scenario": sc["id"], "run": run, **score(res, sc["truth"]),
                           "seconds": round(time.time() - t0, 1)}
                    if row["error"] and is_daily_quota(row["error"]):
                        print("\nDaily API quota is used up. Stopping here; finished runs are saved.")
                        print(f"Continue later with:  python evaluate.py --resume \"{out_dir}\" "
                              + " ".join(f"--{k} {getattr(a, k)}" for k in ("runs",)))
                        stop = True
                        continue
                    if (row["error"] and "API error 4" in row["error"] and "API error 429" not in row["error"]
                            and not any(not x["error"] for x in rows)):
                        print(f"\nThe very first request failed with: {row['error'][:200]}")
                        print("This will not fix itself (wrong key, model name or URL). Stopping without saving this run.")
                        stop = True
                        continue
                    rows.append(row)
                    save()
                    traces.write(json.dumps({**row, "complaint": sc["complaint"], **res}, ensure_ascii=False) + "\n")
                    traces.flush()
                    mark = "OK " if row["correct"] else ("ER " if row["error"] else "XX ")
                    print(f"{mark}{v:<10} {sc['id']:<26} -> {row['predicted']:<20} "
                          f"calls={row['n_tool_calls']} misattr={row['misattributed_evidence']} "
                          f"fabricated={row['fabricated_evidence']} {row['error'][:150]}")
                    if a.delay:
                        time.sleep(a.delay)

    save()
    todo = len(variants) * len(scenarios) * a.runs - len([x for x in rows if x["variant"] in variants])
    summary = (f"# NetDoctor results ({a.model or 'baseline'}, sets={'+'.join(a.sets)}, runs={a.runs})\n\n"
               + summarize(rows, variants)
               + (f"\n\n**Not finished yet: {todo} runs left.**" if todo > 0 else ""))
    (out_dir / "summary.md").write_text(summary, encoding="utf-8")
    print("\n" + summary + f"\n\nSaved to {out_dir}")


if __name__ == "__main__":
    main()
