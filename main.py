"""NetDoctor - diagnose a network problem.

  python main.py                          # live: runs real commands on this Windows PC
  python main.py --scenario S06           # demo on a simulated broken network
  python main.py --variant zero_shot      # try another prompt variant
"""
from __future__ import annotations

import argparse
import json
import os
import textwrap

from netdoctor.agent import make_client, run_agent
from netdoctor.prompts import VARIANTS
from netdoctor.simulator import NetState, Simulator
from netdoctor.tools import LiveBackend, SimulatedBackend


def show(kind, *a):
    if kind == "tool":
        name, args, out = a
        arg = " ".join(str(v) for v in args.values())
        print(f"\n> {name} {arg}".rstrip())
        print(textwrap.indent(out.strip()[:1200], "    "))
    elif kind == "text" and a[0]:
        print(f"\n(agent) {a[0]}")
    elif kind == "diagnosis":
        d = a[0]
        print("\n" + "=" * 60)
        print(f"DIAGNOSIS: {d.get('category')}   (confidence: {d.get('confidence')})")
        print("=" * 60)
        print(d.get("explanation", ""))
        print("\nEvidence:")
        for e in d.get("evidence", []):
            print(f"  - [{e.get('tool')}] {e.get('observation')}")
        print("\nHow to fix it:\n" + str(d.get("suggested_fix", "")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", help="Scenario id prefix, e.g. S06 (uses the simulator)")
    ap.add_argument("--variant", default="refined", choices=list(VARIANTS))
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL"))
    a = ap.parse_args()
    if not a.model:
        raise SystemExit("Set LLM_MODEL (or pass --model). See README.md.")

    if a.scenario:
        with open(os.path.join(os.path.dirname(__file__), "scenarios.json"), encoding="utf-8") as f:
            sc = next(s for s in json.load(f) if s["id"].startswith(a.scenario))
        backend = SimulatedBackend(Simulator(NetState.from_dict(sc["state"]), seed=sc["id"]))
        complaint = sc["complaint"]
        print(f"[Simulated scenario {sc['id']}]\nUser: {complaint}")
    else:
        backend = LiveBackend()
        complaint = input("Describe your network problem: ").strip() or "My internet is not working."

    res = run_agent(make_client(), a.model, VARIANTS[a.variant], complaint, backend, on_event=show)
    if res["error"]:
        print("\n" + res["error"])


if __name__ == "__main__":
    main()
