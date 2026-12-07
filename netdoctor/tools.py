"""Tools the agent may call.

Safety rule: the agent can only call the six read-only diagnostic commands below.
Arguments are validated, and commands run without a shell, so the model can never
change a setting or inject its own command.
"""
from __future__ import annotations

import re
import subprocess
import sys

from .simulator import Simulator

MAX_OUTPUT = 4000
HOST_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")

CATEGORIES = [
    "NO_FAULT",
    "ADAPTER_DISABLED",
    "WIFI_DISCONNECTED",
    "WEAK_WIFI_SIGNAL",
    "DHCP_FAILURE",
    "WRONG_STATIC_IP",
    "WRONG_GATEWAY",
    "ROUTER_UNRESPONSIVE",
    "DNS_FAILURE",
    "ISP_OUTAGE",
    "REMOTE_SITE_DOWN",
    "UNKNOWN",
]


def _fn(name, description, props=None, required=None):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": props or {}, "required": required or []}}}


_host = {"type": "string", "description": "Hostname or IPv4 address, e.g. 192.168.1.1 or www.google.com"}

DIAGNOSTIC_TOOLS = [
    _fn("ipconfig_all", "Run `ipconfig /all`: shows adapters, IPv4 address, subnet mask, "
        "default gateway, DHCP status and DNS servers."),
    _fn("wlan_interfaces", "Run `netsh wlan show interfaces`: shows whether Wi-Fi is connected, "
        "the SSID and the signal strength."),
    _fn("ping", "Run `ping -n 4 <target>`: tests if a host answers and shows packet loss and latency.",
        {"target": _host}, ["target"]),
    _fn("nslookup", "Run `nslookup <host> [server]`: tests DNS name resolution, optionally "
        "against a specific DNS server such as 8.8.8.8.",
        {"host": _host, "server": {"type": "string", "description": "Optional DNS server IP"}}, ["host"]),
    _fn("tracert", "Run `tracert -d -h 15 <target>`: shows the route and where packets stop.",
        {"target": _host}, ["target"]),
    _fn("test_netconnection", "Run PowerShell `Test-NetConnection <host> -Port <port>`: tests whether "
        "a TCP connection to a specific service (e.g. a website on port 443) succeeds.",
        {"host": _host, "port": {"type": "integer", "description": "TCP port, default 443"}}, ["host"]),
]

SUBMIT_TOOL = _fn(
    "submit_diagnosis",
    "Submit the final diagnosis. Call this exactly once, when you are done investigating.",
    {
        "category": {"type": "string", "enum": CATEGORIES},
        "evidence": {"type": "array", "description": "Observations that support the diagnosis",
                     "items": {"type": "object", "properties": {
                         "tool": {"type": "string", "description": "Name of the tool that produced it"},
                         "observation": {"type": "string",
                                         "description": "What the output showed, with exact values"}},
                         "required": ["tool", "observation"]}},
        "explanation": {"type": "string", "description": "Plain-language explanation for the user"},
        "suggested_fix": {"type": "string", "description": "Steps the user can take to fix it"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    },
    ["category", "evidence", "explanation", "suggested_fix", "confidence"],
)

ALL_TOOLS = DIAGNOSTIC_TOOLS + [SUBMIT_TOOL]
TOOL_NAMES = {t["function"]["name"] for t in DIAGNOSTIC_TOOLS}


class ToolError(Exception):
    pass


def _check_host(x) -> str:
    x = str(x or "").strip()
    if not HOST_RE.match(x):
        raise ToolError(f"Invalid host '{x}'. Use a plain hostname or IPv4 address.")
    return x


def _check_port(p) -> int:
    try:
        p = int(p if p is not None else 443)
    except (TypeError, ValueError):
        raise ToolError("Port must be an integer.")
    if not 1 <= p <= 65535:
        raise ToolError("Port must be between 1 and 65535.")
    return p


def validate(name: str, args: dict) -> dict:
    if name not in TOOL_NAMES:
        raise ToolError(f"Unknown tool '{name}'. Allowed: {sorted(TOOL_NAMES)}")
    if name in ("ping", "tracert"):
        return {"target": _check_host(args.get("target"))}
    if name == "nslookup":
        out = {"host": _check_host(args.get("host"))}
        if args.get("server"):
            out["server"] = _check_host(args["server"])
        return out
    if name == "test_netconnection":
        return {"host": _check_host(args.get("host")), "port": _check_port(args.get("port"))}
    return {}


class SimulatedBackend:
    """Answers tool calls from a scenario (used for the experiments)."""

    def __init__(self, simulator: Simulator):
        self.sim = simulator

    def run(self, name: str, args: dict) -> str:
        a = validate(name, args)
        sim = self.sim
        return {
            "ipconfig_all": lambda: sim.ipconfig_all(),
            "wlan_interfaces": lambda: sim.wlan_interfaces(),
            "ping": lambda: sim.ping(a["target"]),
            "nslookup": lambda: sim.nslookup(a["host"], a.get("server")),
            "tracert": lambda: sim.tracert(a["target"]),
            "test_netconnection": lambda: sim.test_netconnection(a["host"], a["port"]),
        }[name]()[:MAX_OUTPUT]


class LiveBackend:
    """Runs the real commands on this Windows computer (read-only commands only)."""

    def __init__(self, timeout: int = 60):
        if sys.platform != "win32":
            raise RuntimeError("Live mode only works on Windows. Use --scenario for the simulator.")
        self.timeout = timeout

    def _cmd(self, name: str, a: dict) -> list[str]:
        if name == "ipconfig_all":
            return ["ipconfig", "/all"]
        if name == "wlan_interfaces":
            return ["netsh", "wlan", "show", "interfaces"]
        if name == "ping":
            return ["ping", "-n", "4", "-w", "1000", a["target"]]
        if name == "nslookup":
            return ["nslookup", a["host"]] + ([a["server"]] if "server" in a else [])
        if name == "tracert":
            return ["tracert", "-d", "-h", "15", "-w", "1000", a["target"]]
        if name == "test_netconnection":
            # host and port are validated above, so they cannot carry extra PowerShell code
            ps = (f"Test-NetConnection -ComputerName '{a['host']}' -Port {a['port']} | "
                  "Format-List ComputerName,RemoteAddress,RemotePort,InterfaceAlias,"
                  "SourceAddress,TcpTestSucceeded")
            return ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps]
        raise ToolError(name)

    def run(self, name: str, args: dict) -> str:
        a = validate(name, args)
        try:
            p = subprocess.run(self._cmd(name, a), capture_output=True, timeout=self.timeout,
                               encoding="oem", errors="replace")
        except subprocess.TimeoutExpired:
            return f"(command timed out after {self.timeout} seconds)"
        out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
        return out[:MAX_OUTPUT]
