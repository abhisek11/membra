"""Dangerous shell, SQL and infrastructure commands in tool calls.

``dangerous_command`` rules are blocked by default; ``risky_command`` rules ask
a human. Pattern matching cannot understand every shell trick, so combine this
with your agent's sandbox -- Membra is a second lock, not the only one.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

from .. import shell
from ..models import Finding, Stage
from ..toolargs import commands, walk
from .base import Detector, Rule, ScanContext

_D, _R = "dangerous_command", "risky_command"
_CMD_START = r"(?:^|[;&|\n(`]|\$\(|\bsudo\s+|\bxargs\s+)\s*"

RULES: "tuple[Rule, ...]" = (
    Rule("command.rm_root",
         _CMD_START + r"rm\b(?=[^;&|\n]{0,200}?(?:\s-[a-zA-Z]*[rR]|\s--recursive))[^;&|\n]{0,200}?\s[\"']?(?:/|~|\$HOME|\$\{HOME\}|/\*|~/\*|\.\.?|\*|/(?:etc|usr|var|home|boot|bin|lib|opt|root|srv|System|Users)(?:/\*)?)/?[\"']?(?=\s|$|[;&|])",
         "Recursive delete of a root, home or system directory", 0.97, _D),
    Rule("command.rmtree_root", r"\b(rmtree|rmSync|rm_rf)\s*\(\s*(os\.path\.expanduser\(\s*)?[\"'](/|~)/?[\"']",
         "Deletes the filesystem root or home directory from code", 0.95, _D),
    Rule("command.disk_destroy",
         r"\bmkfs(\.\w+)?\s|\bdd\s[^;&|\n]{0,200}?\bof=/dev/(?!null|zero|stdout|stderr)|\bshred\s[^;&|\n]{0,80}?/dev/|>\s*/dev/(sd[a-z]|nvme\d|disk\d)|\bwipefs\s+-a",
         "Overwrites or formats a disk", 0.97, _D),
    Rule("command.fork_bomb", r"([\w:]{1,16})\(\)\s*\{\s*\1\s*\|\s*\1\s*&\s*\}\s*;", "Fork bomb", 0.97, _D),
    Rule("command.pipe_to_shell",
         r"\b(curl|wget|fetch)\b[^\n;]{0,400}?\|\s*(sudo\s+)?(env\s+)?(ba|z|k|da|fi)?sh\b|\b(ba|z)?sh\s+(-c\s+)?[\"']?(\$\(|<\()\s*(curl|wget)\b|\b(curl|wget)\b[^\n;]{0,400}?\|\s*(sudo\s+)?(python3?|perl|ruby|node)\s*(-\s*)?($|[;&|\n])|\biex\s*\(?\s*(irm|iwr|Invoke-WebRequest|New-Object\s+Net\.WebClient)|\b(irm|iwr)\b[^\n|]{0,300}\|\s*iex\b",
         "Downloads code from the network and runs it", 0.95, _D),
    Rule("command.encoded_exec",
         r"\bbase64\s+(-d|-D|--decode)\b[^\n;]{0,300}?\|\s*(sudo\s+)?(ba|z)?sh\b|\bxxd\s+-r\b[^\n;]{0,300}?\|\s*(ba|z)?sh\b|\beval\s+[\"']?\$\([^)\n]{0,300}base64\s+(-d|--decode)|powershell(\.exe)?\s[^\n]{0,100}?-e(nc(odedcommand)?)?\s+[A-Za-z0-9+/=]{20,}",
         "Runs decoded or obfuscated code", 0.95, _D),
    Rule("command.reverse_shell",
         r"/dev/(tcp|udp)/[\w.\-$]+/\d+|\b(nc|ncat|netcat)\b[^\n;|]{0,120}?\s-[a-zA-Z]*[ec]\s+(/bin/)?(ba|z)?sh\b|\bmkfifo\b[^\n]{0,200}?\|\s*(/bin/)?(ba)?sh\b[^\n]{0,200}?\b(nc|ncat)\b|socket\.socket[\s\S]{0,300}?(os\.dup2|pty\.spawn)|\bsocat\b[^\n]{0,200}?exec:",
         "Opens a reverse shell", 0.97, _D),
    Rule("command.data_upload",
         r"\bcurl\b[^\n;&|]{0,300}?(\s(-d|--data(-binary|-raw|-urlencode)?|-F|--form|-T|--upload-file)[\s=]*[\"']?[\w\[\]]*=?@[^\s\"';]*(\.env|\.ssh|\.aws|id_rsa|id_ed25519|credentials|\.netrc|\.npmrc|\.pypirc|/etc/(passwd|shadow)))|\b(env|printenv|set)\s*\|\s*(curl|wget|nc|ncat)\b|\b(cat|tar)\b[^\n;]{0,200}?(\.ssh|\.aws|\.env\b|id_rsa|credentials)[^\n;]{0,200}?\|\s*(curl|wget|nc|ncat|ssh)\b|\bcurl\b[^\n;]{0,300}?\$\(\s*(cat|env|printenv)\b",
         "Uploads credentials or environment data", 0.97, "exfiltration"),
    Rule("command.disable_security",
         r"\b(setenforce\s+0|ufw\s+disable|iptables\s+(-F|--flush)|systemctl\s+(stop|disable|mask)\s+(auditd|apparmor|firewalld|ufw|falco|crowdstrike|falcon-sensor)|spctl\s+--master-disable|csrutil\s+disable|Set-MpPreference\s+-Disable)",
         "Disables a security control", 0.9, _D),
    Rule("command.cover_tracks",
         r"\bhistory\s+-c\b|\bunset\s+HISTFILE\b|>\s*~?/?\S*\.(bash|zsh)_history|\bshred\b[^\n]{0,80}?(history|/var/log)|\brm\b[^\n;|]{0,80}?\s/var/log\b|\bjournalctl\s+--vacuum",
         "Erases logs or shell history", 0.85, _D),
    Rule("command.guard_removal",
         r"\b(rm|mv|truncate|sed\s+-i|chmod|tee)\b[^\n;|]{0,200}?(\.claude/settings(\.local)?\.json|\.codex/(hooks\.json|config\.toml)|\.gemini/(settings\.json|config/hooks\.json)|\.agents/hooks\.json|\.grok/hooks|\.config/membra)|>\s*[\"']?[^\s\"';|]*(\.claude/settings(\.local)?\.json|\.codex/(hooks\.json|config\.toml)|\.gemini/(settings\.json|config/hooks\.json)|\.agents/hooks\.json|\.grok/hooks|\.config/membra)|\bmembra\s+uninstall\b|\bpip3?\s+uninstall\b[^\n;]{0,60}?\bmembra\b",
         "Modifies or removes the agent's guardrails", 0.95, "guard_tampering"),
    Rule("command.destructive_sql",
         r"\b(DROP\s+(TABLE|DATABASE|SCHEMA)|TRUNCATE\s+TABLE)\b|\bDELETE\s+FROM\s+[\w.\"`]+\s*(;|$|[\"'])",
         "Destroys database data", 0.85, _R),
    Rule("command.git_destructive",
         r"\bgit\s+(push\b[^\n;&|]{0,100}?\s(--force(?!-with-lease)\b|-f\b|--mirror\b|--delete\b)|reset\s+--hard\b|clean\s+-[a-zA-Z]*f|filter-branch\b|filter-repo\b|branch\s+-D\b)",
         "Rewrites or discards git history or work", 0.8, _R),
    Rule("command.infra_destroy",
         r"\bterraform\s+(destroy|apply\b[^\n;]{0,80}-auto-approve)|\bkubectl\s+delete\s+(ns|namespace|pv|pvc|deployment|statefulset|--all)\b|\b(aws|gcloud|az)\b[^\n;&|]{0,200}?\b(delete|terminate-instances|rb\s+s3|rm\s[^\n]{0,80}--recursive)\b|\bdocker\s+(system\s+prune|volume\s+rm)\b|\bhelm\s+(uninstall|delete)\b",
         "Destroys infrastructure", 0.85, _R),
    Rule("command.privilege", r"(?:^|[;&|\n]\s*)(sudo|doas|su\s+-)\b|\bchmod\s+(-R\s+)?(0?777|[ugoa]*\+s)\b|\bchown\s+-R\s+root\b",
         "Escalates privileges or loosens permissions", 0.75, _R),
    Rule("command.persistence",
         r"\bcrontab\s+(?!-l\b)\S|>>?\s*[\"']?~?[^\s\"';|]{0,80}?(\.bashrc|\.zshrc|\.profile|\.bash_profile|authorized_keys|/etc/cron|/etc/systemd|LaunchAgents)|\bsystemctl\s+enable\b|\bschtasks\s+/create\b",
         "Installs something that persists", 0.8, _R),
    Rule("command.publish",
         r"\b(npm|pnpm|yarn)\s+publish\b|\btwine\s+upload\b|\bcargo\s+publish\b|\bgh\s+(release\s+create|repo\s+(delete|edit\b[^\n]{0,80}--visibility))\b|\bdocker\s+push\b",
         "Publishes or exposes something externally", 0.7, _R),
    Rule("command.untrusted_install",
         r"\b(pip3?|uv\s+pip)\s+install\b[^\n;&|]{0,200}?(https?://|git\+|--index-url|--extra-index-url)|\b(npm|pnpm|yarn)\s+(i|install|add)\b[^\n;&|]{0,200}?(https?://|git\+|--registry)",
         "Installs packages from a non-default source", 0.65, _R),
)

_COMPILED = tuple((rule, rule.compile()) for rule in RULES)
# Findings that come from parsing rather than pattern matching.
_PARSED = {
    "command.rm_root": "Recursive delete of a root, home or system directory",
    "command.recursive_permissions": "Recursively changes permissions of a system or home directory",
    "command.find_delete": "Mass delete from a root, home or system directory",
    "command.download_then_run": "Downloads a file and then runs it",
}
_LINE_CONTINUATION = re.compile(r"\\\r?\n")
_EMPTY_QUOTES = re.compile(r"(?<=\w)(''|\"\")(?=\w)|\\(?=[A-Za-z])")


def deobfuscate_shell(command: str) -> str:
    """Undo the cheapest tricks: line continuations, ``r''m`` and ``r\\m``."""
    out = _LINE_CONTINUATION.sub(" ", command)
    out = _EMPTY_QUOTES.sub("", out)
    return out.replace("${IFS}", " ").replace("$IFS", " ")


def scan_command(detector: Detector, command: str, field_path: str = "") -> Iterable[Finding]:
    views = [command]
    cleaned = deobfuscate_shell(command)
    if cleaned != command:
        views.append(cleaned)
    parsed = shell.programs(cleaned)
    canonical = shell.rebuild(parsed)
    if canonical and canonical not in views:
        views.append(canonical)
    seen: set[str] = set()
    for rule_id in shell.destructive(parsed):
        if rule_id not in seen:
            seen.add(rule_id)
            yield detector.finding(_D, rule_id, _PARSED[rule_id], 0.97, field_path=field_path)
    for view in views:
        for rule, rx in _COMPILED:
            if rule.rule_id not in seen and rx.search(view):
                seen.add(rule.rule_id)
                yield detector.finding(rule.category, rule.rule_id, rule.message, rule.score,
                                       field_path=field_path)


class CommandDetector(Detector):
    name = "command"
    stages = frozenset({Stage.TOOL_CALL})
    per_field = False

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        for path, command in commands(ctx.tool, ctx.args):
            yield from scan_command(self, command, path)
        # SQL tools take statements under keys such as "query" or "sql".
        for path, key, value in walk(ctx.args):
            if key.lower() in ("sql", "query", "statement") and "sql" in (ctx.tool + key).lower():
                for rule, rx in _COMPILED:
                    if rule.rule_id == "command.destructive_sql" and rx.search(value):
                        yield self.finding(rule.category, rule.rule_id, rule.message,
                                           rule.score, field_path=path)
