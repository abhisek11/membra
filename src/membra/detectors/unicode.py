"""Invisible-text smuggling: tag characters, bidi overrides, zero-width runs."""
from __future__ import annotations

import re
from collections.abc import Iterable

from ..models import Finding
from ..normalize import BIDI_OVERRIDES, TAG_CHARS
from .base import Detector, ScanContext

# Zero-width characters between Latin letters have no legitimate use.
# (They are normal inside emoji sequences and several scripts.)
_ZW_IN_WORD = re.compile("[A-Za-z][​‌‍⁠﻿]+(?=[A-Za-z])")
# Subdivision flags are the one legitimate use of tag characters.
_FLAG_EMOJI = re.compile("\U0001f3f4[\U000e0020-\U000e007e]{1,7}\U000e007f")


class HiddenTextDetector(Detector):
    name = "hidden_text"

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        text = ctx.text
        if text.isascii():
            return
        without_flags = _FLAG_EMOJI.sub("", text)
        if TAG_CHARS.search(without_flags):
            yield self.finding("prompt_injection", "hidden.tag_chars",
                               "Invisible Unicode tag characters carry hidden text", 0.9)
        if BIDI_OVERRIDES.search(text):
            yield self.finding("hidden_text", "hidden.bidi",
                               "Bidirectional override characters reorder visible text", 0.7)
        if len(_ZW_IN_WORD.findall(text)) >= 3:
            yield self.finding("hidden_text", "hidden.zero_width",
                               "Zero-width characters split words", 0.7)
