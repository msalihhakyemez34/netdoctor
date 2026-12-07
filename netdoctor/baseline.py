"""Rule-based troubleshooter (a fixed decision tree, like classic Windows troubleshooters).

It is used as a sanity check for the scenarios: if this tree can diagnose a scenario,
the tool outputs contain enough information to find the root cause. It is also a
reference point for the report: hand-written rules versus an LLM agent.
"""
from __future__ import annotations

import re


def _field(text, label):
    m = re.search(rf"{label}[ .]*: ([^\r\n(]*)", text)
    return m.group(1).strip() if m else ""


def _ping_ok(out):
    m = re.search(r"Lost = \d+ \((\d+)% loss\)", out)
    return bool(m) and "Reply from" in out and "unreachable" not in out and int(m.group(1)) < 100


def run_baseline(complaint, backend):
    calls = []

    def run(name, **args):
        out = backend.run(name, args)
        calls.append({"name": name, "args": args, "output": out})
        return out

    def done(cat):
        return {"diagnosis": {"category": cat, "evidence": [], "explanation": "", "suggested_fix": "",
                              "confidence": "high"}, "steps": len(calls), "tool_calls": calls, "error": None}

    w = run("wlan_interfaces")
    if "no wireless interface" in w:
        return done("ADAPTER_DISABLED")
    if re.search(r"State\s+: disconnected", w):
        return done("WIFI_DISCONNECTED")
    signal = int((re.search(r"Signal\s+: (\d+)%", w) or [0, 100])[1])

    ip = run("ipconfig_all")
    if "Autoconfiguration IPv4 Address" in ip:
        return done("DHCP_FAILURE")
    addr, mask, gw = (_field(ip, "IPv4 Address"), _field(ip, "Subnet Mask"),
                      _field(ip, "Default Gateway"))
    dns = _field(ip, "DNS Servers")
    import ipaddress
    net = ipaddress.IPv4Network(f"{addr}/{mask}", strict=False)
    if not gw or ipaddress.IPv4Address(gw) not in net:
        return done("WRONG_STATIC_IP")

    g = run("ping", target=gw)
    if not _ping_ok(g):
        if dns and dns != gw and _ping_ok(run("ping", target=dns)):
            return done("WRONG_GATEWAY")
        return done("ROUTER_UNRESPONSIVE")
    loss = int(re.search(r"\((\d+)% loss\)", g).group(1))
    if signal < 30 or loss >= 25:
        return done("WEAK_WIFI_SIGNAL")

    if not _ping_ok(run("ping", target="8.8.8.8")):
        return done("ISP_OUTAGE")
    if "Non-authoritative answer" not in run("nslookup", host="www.google.com"):
        return done("DNS_FAILURE")

    site = re.search(r"\b((?:[a-z0-9-]+\.)+[a-z]{2,})\b", complaint.lower())
    if site and "TcpTestSucceeded : False" in run("test_netconnection", host=site.group(1), port=443):
        return done("REMOTE_SITE_DOWN")
    return done("NO_FAULT")
