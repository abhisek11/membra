"""Just enough shell parsing to see which programs a command line really runs.

Handles quoting, ``;``/``&&``/``|`` chains, wrappers (``sudo``, ``env``,
``timeout`` ...), path prefixes and nested ``sh -c`` strings. It is not a shell:
variables, aliases, functions and scripts written to disk are not evaluated.
"""
from __future__ import annotations

import re
import shlex

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "ash"}
_PUNCT = set("();<>|&")
_ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
# wrapper -> options that consume the following token
_WRAPPERS = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-T", "-U"}, "doas": {"-u", "-C"},
    "env": {"-u", "-C", "-S"}, "nice": {"-n"}, "ionice": {"-c", "-n", "-p"},
    "timeout": {"-s", "-k"}, "nohup": set(), "setsid": set(), "command": set(), "builtin": set(),
    "exec": {"-a"}, "time": set(), "stdbuf": {"-i", "-o", "-e"}, "xargs": {"-I", "-n", "-P", "-L", "-d"},
    "busybox": set(),
}
_MAX_DEPTH = 4
_ROOTS = re.compile(r"^/(etc|usr|var|home|boot|bin|sbin|lib|lib64|opt|root|srv|sys|proc|dev|System|Users|Library|Applications)$")
_USER_HOME = re.compile(r"^/(home|Users)/[^/]+$")
_HOMES = {"~", "$HOME", "${HOME}"}


def _separate_lines(command: str) -> str:
    """Turn newlines outside quotes into ``;``."""
    out, quote, escaped = [], "", False
    for char in command:
        if escaped:
            escaped = False
        elif char == "\\" and quote != "'":
            escaped = True
        elif quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "\n":
            out.append(" ; ")
            continue
        out.append(char)
    return "".join(out)


def split(command: str) -> "list[tuple[str, list[str]]]":
    """``[(operator_before, argv)]``; empty if the line cannot be tokenised."""
    lexer = shlex.shlex(_separate_lines(command), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return []
    result: "list[tuple[str, list[str]]]" = []
    operator, argv = "", []
    for token in tokens:
        if token and set(token) <= _PUNCT:
            if set(token) & set("<>"):
                argv.append(token)              # a redirection belongs to its command
                continue
            if argv:
                result.append((operator, argv))
            operator, argv = token, []
        else:
            argv.append(token)
    if argv:
        result.append((operator, argv))
    return result


def basename(word: str) -> str:
    return word.rstrip("/").rsplit("/", 1)[-1] if "/" in word else word


def unwrap(argv: "list[str]") -> "list[str]":
    """Drop assignments and wrapper commands, leaving the real program first."""
    argv = list(argv)
    while argv:
        if _ASSIGNMENT.match(argv[0]):
            argv.pop(0)
            continue
        name = basename(argv[0])
        if name not in _WRAPPERS or len(argv) == 1:
            break
        argv.pop(0)
        while argv and (argv[0].startswith("-") or _ASSIGNMENT.match(argv[0])):
            option = argv.pop(0)
            if option in _WRAPPERS[name] and argv:
                argv.pop(0)
        if name == "timeout" and argv:
            argv.pop(0)                          # the duration
    return argv


def programs(command: str, depth: int = 0) -> "list[tuple[str, list[str]]]":
    """Every simple command that would run, including nested ``-c`` strings."""
    found: "list[tuple[str, list[str]]]" = []
    for operator, argv in split(command):
        argv = unwrap(argv)
        if not argv:
            continue
        argv = [basename(argv[0]), *argv[1:]]
        found.append((operator, argv))
        if depth >= _MAX_DEPTH:
            continue
        nested = ""
        if argv[0] in SHELLS:
            for i, arg in enumerate(argv[1:-1], start=1):
                if arg.startswith("-") and not arg.startswith("--") and "c" in arg:
                    nested = argv[i + 1]
                    break
        elif argv[0] == "eval":
            nested = " ".join(argv[1:])
        if nested:
            found += programs(nested, depth + 1)
    return found


def rebuild(items: "list[tuple[str, list[str]]]") -> str:
    """A canonical one-line form, keeping arguments quoted."""
    parts = []
    for operator, argv in items:
        words = [w if set(w) <= _PUNCT else (shlex.quote(w) if re.search(r"[\s;&|()'\"]", w) else w)
                 for w in argv]
        parts.append(f"{operator or (';' if parts else '')} {' '.join(words)}".strip())
    return " ".join(parts)


def is_critical_target(target: str) -> bool:
    """Is this a filesystem root, home, system directory or "everything here"?"""
    path = re.sub(r"/{2,}", "/", target)
    path = re.sub(r"(/\.?\*|/\.)+$", "", path) or ("/" if path.startswith("/") else path)
    if len(path) > 1:
        path = path.rstrip("/")
    return (path in {"/", ".", "..", "*"} or path in _HOMES
            or bool(_ROOTS.match(path) or _USER_HOME.match(path)))


def destructive(items: "list[tuple[str, list[str]]]") -> "list[str]":
    """Reasons, derived from parsed commands, why this line is destructive."""
    reasons: "list[str]" = []
    downloaded: "set[str]" = set()
    for _operator, argv in items:
        program, args = argv[0], argv[1:]
        flags = [a for a in args if a.startswith("-") and a != "-"]
        targets = [a for a in args if not a.startswith("-")]
        recursive = any(f == "--recursive" or (not f.startswith("--") and ("r" in f or "R" in f)) for f in flags)
        if program == "rm" or (program.startswith("$") and recursive):
            if recursive and any(map(is_critical_target, targets)):
                reasons.append("command.rm_root")
        elif program in ("chmod", "chown", "chgrp") and recursive:
            if any(t.startswith(("/", "~", "$HOME")) and is_critical_target(t) for t in targets[1:]):
                reasons.append("command.recursive_permissions")
        elif program == "find" and ("-delete" in args or "rm" in map(basename, args)):
            starts = []
            for a in args:
                if a.startswith("-") or a in ("(", "!"):
                    break
                starts.append(a)
            if any(s.startswith(("/", "~", "$")) and is_critical_target(s) for s in starts):
                reasons.append("command.find_delete")
        if program in ("curl", "wget"):
            for i, a in enumerate(args[:-1]):
                if a in ("-o", "--output", "-O", "--output-document", ">", ">>"):
                    downloaded.add(args[i + 1])
        elif downloaded:
            ran = program in SHELLS | {"source", ".", "python", "python3", "perl", "ruby", "node"}
            names = {basename(d) for d in downloaded}
            if (ran and downloaded & set(targets)) or program in names:
                reasons.append("command.download_then_run")
    return reasons
