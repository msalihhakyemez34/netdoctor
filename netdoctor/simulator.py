"""Simulated Windows network environment.

Each test scenario describes the *state* of a computer's network (adapter on/off,
Wi-Fi connected, IP settings, router alive, internet up, ...). The simulator turns
that state into realistic outputs of the real Windows commands, for any arguments
the agent chooses. This makes the experiments reproducible: every prompt variant
sees exactly the same machine, and no real settings have to be broken.
"""
from __future__ import annotations

import hashlib
import ipaddress
import random
from dataclasses import dataclass, field

PUBLIC_RESOLVERS = {"8.8.8.8", "8.8.4.4", "1.1.1.1", "1.0.0.1", "9.9.9.9"}

KNOWN_HOSTS = {
    "www.google.com": "142.250.187.196",
    "google.com": "142.250.187.206",
    "www.youtube.com": "142.250.184.142",
    "www.wikipedia.org": "185.15.59.224",
    "www.uskudar.edu.tr": "185.86.4.25",
    "stix.uskudar.edu.tr": "185.86.4.31",
    "www.microsoft.com": "23.45.229.86",
    "dns.google": "8.8.8.8",
    "one.one.one.one": "1.1.1.1",
}


@dataclass
class NetState:
    adapter_enabled: bool = True
    wifi_connected: bool = True
    ssid: str = "HomeNet_5G"
    signal: int = 92                      # Wi-Fi signal quality in %
    dhcp: bool = True
    ip: str = "192.168.1.34"
    mask: str = "255.255.255.0"
    gateway: str = "192.168.1.1"          # configured default gateway ("" = none)
    dns: list = field(default_factory=lambda: ["192.168.1.1"])
    router_ip: str = "192.168.1.1"        # where the real router actually is
    router_up: bool = True                # router answers on the LAN
    router_dns_ok: bool = True            # router's DNS forwarder works
    internet_up: bool = True              # traffic beyond the router works
    loss: int = 0                         # extra packet loss in % (weak signal)
    down_hosts: list = field(default_factory=list)  # sites that are offline
    icmp_blocked_hosts: list = field(default_factory=list)  # sites that work but ignore ping

    @classmethod
    def from_dict(cls, d: dict) -> "NetState":
        return cls(**d)


class Simulator:
    def __init__(self, state: NetState, seed: str = "netdoctor"):
        self.s = state
        self.seed = seed

    # ------------------------------------------------------------------ helpers
    def _rng(self, *key) -> random.Random:
        h = hashlib.sha256(("|".join(map(str, (self.seed,) + key))).encode()).hexdigest()
        return random.Random(int(h[:16], 16))

    @property
    def link_ok(self) -> bool:
        return self.s.adapter_enabled and self.s.wifi_connected

    @property
    def apipa(self) -> bool:
        return self.s.ip.startswith("169.254.")

    def _in_subnet(self, a: str) -> bool:
        try:
            net = ipaddress.IPv4Network(f"{self.s.ip}/{self.s.mask}", strict=False)
            return ipaddress.IPv4Address(a) in net
        except ValueError:
            return False

    @staticmethod
    def _is_ip(x: str) -> bool:
        try:
            ipaddress.IPv4Address(x)
            return True
        except ValueError:
            return False

    def _host_ip(self, host: str) -> str:
        host = host.lower().rstrip(".")
        if host in KNOWN_HOSTS:
            return KNOWN_HOSTS[host]
        r = self._rng("host", host)
        return f"203.0.113.{r.randint(10, 250)}"

    def _down_ips(self) -> set:
        return {self._host_ip(h) for h in self.s.down_hosts}

    def _icmp_blocked(self, ip: str) -> bool:
        return ip in {self._host_ip(h) for h in self.s.icmp_blocked_hosts}

    def _local_alive(self, ip: str) -> bool:
        return ip == self.s.ip or (ip == self.s.router_ip and self.s.router_up)

    def reach(self, target_ip: str) -> str:
        """ok | general_failure | dest_unreachable | timeout"""
        s = self.s
        if not self.link_ok:
            return "general_failure"
        if target_ip == s.ip:
            return "ok"
        if self.apipa:
            return "general_failure"
        if self._in_subnet(target_ip):
            if self._local_alive(target_ip):
                return "ok"
            return "timeout" if target_ip == s.router_ip else "dest_unreachable"
        if not s.gateway or not self._in_subnet(s.gateway):
            return "general_failure"
        if not self._local_alive(s.gateway):
            return "timeout" if s.gateway == s.router_ip else "dest_unreachable"
        if not s.internet_up:
            return "timeout"
        if target_ip in self._down_ips():
            return "timeout"
        return "ok"

    def resolve(self, host: str, server: str | None = None):
        """Returns (ip or None, server_ip, server_name)."""
        if self._is_ip(host):
            return host, None, None
        servers = [server] if server else list(self.s.dns)
        if not servers or not self.link_ok:
            return None, None, None
        srv = servers[0]
        works = False
        if self.reach(srv) == "ok":
            if srv == self.s.router_ip:
                works = self.s.router_dns_ok and self.s.internet_up
            elif srv in PUBLIC_RESOLVERS:
                works = True
        name = {"8.8.8.8": "dns.google", "8.8.4.4": "dns.google",
                "1.1.1.1": "one.one.one.one", "1.0.0.1": "one.one.one.one"}.get(srv)
        if srv == self.s.router_ip and self.reach(srv) == "ok":
            name = "router.home"
        return (self._host_ip(host) if works else None), srv, name

    def _rtt(self, target_ip: str, r: random.Random) -> int:
        base = r.randint(1, 4) if self._in_subnet(target_ip) else r.randint(14, 28)
        if self.s.signal < 35:
            base += r.randint(60, 240)
        return base

    # ----------------------------------------------------------------- commands
    def ipconfig_all(self) -> str:
        s = self.s
        out = ["", "Windows IP Configuration", "",
               "   Host Name . . . . . . . . . . . . : DESKTOP-NET01",
               "   Primary Dns Suffix  . . . . . . . : ",
               "   Node Type . . . . . . . . . . . . : Hybrid",
               "   IP Routing Enabled. . . . . . . . : No",
               "   WINS Proxy Enabled. . . . . . . . : No", ""]
        if not s.adapter_enabled:
            return "\n".join(out)
        out += ["Wireless LAN adapter Wi-Fi:", ""]
        if not s.wifi_connected:
            out += ["   Media State . . . . . . . . . . . : Media disconnected",
                    "   Connection-specific DNS Suffix  . : ",
                    "   Description . . . . . . . . . . . : Intel(R) Wi-Fi 6 AX201 160MHz",
                    "   Physical Address. . . . . . . . . : 3C-A9-F4-12-8B-7E",
                    f"   DHCP Enabled. . . . . . . . . . . : {'Yes' if s.dhcp else 'No'}",
                    "   Autoconfiguration Enabled . . . . : Yes", ""]
            return "\n".join(out)
        out += [f"   Connection-specific DNS Suffix  . : {'home' if s.dhcp and not self.apipa else ''}",
                "   Description . . . . . . . . . . . : Intel(R) Wi-Fi 6 AX201 160MHz",
                "   Physical Address. . . . . . . . . : 3C-A9-F4-12-8B-7E",
                f"   DHCP Enabled. . . . . . . . . . . : {'Yes' if s.dhcp else 'No'}",
                "   Autoconfiguration Enabled . . . . : Yes",
                "   Link-local IPv6 Address . . . . . : fe80::5c1d:9a2f:4b7e:1c3a%14(Preferred)"]
        if self.apipa:
            out.append(f"   Autoconfiguration IPv4 Address. . : {s.ip}(Preferred)")
        else:
            out.append(f"   IPv4 Address. . . . . . . . . . . : {s.ip}(Preferred)")
        out.append(f"   Subnet Mask . . . . . . . . . . . : {s.mask}")
        if s.dhcp and not self.apipa:
            out += ["   Lease Obtained. . . . . . . . . . : Sunday, December 6, 2026 9:12:44 AM",
                    "   Lease Expires . . . . . . . . . . : Monday, December 7, 2026 9:12:44 AM"]
        out.append(f"   Default Gateway . . . . . . . . . : {s.gateway}")
        if s.dhcp and not self.apipa:
            out.append(f"   DHCP Server . . . . . . . . . . . : {s.router_ip}")
        dns = s.dns if s.dns else ["fec0:0:0:ffff::1%1", "fec0:0:0:ffff::2%1", "fec0:0:0:ffff::3%1"]
        out.append(f"   DNS Servers . . . . . . . . . . . : {dns[0]}")
        out += [f"                                       {d}" for d in dns[1:]]
        out += ["   NetBIOS over Tcpip. . . . . . . . : Enabled", ""]
        return "\n".join(out)

    def wlan_interfaces(self) -> str:
        s = self.s
        if not s.adapter_enabled:
            return "\nThere is no wireless interface on the system.\n"
        out = ["", "There is 1 interface on the system:", "",
               "    Name                   : Wi-Fi",
               "    Description            : Intel(R) Wi-Fi 6 AX201 160MHz",
               "    GUID                   : 7d2f9c1e-4a3b-4e8f-9a61-2c5b8d0e1f47",
               "    Physical address       : 3c:a9:f4:12:8b:7e",
               "    Interface type         : Primary"]
        if not s.wifi_connected:
            out += ["    State                  : disconnected",
                    "    Radio status           : Hardware On", "                             Software On", ""]
            return "\n".join(out)
        rate = 1201 if s.signal >= 70 else (433 if s.signal >= 35 else 26)
        out += ["    State                  : connected",
                f"    SSID                   : {s.ssid}",
                "    BSSID                  : 9c:53:22:4a:10:e2",
                "    Network type           : Infrastructure",
                "    Radio type             : 802.11ax",
                "    Authentication         : WPA2-Personal",
                "    Cipher                 : CCMP",
                "    Connection mode        : Auto Connect",
                "    Band                   : 5 GHz",
                "    Channel                : 36",
                f"    Receive rate (Mbps)    : {rate}",
                f"    Transmit rate (Mbps)   : {rate}",
                f"    Signal                 : {s.signal}%",
                f"    Profile                : {s.ssid}", ""]
        return "\n".join(out)

    def ping(self, target: str) -> str:
        ip, _, _ = self.resolve(target)
        if ip is None:
            return (f"Ping request could not find host {target}. "
                    "Please check the name and try again.\n")
        status = self.reach(ip)
        if status == "ok" and self._icmp_blocked(ip):
            status = "timeout"
        if status == "general_failure":
            return "\n".join([f"\nPinging {target} with 32 bytes of data:"] +
                             ["PING: transmit failed. General failure. "] * 4 +
                             ["", f"Ping statistics for {ip}:",
                              "    Packets: Sent = 4, Received = 0, Lost = 4 (100% loss),", ""])
        shown = f"{target} [{ip}]" if target != ip else ip
        lines = ["", f"Pinging {shown} with 32 bytes of data:"]
        r = self._rng("ping", target)
        received, times = 0, []
        lost_slots = set()
        if status == "ok" and self.s.loss:
            n_lost = round(4 * self.s.loss / 100)
            lost_slots = set(r.sample(range(4), n_lost))
        for i in range(4):
            if status == "ok" and i not in lost_slots:
                t = self._rtt(ip, r)
                times.append(t)
                received += 1
                lines.append(f"Reply from {ip}: bytes=32 time={t}ms TTL={64 if self._in_subnet(ip) else 116}")
            elif status == "dest_unreachable":
                lines.append(f"Reply from {self.s.ip}: Destination host unreachable.")
                received += 1  # Windows counts these as received
            else:
                lines.append("Request timed out.")
        lost = 4 - received
        lines += ["", f"Ping statistics for {ip}:",
                  f"    Packets: Sent = 4, Received = {received}, Lost = {lost} ({lost * 25}% loss),"]
        if times:
            lines += ["Approximate round trip times in milli-seconds:",
                      f"    Minimum = {min(times)}ms, Maximum = {max(times)}ms, "
                      f"Average = {round(sum(times) / len(times))}ms"]
        return "\n".join(lines) + "\n"

    def nslookup(self, host: str, server: str | None = None) -> str:
        ip, srv, name = self.resolve(host, server)
        if srv is None:
            if not self.link_ok or not self.s.dns:
                return ("*** Default servers are not available\nServer:  UnKnown\nAddress:  ::1\n\n"
                        f"*** UnKnown can't find {host}: No response from server\n")
        if ip is None:
            return ("DNS request timed out.\n    timeout was 2 seconds.\n"
                    f"Server:  UnKnown\nAddress:  {srv}\n\n"
                    "DNS request timed out.\n    timeout was 2 seconds.\n"
                    "DNS request timed out.\n    timeout was 2 seconds.\n"
                    f"*** Request to UnKnown timed-out\n")
        return (f"Server:  {name or 'UnKnown'}\nAddress:  {srv}\n\n"
                f"Non-authoritative answer:\nName:    {host}\nAddress:  {ip}\n")

    def tracert(self, target: str) -> str:
        ip, _, _ = self.resolve(target)
        if ip is None:
            return f"Unable to resolve target system name {target}.\n"
        status = self.reach(ip)
        if status == "general_failure":
            return "Unable to contact IP driver. General failure.\n"
        head = (f"\nTracing route to {target} [{ip}]\nover a maximum of 15 hops:\n"
                if target != ip else f"\nTracing route to {ip} over a maximum of 15 hops\n")
        r = self._rng("tracert", target)
        path = [self.s.gateway, "10.34.0.1", "81.212.104.37", "195.175.166.9", ip]
        if self._in_subnet(ip):
            path = [ip]
        lines = [head]
        timeouts = 0
        for hop, h in enumerate(path, 1):
            ok = self.reach(h) == "ok" or (hop > 1 and self.reach(ip) == "ok")
            if hop > 1 and not self.s.internet_up:
                ok = False
            if h == ip and (status != "ok" or self._icmp_blocked(ip)):
                ok = False
            if ok:
                t = [self._rtt(h, r) for _ in range(3)]
                if self.s.loss and r.random() < self.s.loss / 100:
                    t[1] = None
                ts = "".join(f"{('*' if x is None else str(x) + ' ms'):>9}" for x in t)
                lines.append(f"{hop:>3}{ts}  {h}")
            else:
                lines.append(f"{hop:>3}{'*':>9}{'*':>9}{'*':>9}     Request timed out.")
                timeouts += 1
                if timeouts >= 4:
                    lines.append("  (output shortened after 4 timed-out hops)")
                    break
        if status == "ok" and not self._icmp_blocked(ip):
            lines += ["", "Trace complete."]
        return "\n".join(lines) + "\n"

    def test_netconnection(self, host: str, port: int = 443) -> str:
        ip, _, _ = self.resolve(host)
        if ip is None:
            return (f"WARNING: Name resolution of {host} failed\n\n"
                    f"ComputerName   : {host}\nRemoteAddress  :\nInterfaceAlias :\n"
                    f"SourceAddress  :\nPingSucceeded  : False\n")
        ok = self.reach(ip) == "ok"
        warn = "" if ok else f"WARNING: TCP connect to ({ip} : {port}) failed\n"
        return (f"{warn}\nComputerName     : {host}\nRemoteAddress    : {ip}\n"
                f"RemotePort       : {port}\nInterfaceAlias   : Wi-Fi\n"
                f"SourceAddress    : {self.s.ip}\nTcpTestSucceeded : {ok}\n")
