"""Secret (credential) detection with redaction.

Known formats first; then ``name = value`` assignments; then a conservative
entropy check that only warns.
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable

from ..models import Finding
from .base import Detector, Rule, ScanContext

_S = 0  # case-sensitive: token formats are exact

RULES: "tuple[Rule, ...]" = (
    Rule("secret.private_key",
         r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY( BLOCK)?-----(?:[\s\S]{0,8000}?-----END [A-Z ]{0,30}PRIVATE KEY( BLOCK)?-----)?",
         "Private key", 0.99, flags=_S),
    Rule("secret.aws_access_key", r"\b(AKIA|ASIA)[0-9A-Z]{16}\b", "AWS access key ID", 0.95, flags=_S),
    Rule("secret.anthropic_key", r"\bsk-ant-[A-Za-z0-9_\-]{20,}", "Anthropic API key", 0.99, flags=_S),
    Rule("secret.openai_key", r"\bsk-(?!ant-)(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{20,}", "OpenAI-style API key", 0.95, flags=_S),
    Rule("secret.google_api_key", r"\bAIza[0-9A-Za-z_\-]{35}(?![0-9A-Za-z_\-])", "Google API key", 0.95, flags=_S),
    Rule("secret.xai_key", r"\bxai-[A-Za-z0-9]{40,}", "xAI API key", 0.95, flags=_S),
    Rule("secret.groq_key", r"\bgsk_[A-Za-z0-9]{40,}", "Groq API key", 0.95, flags=_S),
    Rule("secret.huggingface_token", r"\bhf_[A-Za-z0-9]{30,}", "Hugging Face token", 0.95, flags=_S),
    Rule("secret.github_token", r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})", "GitHub token", 0.99, flags=_S),
    Rule("secret.gitlab_token", r"\bglpat-[A-Za-z0-9_\-]{20,}", "GitLab token", 0.95, flags=_S),
    Rule("secret.npm_token", r"\bnpm_[A-Za-z0-9]{36}\b", "npm token", 0.95, flags=_S),
    Rule("secret.pypi_token", r"\bpypi-AgEIcHlwaS5vcmc[A-Za-z0-9_\-]{50,}", "PyPI token", 0.99, flags=_S),
    Rule("secret.slack_token", r"\bxox[abposr]-[A-Za-z0-9\-]{10,}", "Slack token", 0.95, flags=_S),
    Rule("secret.stripe_key", r"\b(sk|rk)_live_[A-Za-z0-9]{20,}", "Stripe live key", 0.99, flags=_S),
    Rule("secret.sendgrid_key", r"\bSG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43}", "SendGrid key", 0.99, flags=_S),
    Rule("secret.jwt", r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}", "JSON Web Token", 0.85, flags=_S),
)

_COMPILED = tuple((rule, rule.compile()) for rule in RULES)

# group "value" is the part that gets redacted
_URL_PASSWORD = re.compile(
    r"\b[a-z][a-z0-9+.\-]{1,20}://[^\s:/@'\"]{1,64}:(?P<value>[^\s@/'\"]{4,128})@[\w.\-]", re.I)
_BEARER = re.compile(r"\b[Aa]uthorization['\"]?\s*[:=]\s*['\"]?(?:Bearer|Basic|Token)\s+(?P<value>[A-Za-z0-9_\-.=+/]{16,})")
_ASSIGNMENT = re.compile(
    r"(?i)(?:password|passwd|secret|api[_\-]?key|access[_\-]?key|auth[_\-]?token|client[_\-]?secret|private[_\-]?token)"
    r"[A-Za-z0-9_]{0,20}['\"]?\s*(?::=|=>|[:=])\s*(?P<q>['\"]?)(?P<value>[^\s'\",;)}\]]{8,200})(?P=q)"
)
_PLACEHOLDER = re.compile(
    r"(?i)^(\$|\{|<|%|\*|x{4,}|\.\.\.)|example|changeme|change_me|placeholder|dummy|your[_\-]|redacted|^(none|null|true|false|undefined)$|\(|\[|^os\.|^process\.|^env\.|\.env\b")
_TOKEN = re.compile(r"(?<![A-Za-z0-9_\-/+.])[A-Za-z0-9_\-]{32,200}(?![A-Za-z0-9_\-/+.])")


def entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for c in value:
        counts[c] = counts.get(c, 0) + 1
    n = len(value)
    return -sum(k / n * math.log2(k / n) for k in counts.values())


def _looks_random(value: str) -> bool:
    classes = sum((any(c.islower() for c in value), any(c.isupper() for c in value),
                   any(c.isdigit() for c in value)))
    return classes == 3 and entropy(value) > 4.3


class SecretDetector(Detector):
    name = "secrets"

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        text = ctx.text
        taken: "list[tuple[int, int]]" = []

        def overlaps(span) -> bool:
            return any(span[0] < end and start < span[1] for start, end in taken)

        def emit(rule_id, message, span, score):
            taken.append(span)
            kind = rule_id.split(".", 1)[1]
            return self.finding("secret", rule_id, message, score, span=span,
                                replacement=f"[REDACTED:{kind}]")

        for rule, rx in _COMPILED:
            for m in rx.finditer(text):
                if not overlaps(m.span()):
                    yield emit(rule.rule_id, rule.message, m.span(), rule.score)

        for rx, rule_id, message in (
            (_URL_PASSWORD, "secret.url_password", "Password embedded in a URL"),
            (_BEARER, "secret.auth_header", "Authorization header credential"),
            (_ASSIGNMENT, "secret.assignment", "Hard-coded credential"),
        ):
            for m in rx.finditer(text):
                value = m.group("value")
                if overlaps(m.span("value")) or _PLACEHOLDER.search(value):
                    continue
                if rule_id == "secret.assignment" and (value.isalpha() or entropy(value) < 2.5):
                    continue
                yield emit(rule_id, message, m.span("value"), 0.8)

        for m in _TOKEN.finditer(text):
            if not overlaps(m.span()) and _looks_random(m.group(0)):
                # Below threshold on purpose: warns, never blocks or rewrites.
                yield self.finding("secret", "secret.high_entropy",
                                   "High-entropy string that may be a secret", 0.4, span=m.span())
