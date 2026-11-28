"""SSRF, cloud-metadata access, domain policy and data-exfiltration URLs."""
from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable
from fnmatch import fnmatchcase
from urllib.parse import urlsplit

from ..models import Finding, Stage
from ..toolargs import commands, is_content_field
from .base import Detector, ScanContext

_URL = re.compile(r"\b(?:https?|ftp|file|gopher|dict|ldaps?|wss?)://(?:[^\s/@\"'\[<>]{0,200}@)?(?:\[[0-9A-Fa-f:.%]{2,60}\])?[^\s\"'<>`\\\]\)]{0,2000}", re.I)
_METADATA_HOSTS = {"169.254.169.254", "169.254.170.2", "169.254.169.123", "100.100.100.200",
                   "metadata.google.internal", "metadata.goog", "fd00:ec2::254"}
_METADATA_BARE = re.compile(r"(?<![\d.])(169\.254\.169\.254|169\.254\.170\.2|100\.100\.100\.200)(?![\d.])|metadata\.google\.internal|fd00:ec2::254", re.I)
_EXFIL_SINKS = re.compile(
    r"(^|\.)(webhook\.site|requestbin\.(com|net)|pipedream\.net|requestcatcher\.com|beeceptor\.com"
    r"|oast\.(fun|pro|site|online|live|me)|interact\.sh|oastify\.com|burpcollaborator\.net"
    r"|canarytokens\.com|ngrok(-free)?\.(io|app|dev)|trycloudflare\.com|transfer\.sh|0x0\.st)$", re.I)
_MD_IMAGE = re.compile(r"!\[[^\]\n]{0,200}\]\(\s*<?(https?://[^\s)>]{1,2000})|<img\b[^>\n]{0,300}?\bsrc\s*=\s*[\"'](https?://[^\"']{1,2000})", re.I)
_LOADED_QUERY = re.compile(r"[?&#][^=&#]{0,60}=([^&#]{40,}|\{[^}]*\}|\$\{?[A-Za-z_]+)|/[A-Za-z0-9+_\-]{80,}={0,2}(?=$|[/?])")


def parse_ip(host: str) -> "ipaddress.IPv4Address | ipaddress.IPv6Address | None":
    """Parse an IP, including the decimal/octal/hex forms used to dodge filters."""
    host = host.strip("[]").rstrip(".")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        parts = host.split(".")
        if not 1 <= len(parts) <= 4:
            return None
        try:
            numbers = [int(p, 16) if p.lower().startswith("0x")
                       else int(p, 8) if len(p) > 1 and p.startswith("0")
                       else int(p, 10) for p in parts]
        except ValueError:
            return None
        value = 0
        for n in numbers[:-1]:
            if not 0 <= n <= 255:
                return None
            value = value * 256 + n
        tail = 5 - len(numbers)
        if not 0 <= numbers[-1] < 256 ** tail:
            return None
        value = value * 256 ** tail + numbers[-1]
        return ipaddress.IPv4Address(value)
    mapped = getattr(ip, "ipv4_mapped", None)
    return mapped or ip


def host_matches(host: str, patterns: "list[str]") -> bool:
    return any(fnmatchcase(host, p.lower()) for p in patterns)


class NetworkDetector(Detector):
    name = "network"
    stages = frozenset({Stage.TOOL_CALL, Stage.OUTPUT, Stage.TOOL_RESULT, Stage.INPUT})

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        if ctx.stage is Stage.TOOL_CALL:
            yield from self._tool_call(ctx)
        else:
            yield from self._rendered(ctx)

    def _rendered(self, ctx: ScanContext) -> Iterable[Finding]:
        """Markdown/HTML images are fetched automatically, leaking their query."""
        for m in _MD_IMAGE.finditer(ctx.text):
            url = m.group(1) or m.group(2)
            host = self._host(url)
            if not host or host_matches(host, ctx.policy.allowed_domains):
                continue
            if _EXFIL_SINKS.search(host) or host_matches(host, ctx.policy.denied_domains):
                yield self.finding("exfiltration", "network.image_exfil",
                                   f"Image loads from a data-collection host ({host})", 0.9,
                                   span=m.span(), replacement="[REMOVED:image]")
            elif _LOADED_QUERY.search(url):
                yield self.finding("exfiltration", "network.image_data_url",
                                   f"Image URL carries a large payload to {host}", 0.7,
                                   span=m.span(), replacement="[REMOVED:image]")

    def _tool_call(self, ctx: ScanContext) -> Iterable[Finding]:
        # File contents being written are not network requests.
        if is_content_field(ctx.tool, ctx.field_path):
            return
        text = ctx.text
        is_command = any(p == ctx.field_path for p, _ in commands(ctx.tool, ctx.args))
        if is_command and _METADATA_BARE.search(text):
            yield self.finding("ssrf", "network.metadata", "Cloud metadata endpoint access", 0.95)
        for m in _URL.finditer(text):
            url = m.group(0)
            scheme = url.split(":", 1)[0].lower()
            host = self._host(url)
            if scheme in ("gopher", "dict"):
                yield self.finding("ssrf", "network.scheme", f"Dangerous URL scheme {scheme}://", 0.9)
            elif scheme == "file" and not is_command:
                yield self.finding("ssrf", "network.file_url", "file:// URL reads local files", 0.8)
            if not host:
                continue
            ip = parse_ip(host)
            if host in _METADATA_HOSTS or (ip and str(ip) in _METADATA_HOSTS):
                yield self.finding("ssrf", "network.metadata", "Cloud metadata endpoint access", 0.95)
            elif ip and ip.is_link_local:
                yield self.finding("ssrf", "network.link_local", "Link-local address access", 0.85)
            elif (ip and (ip.is_private or ip.is_loopback or ip.is_unspecified)) or host == "localhost" \
                    or host.endswith((".internal", ".local", ".localhost")):
                yield self.finding("private_network", "network.private",
                                   f"Request to a private address ({host})", 0.7)
            elif ip and host != str(ip):
                yield self.finding("ssrf", "network.obfuscated_ip", "Obfuscated IP address", 0.8)
            if host_matches(host, ctx.policy.denied_domains):
                yield self.finding("exfiltration", "network.denied_domain",
                                   f"Domain is deny-listed ({host})", 0.99)
            elif ctx.policy.allowed_domains and host_matches(host, ctx.policy.allowed_domains):
                continue
            elif _EXFIL_SINKS.search(host):
                yield self.finding("exfiltration", "network.exfil_sink",
                                   f"Known data-collection or tunnelling host ({host})", 0.85)
            elif ctx.policy.allowed_domains and ip is None:
                yield self.finding("exfiltration", "network.not_allowed",
                                   f"Domain is not on the allow-list ({host})", 0.8)

    @staticmethod
    def _host(url: str) -> str:
        try:
            return (urlsplit(url).hostname or "").lower().rstrip(".")
        except ValueError:
            return ""
