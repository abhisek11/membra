"""Compare package versions (PEP 440 for PyPI, SemVer for npm), no dependencies."""
from __future__ import annotations

import re

_RELEASE = re.compile(r"^v?(?:(\d+)!)?(\d+(?:\.\d+)*)(.*)$", re.I)
_PRE = re.compile(r"^[-_.]?(alpha|beta|preview|pre|rc|a|b|c)[-_.]?(\d*)", re.I)
_POST = re.compile(r"^(?:-(\d+)|[-_.]?(?:post|rev|r)[-_.]?(\d*))", re.I)
_DEV = re.compile(r"^[-_.]?dev[-_.]?(\d*)", re.I)
_PHASE = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "c": 2, "rc": 2, "pre": 2, "preview": 2}
_FINAL, _NO_DEV = 3, float("inf")


class InvalidVersion(ValueError):
    pass


def _release(version: str) -> "tuple[int, tuple, str]":
    match = _RELEASE.match(version.strip())
    if not match:
        raise InvalidVersion(version)
    numbers = [int(n) for n in match.group(2).split(".")]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    return int(match.group(1) or 0), tuple(numbers), match.group(3).split("+", 1)[0]


def pep440_key(version: str) -> tuple:
    epoch, release, rest = _release(version)
    phase, number, post, dev = _FINAL, 0, -1, _NO_DEV
    if m := _PRE.match(rest):
        phase, number, rest = _PHASE[m.group(1).lower()], int(m.group(2) or 0), rest[m.end():]
    if m := _POST.match(rest):
        post, rest = int(m.group(1) or m.group(2) or 0), rest[m.end():]
    if m := _DEV.match(rest):
        dev = int(m.group(1) or 0)
        if phase == _FINAL and post == -1:
            phase = -1       # 1.0.dev0 sorts before 1.0a0
    return epoch, release, phase, number, post, dev


def semver_key(version: str) -> tuple:
    _epoch, release, rest = _release(version)
    if not rest.startswith("-"):
        return release, 1, ()
    parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in rest[1:].split("."))
    return release, 0, parts


def is_affected(version: str, ecosystem: str, ranges: list, versions: "list | None" = None) -> bool:
    """``ranges`` is a list of ``[introduced, fixed, last_affected]``."""
    if versions and version in versions:
        return True
    key = pep440_key if ecosystem == "PyPI" else semver_key
    try:
        v = key(version)
    except InvalidVersion:
        return False
    for introduced, fixed, last in ranges:
        try:
            if introduced not in ("0", "", None) and v < key(introduced):
                continue
            if fixed and v >= key(fixed):
                continue
            if last and v > key(last):
                continue
        except InvalidVersion:
            continue
        return True
    return False
