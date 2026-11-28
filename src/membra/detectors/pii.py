"""Personal data detection with checksum validation where one exists."""
from __future__ import annotations

import re
from collections.abc import Iterable

from ..models import Finding
from .base import Detector, ScanContext

_EMAIL = re.compile(r"(?<![\w.+\-])[\w.+\-]{1,64}@[A-Za-z0-9\-]{1,63}(?:\.[A-Za-z0-9\-]{1,63}){0,6}\.[A-Za-z]{2,24}(?![\w\-])")
_SSN = re.compile(r"(?<![\d\-])(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\d\-])")
_CARD = re.compile(r"(?<![\d\-])(?:\d[ \-]?){12,18}\d(?![\d\-])")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
_PHONE = re.compile(
    r"(?<![\w.\-])(?:\+\d{1,3}[ \-.]?)?(?:\(\d{3}\)[ \-.]?|\d{3}[\-.])\d{3}[\-.]\d{4}(?![\w\-])"
    r"|(?<![\w.\-])\+\d{1,3}[ \-]\d{4,5}[ \-]?\d{5,6}(?![\w\-])")
_RESERVED_DOMAINS = ("@example.com", "@example.org", "@example.net", "@users.noreply.github.com")


def luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1 or digits[0] == 0:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def iban_ok(value: str) -> bool:
    s = value.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


class PIIDetector(Detector):
    name = "pii"

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        checks = (
            (_EMAIL, "email", "Email address",
             lambda v: not v.lower().endswith(_RESERVED_DOMAINS) and not v.startswith("git@")),
            (_SSN, "us_ssn", "US Social Security number", None),
            (_CARD, "credit_card", "Payment card number", luhn_ok),
            (_IBAN, "iban", "Bank account number (IBAN)", iban_ok),
            (_PHONE, "phone", "Phone number", None),
        )
        for rx, kind, message, valid in checks:
            for m in rx.finditer(ctx.text):
                if valid and not valid(m.group(0)):
                    continue
                yield self.finding("pii", f"pii.{kind}", message, 0.8, span=m.span(),
                                   replacement=f"[REDACTED:{kind}]")
