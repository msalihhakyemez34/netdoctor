"""Offline test of the agent loop with a scripted fake model (no API key needed)."""
import json, sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from netdoctor.agent import run_agent
from netdoctor.metrics import score
from netdoctor.simulator import NetState, Simulator
from netdoctor.tools import SimulatedBackend

def tc(i, name, args):
    return types.SimpleNamespace(id=f"c{i}", function=types.SimpleNamespace(name=name, arguments=json.dumps(args)))

class FakeClient:
    def __init__(self, script): self.script, self.seen = list(script), []
    @property
    def chat(self): return types.SimpleNamespace(completions=self)
    def create(self, **kw):
        self.seen.append(kw["messages"][:])
        calls = self.script.pop(0)
        msg = types.SimpleNamespace(content=None if calls else "thinking...", tool_calls=calls)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

script = [
    [tc(1, "ipconfig_all", {})],
    [],  # model answers with text only -> loop must nudge it
    [tc(2, "ping", {"target": "192.168.1.254"}), tc(3, "ping", {"target": "192.168.1.1"})],
    [tc(4, "ping", {"target": "8.8.8.8; del C:\\x"})],  # injection attempt -> rejected
    [tc(5, "submit_diagnosis", {"category": "WRONG_GATEWAY", "confidence": "high",
        "explanation": "x", "suggested_fix": "y", "evidence": [
            {"tool": "ping", "observation": "192.168.1.254 unreachable, 192.168.1.1 replies"},
            {"tool": "ipconfig_all", "observation": "Default Gateway 192.168.1.254"},
            {"tool": "tracert", "observation": "stops at hop 1"},          # never ran -> unsupported
            {"tool": "ping", "observation": "8.8.8.8 had 37% loss"}]})],  # invented number -> unsupported
]
sc = {s["id"]: s for s in json.load(open("scenarios.json"))}["S06_wrong_gateway"]
backend = SimulatedBackend(Simulator(NetState.from_dict(sc["state"])))
res = run_agent(FakeClient(script), "fake", "sys", sc["complaint"], backend)
s = score(res, sc["truth"])
print(s)
assert s["correct"] == 1 and s["n_tool_calls"] == 4 and s["steps"] == 5
assert res["tool_calls"][3]["output"].startswith("ERROR: Invalid host")
assert s["evidence_items"] == 4 and s["unsupported_evidence"] == 2
print("all checks passed")
