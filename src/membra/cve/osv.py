"""Client for the public OSV (osv.dev) and CISA KEV vulnerability feeds.

Calling these sends package names (and versions) to osv.dev. Membra only does
so when you ask: ``membra scan --online`` or ``membra cve update``.
"""
from __future__ import annotations

import gzip
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

OSV_QUERY = "https://api.osv.dev/v1/query"
OSV_BATCH = "https://api.osv.dev/v1/querybatch"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
_SEVERITY = ("UNKNOWN", "LOW", "MODERATE", "HIGH", "CRITICAL")


def _request(url: str, body: "dict | None" = None, attempts: int = 3) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json", "User-Agent": "membra-cve"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** attempt)
    raise AssertionError("unreachable")  # pragma: no cover


def query(name: str, ecosystem: str, version: str = "") -> "list[dict]":
    body: dict = {"package": {"name": name, "ecosystem": ecosystem}}
    if version:
        body["version"] = version
    found: "list[dict]" = []
    while True:
        reply = _request(OSV_QUERY, body)
        found += reply.get("vulns", [])
        token = reply.get("next_page_token")
        if not token:
            return found
        body["page_token"] = token


def query_many(packages: "list[tuple[str, str, str]]") -> "dict[tuple, list[dict]]":
    """``[(ecosystem, name, version)]`` -> compact advisories for affected ones."""
    hits: "list[tuple]" = []
    for start in range(0, len(packages), 1000):
        chunk = packages[start:start + 1000]
        reply = _request(OSV_BATCH, {"queries": [
            {"package": {"ecosystem": e, "name": n}, "version": v} for e, n, v in chunk]})
        hits += [p for p, r in zip(chunk, reply.get("results", []), strict=False) if r.get("vulns")]
    with ThreadPoolExecutor(max_workers=8) as pool:
        details = pool.map(lambda p: (p, compact(query(p[1], p[0], p[2]), p[0], p[1])), hits)
        return dict(details)


def compact(vulns: "list[dict]", ecosystem: str, package: str) -> "list[dict]":
    """Shrink OSV records and merge duplicates that share an alias."""
    merged: "list[dict]" = []
    for vuln in sorted(vulns, key=lambda v: (not v.get("id", "").startswith("GHSA"), v.get("id", ""))):
        if vuln.get("withdrawn"):
            continue
        ranges, versions = [], []
        for affected in vuln.get("affected", []):
            pkg = affected.get("package", {})
            if pkg.get("ecosystem") != ecosystem or _canon(pkg.get("name", "")) != _canon(package):
                continue
            found = False
            for r in affected.get("ranges", []):
                if r.get("type") not in ("ECOSYSTEM", "SEMVER"):
                    continue
                current = None
                for event in r.get("events", []):
                    if "introduced" in event:
                        current = [event["introduced"], None, None]
                        ranges.append(current)
                        found = True
                    elif current is not None:
                        if "fixed" in event:
                            current[1] = event["fixed"]
                        if "last_affected" in event:
                            current[2] = event["last_affected"]
            if not found:
                versions += affected.get("versions", [])
        if not ranges and not versions:
            continue
        ids = {vuln["id"], *vuln.get("aliases", [])}
        severity = str(vuln.get("database_specific", {}).get("severity", "")).upper()
        if vuln["id"].startswith("MAL-"):
            severity = "CRITICAL"
        severity = severity if severity in _SEVERITY else "UNKNOWN"
        summary = vuln.get("summary") or (vuln.get("details", "").strip().split("\n")[0])
        existing = next((m for m in merged if ids & {m["id"], *m["aliases"]}), None)
        if existing is None:
            entry = {"id": vuln["id"], "aliases": sorted(ids - {vuln["id"]}), "eco": ecosystem,
                     "pkg": package, "severity": severity, "summary": summary[:160], "ranges": ranges}
            if versions:
                entry["versions"] = sorted(set(versions))
            merged.append(entry)
            continue
        # Prefer the first (GitHub-reviewed) ranges; only fill gaps from duplicates.
        existing["aliases"] = sorted((set(existing["aliases"]) | ids) - {existing["id"]})
        if not existing["ranges"]:
            existing["ranges"] = ranges
        if _SEVERITY.index(severity) > _SEVERITY.index(existing["severity"]):
            existing["severity"] = severity
    return merged


def _canon(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def known_exploited() -> "set[str]":
    return {v["cveID"] for v in _request(KEV_URL).get("vulnerabilities", [])}


def build_snapshot(watchlist: "dict[str, list[str]]") -> dict:
    jobs = [(eco, name) for eco, names in watchlist.items() for name in names]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda j: compact(query(j[1], j[0]), j[0], j[1]), jobs))
    advisories = [a for group in results for a in group]
    try:
        exploited, kev_ok = known_exploited(), True
    except (urllib.error.URLError, TimeoutError, ValueError):
        exploited, kev_ok = set(), False
    for advisory in advisories:
        if exploited & {advisory["id"], *advisory["aliases"]}:
            advisory["exploited"] = True
    advisories.sort(key=lambda a: (a["eco"], a["pkg"], a["id"]))
    return {"generated": time.strftime("%Y-%m-%d", time.gmtime()),
            "source": "https://osv.dev (CC-BY 4.0 and upstream licences)",
            "kev_included": kev_ok, "watchlist": watchlist, "advisories": advisories}


def write_snapshot(snapshot: dict, path) -> None:
    payload = json.dumps(snapshot, separators=(",", ":"), sort_keys=True).encode()
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as handle:
        handle.write(payload)
