#!/usr/bin/env python3
"""Regenerate the bundled advisory snapshot from osv.dev and CISA KEV."""
from pathlib import Path

from membra.cve import osv
from membra.cve.db import WATCHLIST

TARGET = Path(__file__).resolve().parent.parent / "src/membra/cve/data/advisories.json.gz"


def main() -> None:
    snapshot = osv.build_snapshot(WATCHLIST)
    total = len(snapshot["advisories"])
    if total < 100:  # a broken feed must not wipe the database
        raise SystemExit(f"refusing to write a suspiciously small snapshot ({total})")
    osv.write_snapshot(snapshot, TARGET)
    exploited = sum(a.get("exploited", False) for a in snapshot["advisories"])
    print(f"{total} advisories ({exploited} known exploited), KEV included: "
          f"{snapshot['kev_included']} -> {TARGET}")


if __name__ == "__main__":
    main()
