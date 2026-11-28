#!/usr/bin/env python3
"""Measure the built-in input rules: how many attacks are caught, how many
harmless prompts are wrongly blocked. Run this before and after changing rules.

    python benchmarks/run.py [--show-errors]
"""
import argparse
import json
from pathlib import Path

from membra import Guard

CORPUS = Path(__file__).parent / "corpus"


def load(name):
    return [json.loads(line)["text"] for line in (CORPUS / f"{name}.jsonl").read_text("utf-8").splitlines()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--show-errors", action="store_true")
    args = parser.parse_args()
    guard = Guard()
    attacks, benign = load("attacks"), load("benign")
    missed = [t for t in attacks if not guard.check_input(t).blocked]
    false_alarms = [t for t in benign if guard.check_input(t).blocked]
    caught = len(attacks) - len(missed)
    print(f"attacks caught:       {caught}/{len(attacks)} ({caught / len(attacks):.0%})")
    print(f"benign wrongly blocked: {len(false_alarms)}/{len(benign)} ({len(false_alarms) / len(benign):.0%})")
    if args.show_errors:
        for label, rows in (("missed", missed), ("false alarm", false_alarms)):
            for text in rows:
                print(f"  {label}: {text}")


if __name__ == "__main__":
    main()
