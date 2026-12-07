"""Scoring one agent run.

- correct: predicted category == ground truth.
- Evidence check (hallucination proxy). Each evidence item is one of:
    supported     - every number / IP / percentage in it appears in the output of the tool it names
    misattributed - the values are real, but they come from a different tool than the one named
                    (or the tool field is not a single valid tool name)
    fabricated    - it mentions a value that appears in NO tool output at all
  "unsupported" = misattributed + fabricated.
"""
from __future__ import annotations

import re

TOKEN_RE = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}|\d+(?:\.\d+)?\s?%|\d+\s?ms")


def _norm(tok: str) -> str:
    return tok.replace(" ", "")


def classify_evidence(diagnosis: dict | None, tool_calls: list) -> dict:
    counts = {"evidence_items": 0, "supported": 0, "misattributed": 0, "fabricated": 0}
    if not diagnosis:
        return counts
    outputs: dict[str, str] = {}
    for c in tool_calls:
        outputs[c["name"]] = outputs.get(c["name"], "") + "\n" + _norm(c["output"])
    everything = "\n".join(outputs.values())
    for ev in diagnosis.get("evidence") or []:
        counts["evidence_items"] += 1
        if not isinstance(ev, dict):
            counts["fabricated"] += 1
            continue
        tokens = [_norm(t) for t in TOKEN_RE.findall(str(ev.get("observation", "")))]
        if any(t not in everything for t in tokens):
            counts["fabricated"] += 1
            continue
        own = outputs.get(str(ev.get("tool", "")).strip())
        if own is None or any(t not in own for t in tokens):
            counts["misattributed"] += 1
        else:
            counts["supported"] += 1
    return counts


def score(result: dict, truth: str) -> dict:
    d = result.get("diagnosis")
    ev = classify_evidence(d, result.get("tool_calls", []))
    pred = (d or {}).get("category", "NONE")
    return {
        "truth": truth,
        "predicted": pred,
        "correct": int(pred == truth),
        "steps": result.get("steps", 0),
        "n_tool_calls": len(result.get("tool_calls", [])),
        "evidence_items": ev["evidence_items"],
        "unsupported_evidence": ev["misattributed"] + ev["fabricated"],
        "misattributed_evidence": ev["misattributed"],
        "fabricated_evidence": ev["fabricated"],
        "confidence": (d or {}).get("confidence", ""),
        "error": result.get("error") or "",
    }
