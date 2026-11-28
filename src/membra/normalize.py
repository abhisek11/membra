"""Undo common obfuscation so detectors see what a model would see.

Pattern matching on raw text is trivially bypassed with zero-width characters,
look-alike letters, Unicode "tag" characters or base64. ``variants`` returns the
original text plus de-obfuscated views of it.
"""
from __future__ import annotations

import base64
import binascii
import re
import unicodedata

# Characters that render as nothing but can split words or smuggle content.
INVISIBLE = re.compile(
    "[­͏؜ᅟᅠ឴឵᠎​-‏"
    "‪-‮⁠-⁤⁦-⁯﻿\U000e0000-\U000e007f]"
)
BIDI_OVERRIDES = re.compile("[‪-‮⁦-⁩]")
TAG_CHARS = re.compile("[\U000e0000-\U000e007f]+")

# Cyrillic / Greek letters that look like Latin ones.
_CONFUSABLES = str.maketrans(
    {
        "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y",
        "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "ɡ": "g", "һ": "h", "ӏ": "l",
        "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
        "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I",
        "α": "a", "ο": "o", "ρ": "p", "ν": "v", "ι": "i", "κ": "k", "υ": "u",
        "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K",
        "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Χ": "X",
    }
)

_B64 = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{16,4096}={0,2}(?![A-Za-z0-9+/_=-])")
_MAX_B64_CHUNKS = 64


def decode_tags(text: str) -> str:
    """Recover ASCII hidden in Unicode tag characters (U+E0020..U+E007E)."""
    out = []
    for run in TAG_CHARS.findall(text):
        decoded = "".join(chr(ord(c) - 0xE0000) for c in run if 0x20 <= ord(c) - 0xE0000 < 0x7F)
        if decoded:
            out.append(decoded)
    return " ".join(out)


def fold(text: str) -> str:
    """Strip invisible characters, apply NFKC and map look-alike letters."""
    cleaned = INVISIBLE.sub("", text)
    cleaned = unicodedata.normalize("NFKC", cleaned)
    return cleaned.translate(_CONFUSABLES)


def decode_base64_chunks(text: str) -> str:
    """Decode base64 runs that turn out to be readable text."""
    out: list[str] = []
    for i, match in enumerate(_B64.finditer(text)):
        if i >= _MAX_B64_CHUNKS:
            break
        chunk = match.group(0).rstrip("=").replace("-", "+").replace("_", "/")
        chunk += "=" * (-len(chunk) % 4)
        try:
            decoded = base64.b64decode(chunk, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        printable = sum(c.isprintable() or c.isspace() for c in decoded)
        if decoded and printable / len(decoded) > 0.95 and " " in decoded:
            out.append(decoded)
    return "\n".join(out)


def variants(text: str) -> "list[tuple[str, str]]":
    """Return ``(label, text)`` pairs; the first is always the original."""
    result = [("raw", text)]
    if not text.isascii():
        folded = fold(text)
        if folded != text:
            result.append(("folded", folded))
        hidden = decode_tags(text)
        if hidden:
            result.append(("tag_chars", hidden))
    decoded = decode_base64_chunks(text)
    if decoded:
        result.append(("base64", decoded))
    return result
