#!/usr/bin/env python3
"""
PreToolUse shell safety guard (careful_guard.py).

Zero-dependency Python 3.9+ hook for Antigravity (.agents/hooks.json) and
Claude Code (.claude/settings.json or ~/.claude/settings.json).

Provider and platform scope:
  - Supported shells: POSIX shells (bash/sh/zsh on macOS, Linux, WSL, and
    Git Bash on Windows). Does not parse native PowerShell (Remove-Item) or
    cmd.exe (del/rd) syntax; skip wiring this hook on native Windows shells.
  - Antigravity: workspace hook execution errors (non-zero exit, missing python3)
    are ignored fail-open by Antigravity, so verify `python3` is on PATH and
    `--self-test` passes before relying on it.
  - Claude Code: supports PreToolUse `deny` and `ask` via `hookSpecificOutput`.
  - Codex: Codex supports PreToolUse via `.codex/hooks.json`, but its current
    docs note that `permissionDecision: "ask"` is unsupported and execution
    continues. This script supports Antigravity and Claude Code formats only;
    do not wire `--format claude` into `.codex/hooks.json`.

Two tiers:
  - deny: catastrophic filesystem wipes, disk erases, and deletes (or rsync
    --delete) targeting configured protected paths (protected markers take
    precedence over /tmp exemptions).
  - force_ask (Antigravity) / ask (Claude Code): recursive force deletes
    outside /tmp, moves out of protected paths, force-pushes, remote branch
    deletes, hard resets, destructive SQL, live deploys,
    and missing/malformed hook payloads (fails closed to ask).

This guard catches accidents, not deliberate evasion. It reads the command text, so it
cannot see what a variable holds ($DIR), what a script file or remote shell (ssh, docker
exec) runs, or most file deletion inside other programs.

Usage:
  python3 scripts/careful_guard.py --format antigravity   # stdin JSON -> stdout JSON
  python3 scripts/careful_guard.py --format claude        # stdin JSON -> stdout JSON
  python3 scripts/careful_guard.py --self-test            # run built-in tests
"""

import argparse
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys

# --- Project customization (edit for your repo) ---
# Substrings (case-insensitive) of paths where shell deletion is hard-denied.
# Example: ("production-data/", "shared-drive/")
PROTECTED_PATH_MARKERS = ()

# Script basenames that deploy live unless --dry-run / -n / --help is passed.
# Example: ("deploy.sh", "deploy_site.sh")
DEPLOY_SCRIPT_NAMES = ("deploy.sh",)

# Extra regex patterns that should trigger an explicit confirmation prompt.
# Each entry is (compiled_regex, human_reason).
EXTRA_ASK_PATTERNS = ()
# --- End project customization ---

SAFE_TMP_PREFIXES = ("/tmp", "/private/tmp", "/var/tmp")
TMP_ROOTS = frozenset(SAFE_TMP_PREFIXES)
TMP_ROOT_WILDCARDS = frozenset(p + "/*" for p in SAFE_TMP_PREFIXES)

READONLY_PREFIX_CMDS = frozenset(
    {
        "cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg",
        "ls", "stat", "wc", "file", "readlink", "realpath", "which", "type",
        "echo", "printf", "diff", "md5", "shasum", "sha256sum", "sed", "awk",
        "nl",
    }
)

PATH_LISTERS = frozenset({"find", "ls", "echo", "printf", "fd", "mdfind"})
DELETE_CMDS = frozenset({"rm", "rmdir", "unlink", "trash", "srm", "shred"})

CATASTROPHIC_TARGETS = frozenset(
    {
        "/", "/*", "~", "~/", "$HOME", "${HOME}", ".", "./", "..", "../", "*",
        "/Users", "/home", "/etc", "/usr", "/var",
    }
)


def _norm_posix(path_str):
    """Normalize a shell path with forward slashes regardless of host OS."""
    if not path_str:
        return ""
    return posixpath.normpath(path_str.replace("\\", "/"))


def _basename(path_str):
    return posixpath.basename((path_str or "").replace("\\", "/"))


def _is_abs_path(path_str):
    s = (path_str or "").replace("\\", "/")
    return s.startswith("/") or bool(re.match(r"^[A-Za-z]:/", s))


def _is_tmp_root_target(cleaned, resolved):
    norm_c = _norm_posix(cleaned)
    norm_r = _norm_posix(resolved)
    return (
        norm_c in TMP_ROOTS
        or norm_r in TMP_ROOTS
        or norm_c in TMP_ROOT_WILDCARDS
        or norm_r in TMP_ROOT_WILDCARDS
    )


def _is_safe_tmp(path_str):
    """Allow strict descendants of shared temp roots, never the temp root itself."""
    if not path_str:
        return False
    norm = _norm_posix(path_str)
    for prefix in SAFE_TMP_PREFIXES:
        if norm.startswith(prefix + "/"):
            rest = norm[len(prefix) + 1 :]
            if rest and rest != "*":
                return True
    return False


def _is_protected_path(path_str, markers):
    """Match configured protected path markers against a normalized path.

    Markers ending in '/' match the directory itself (with or without a
    trailing slash) and all of its descendants without matching sibling names.
    Markers without a trailing '/' match as case-insensitive substrings.
    """
    if not path_str or not markers:
        return False
    norm_path = _norm_posix(path_str).lower()
    raw_low = path_str.replace("\\", "/").lower()
    for m in markers:
        if not m:
            continue
        m_low = re.sub(r"/+", "/", m.replace("\\", "/")).lower()
        if m_low.endswith("/"):
            stem = m_low.rstrip("/")
            if not stem:
                continue
            if stem.startswith("/"):
                if (
                    norm_path == stem
                    or norm_path.startswith(stem + "/")
                    or norm_path.endswith(stem)
                    or (stem + "/") in norm_path
                ):
                    return True
            else:
                if (
                    norm_path == stem
                    or norm_path.startswith(stem + "/")
                    or norm_path.endswith("/" + stem)
                    or ("/" + stem + "/") in norm_path
                ):
                    return True
        else:
            if m_low in norm_path or m_low in raw_low:
                return True
    return False


def _text_mentions_protected_path(text, markers):
    """Match protected path markers inside inline python/node command strings."""
    if not text or not markers:
        return False
    norm_text = re.sub(r"/+", "/", text.replace("\\", "/")).lower()
    for m in markers:
        if not m:
            continue
        m_low = re.sub(r"/+", "/", m.replace("\\", "/")).lower()
        if m_low.endswith("/"):
            stem = m_low.rstrip("/")
            if not stem:
                continue
            if re.search(r"(?:^|[\s'\"=/])" + re.escape(stem) + r"(?:$|[\s'\"/),;])", norm_text):
                return True
        else:
            if m_low in norm_text:
                return True
    return False


# --- Shell parsing (finds the command that really runs) ---
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh", "fish"})
SCRIPT_RUNNERS = SHELLS | frozenset({".", "source", "python", "python3", "node", "ruby", "perl"})

# Commands that run another command, with their options that take a value.
WRAPPERS = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-T", "-U", "-r", "-t", "-D", "-R",
             "--user", "--group", "--host", "--prompt", "--chdir", "--chroot"},
    "doas": {"-u", "-C"},
    "env": {"-u", "-C", "-P", "--unset", "--chdir"},
    "timeout": {"-s", "-k", "--signal", "--kill-after"},
    "gtimeout": {"-s", "-k", "--signal", "--kill-after"},
    "nice": {"-n", "--adjustment"},
    "ionice": {"-c", "-n", "--class", "--classdata"},
    "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"},
    "time": {"-f", "-o", "--format", "--output"},
    "exec": {"-a"},
    "caffeinate": {"-t", "-w"},
    "nohup": set(), "command": set(), "builtin": set(), "setsid": set(),
    "noglob": set(), "nocorrect": set(), "busybox": set(), "arch": set(),
}
XARGS_VALUE_OPTS = frozenset(
    {"-n", "-I", "-L", "-P", "-s", "-E", "-d", "-a", "-J", "-R", "-S",
     "-j", "--jobs", "--max-args", "--max-procs", "--max-lines", "--max-chars", "--delimiter", "--arg-file"}
)
GIT_VALUE_OPTS = frozenset({"-c", "--git-dir", "--work-tree", "--namespace", "--config-env"})
SQL_CLIENTS = frozenset(
    {"psql", "mysql", "mariadb", "sqlite3", "duckdb", "sqlcmd", "bq", "snowsql", "clickhouse-client"}
)
FIND_FILTERS = ("-name", "-iname", "-path", "-ipath", "-wholename", "-regex", "-iregex", "-size", "-empty",
                "-user", "-group", "-perm", "-inum", "-mtime", "-mmin", "-atime", "-amin", "-ctime", "-cmin",
                "-newer")
# Stands for a file that find found; the search folders are checked on their own
FOUND_FILE = "/tmp/found-file"
SYSTEM_ROOTS = frozenset(
    {"/", "/Users", "/home", "/root", "/etc", "/usr", "/usr/local", "/var", "/private", "/private/var", "/private/etc", "/bin", "/sbin", "/opt",
     "/System", "/Library", "/Applications", "/Volumes"}
)
SEG_PREFIX_MASK = re.compile(
    r"^(?:[({]\s*|!\s+"
    r"|(?:if|then|elif|else|do|while|until|coproc)(?=[\s({])\s*"
    r"|function\s+[\w.-]+\s*(?:\([ \t]*\))?\s*"
    r"|[\w.-]+\s*\([ \t]*\)\s*)"
)
CASE_HEADER_MASK = re.compile(r"^case\s+\S+\s+in(?=\s|$)\s*")
CASE_PAT_MASK = re.compile(r"^\(?[^)\n]+\)\s*")
REDIRECT = re.compile(r"^(?:\d*|&)(?:<<<|>>|>\||<>|>&|<&|>|<)")
MAX_FOLDER_STATES = 16


def _mask(cmd):
    """Same-length copy with quoted/escaped characters as 'x' and comments as spaces."""
    out = []
    quote = ""
    i, n = 0, len(cmd)
    while i < n:
        ch = cmd[i]
        if ch == "\\" and quote != "'":
            out.append("x" * min(2, n - i))
            i += 2
            continue
        if quote:
            if ch == quote[-1]:
                quote = ""
            out.append("x")
        elif ch in "'\"":
            # $'...' allows \' inside, plain '...' does not
            quote = "$'" if ch == "'" and cmd[i - 1 : i] == "$" else ch
            out.append("x")
        elif ch == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|("):
            while i < n and cmd[i] != "\n":
                out.append(" ")
                i += 1
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _scan_paren_sub_end(cmd, start):
    """Return index just past the matching ')' for a $(...), <(...), or >(...) starting at start."""
    n = len(cmd)
    depth = 1
    quote = ""
    j = start
    while j < n and depth > 0:
        ch = cmd[j]
        if ch == "\\" and quote != "'":
            j += 2
            continue
        if quote:
            if ch == quote[-1]:
                quote = ""
            elif quote == '"' and ch == "$" and cmd[j + 1 : j + 2] == "(":
                j, _ = _scan_paren_sub_end(cmd, j + 2)
                continue
            j += 1
            continue
        if ch in "'\"":
            quote = "$'" if ch == "'" and cmd[j - 1 : j] == "$" else ch
            j += 1
            continue
        if ch == "#" and (j == start or cmd[j - 1] in " \t\n;&|("):
            while j < n and cmd[j] != "\n":
                j += 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        j += 1
    return j, depth == 0


def _mask_substitutions(text):
    """Return same-length mask with quotes, comments, and command substitutions masked as 'x'."""
    mask = list(_mask(text))
    n = len(text)
    i = 0
    while i < n:
        ch = mask[i]
        if ch in ("$", "<", ">") and i + 1 < n and mask[i + 1] == "(":
            end, _ = _scan_paren_sub_end(text, i + 2)
            for k in range(i, min(end, n)):
                mask[k] = "x"
            i = end
            continue
        if ch == "`":
            j = i + 1
            while j < n and text[j] != "`":
                j += 2 if text[j] == "\\" else 1
            end = min(j + 1, n)
            for k in range(i, end):
                mask[k] = "x"
            i = end
            continue
        i += 1
    return "".join(mask)


def _join_continued_lines(cmd):
    """Remove backslash-newline pairs, except where a comment ends the line."""
    if "\\\n" not in cmd:
        return cmd
    mask = _mask(cmd)
    out = []
    i = 0
    while i < len(cmd):
        if cmd[i : i + 2] == "\\\n" and mask[i : i + 2] == "xx":
            i += 2
            continue
        out.append(cmd[i])
        i += 1
    return "".join(out)


def _pull_heredocs(cmd):
    """Return (command, [bodies]), with each heredoc replaced by <__heredoc_N__.

    An unclosed heredoc stays in place.
    """
    bodies = []
    pos = 0
    opener = re.compile(r"<<(-?)[ \t]*\\?(['\"]?)([A-Za-z_][\w.-]*)\2")
    mask = _mask(cmd)
    while "<<" in cmd[pos:]:
        found = None
        for m in opener.finditer(cmd, pos):
            at = m.start()
            if mask[at : at + 2] == "<<" and (at == 0 or cmd[at - 1] != "<"):
                found = m
                break
        if not found:
            break
        pos = found.end()
        start = mask.find("\n", pos)
        if start < 0:
            continue
        cursor = start + 1
        while cursor <= len(cmd):
            end = cmd.find("\n", cursor)
            end = len(cmd) if end < 0 else end
            if cmd[cursor:end].strip() == found.group(3):
                bodies.append(cmd[start + 1 : cursor])
                marker = "<__heredoc_%d__" % (len(bodies) - 1)
                cmd = cmd[: found.start()] + marker + cmd[found.end() : start] + cmd[end:]
                mask = mask[: found.start()] + ("x" * len(marker)) + mask[found.end() : start] + mask[end:]
                pos = found.start() + len(marker)
                break
            cursor = end + 1
    return cmd, bodies


def _split_segments_ext(cmd):
    """Split on ;, ;;, ;&, ;;&, &, &&, |, |&, ||, and newline outside quotes, comments, and substitutions.

    Returns (text, sep_before) pairs.
    """
    mask = _mask(cmd)
    n = len(mask)
    segments = []
    start = 0
    sep_before = ""
    i = 0
    while i < n:
        ch = mask[i]
        if ch in ("$", "<", ">") and i + 1 < n and mask[i + 1] == "(":
            i, _ = _scan_paren_sub_end(cmd, i + 2)
            continue
        if ch == "`":
            j = i + 1
            while j < n and cmd[j] != "`":
                j += 2 if cmd[j] == "\\" else 1
            i = j + 1
            continue
        if ch not in ";\n&|":
            i += 1
            continue
        if ch in "&|" and i and mask[i - 1] in "<>":
            i += 1
            continue
        if ch == "&" and mask[i + 1 : i + 2] == ">":
            i += 1
            continue
        sep = ch
        step = 1
        if ch == ";" and mask[i : i + 3] == ";;&":
            sep, step = ";;&", 3
        elif ch == ";" and mask[i : i + 2] in (";;", ";&"):
            sep, step = mask[i : i + 2], 2
        elif ch == "&" and mask[i : i + 2] == "&&":
            sep, step = "&&", 2
        elif ch == "|" and mask[i : i + 2] in ("||", "|&"):
            sep, step = mask[i : i + 2], 2
        segments.append((start, i, sep_before))
        sep_before = sep
        start = i + step
        i = start
    segments.append((start, n, sep_before))
    out = []
    carry_sep = ""
    for a, b, sep in segments:
        # Blank out comments, which the mask shows as spaces
        text = "".join(" " if m == " " else c for c, m in zip(cmd[a:b], mask[a:b])).strip()
        if sep != "\n" or not carry_sep:
            carry_sep = sep
        if text:
            out.append((text, carry_sep))
            carry_sep = ""
    if carry_sep == "&":
        out.append(("", "&"))
    return out


def _split_segments(cmd):
    """Split on ;, &, &&, |, ||, and newline outside quotes and comments (not on 2>&1 or &>).

    Returns (text, piped) pairs. piped is True when the text reads the output of the one before.
    """
    return [(text, sep in ("|", "|&")) for text, sep in _split_segments_ext(cmd) if text]


def _unwrap(tokens, folders=None):
    """Drop redirections, assignments, and wrappers (sudo -n, timeout 5, env -i) before a command.

    A folder set by env -C or sudo -D is added to folders.
    """
    while tokens:
        tok = tokens[0]
        redirect = REDIRECT.match(tok)
        if redirect:
            tokens = tokens[1:] if redirect.end() < len(tok) else tokens[2:]
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\+?=", tok) or tok in ("!", "{", "("):
            tokens = tokens[1:]
            continue
        if tok.startswith("(") and len(tok) > 1:
            tokens = [tok.lstrip("(")] + tokens[1:]
            continue
        name = _basename(tok)
        if name not in WRAPPERS:
            break
        rest = tokens[1:]
        if name == "command" and rest and rest[0] in ("-v", "-V"):
            return ["command"]
        while rest and rest[0].startswith("-"):
            opt = rest[0]
            if opt == "--":
                rest = rest[1:]
                break
            if name == "env" and (opt.startswith("-S") or opt.startswith("--split-string")):
                value = opt[2:] if opt.startswith("-S") else opt.partition("=")[2]
                used = 1
                if not value and len(rest) > 1:
                    value, used = rest[1], 2
                rest = _shlex(value) + rest[used:]
                break
            if folders is not None and (opt == "--chdir" or opt == {"env": "-C", "sudo": "-D"}.get(name)):
                folders.extend(rest[1:2])
            elif folders is not None and opt.startswith("--chdir="):
                folders.append(opt.partition("=")[2])
            rest = rest[2:] if opt in WRAPPERS[name] else rest[1:]
        if name in ("timeout", "gtimeout"):
            rest = rest[1:]
        tokens = rest
    return tokens


def _shlex(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def _strip_seg_prefixes(seg, in_case_pat=False):
    """Strip shell control prefixes and case-arm selectors from a segment, returning the command text."""
    seg = seg.strip()
    mask = _mask_substitutions(seg)
    while seg:
        m = CASE_HEADER_MASK.match(mask)
        if m:
            seg = seg[m.end() :].lstrip()
            mask = _mask_substitutions(seg)
            in_case_pat = True
            continue
        if in_case_pat:
            if re.match(r"^esac(?=[\s);&|]|$)", mask):
                seg = seg[4:].lstrip()
                mask = _mask_substitutions(seg)
                in_case_pat = False
                continue
            m = CASE_PAT_MASK.match(mask)
            if m:
                seg = seg[m.end() :].lstrip()
                mask = _mask_substitutions(seg)
                in_case_pat = False
                continue
            break
        m = SEG_PREFIX_MASK.match(mask)
        if m and seg[m.end() :].strip():
            seg = seg[m.end() :].lstrip()
            mask = _mask_substitutions(seg)
            continue
        # Fallback for standalone case arm like `a) rm -rf ~` when called outside _Folders
        m = re.match(r"^[^\s()x]+\)\s+", mask)
        if m and seg[m.end() :].strip():
            seg = seg[m.end() :].lstrip()
            mask = _mask_substitutions(seg)
            continue
        break
    return seg


def _quote_unquoted_subs(seg):
    """Wrap unquoted $(...), <(...), >(...), and backticks in single quotes so shlex keeps each as one token."""
    mask = _mask(seg)
    n = len(seg)
    out = []
    i = 0
    while i < n:
        ch = mask[i]
        if ch in ("$", "<", ">") and i + 1 < n and mask[i + 1] == "(":
            end, _ = _scan_paren_sub_end(seg, i + 2)
            out.append(shlex.quote(seg[i:end]))
            i = end
            continue
        if ch == "`":
            j = i + 1
            while j < n and seg[j] != "`":
                j += 2 if seg[j] == "\\" else 1
            end = min(j + 1, n)
            out.append(shlex.quote(seg[i:end]))
            i = end
            continue
        out.append(seg[i])
        i += 1
    return "".join(out)


def _tokenize(seg, folders=None, in_case_pat=False):
    """Tokens of the command a segment really runs, without shell syntax around it."""
    seg = _strip_seg_prefixes(seg, in_case_pat=in_case_pat)
    if not seg:
        return []
    mask = _mask_substitutions(seg)
    if re.match(r"^(?:fi|done|esac|then|else|do)(?=[\s);&|}]|$)", mask):
        return []
    for close, opened in ((")", "("), ("}", "{")) * 3:
        while mask.rstrip().endswith(close) and mask.count(close) > mask.count(opened):
            seg = seg[: len(mask.rstrip()) - 1]
            mask = _mask_substitutions(seg)
    return _unwrap(_shlex(_quote_unquoted_subs(seg)), folders)


def _extract_command_substitutions(cmd):
    """Extract inner commands from $(...), <(...), >(...), and backticks in linear time."""
    subs = []
    quote = ""
    i, n = 0, len(cmd)
    while i < n:
        ch = cmd[i]
        if ch == "\\" and quote != "'":
            i += 2
            continue
        if ch in "'\"" and (not quote or quote[-1] == ch):
            quote = "" if quote else "$'" if ch == "'" and cmd[i - 1 : i] == "$" else ch
            i += 1
            continue
        if quote and quote[-1] == "'":
            i += 1
            continue
        if not quote and ch == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|("):
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        opens = ch == "$" or (ch in "<>" and not quote)
        if opens and cmd[i + 1 : i + 2] == "(":
            j, closed = _scan_paren_sub_end(cmd, i + 2)
            inner = (cmd[i + 2 : j - 1] if closed else cmd[i + 2 :]).strip()
            if inner:
                subs.append(inner)
            i = j
            continue
        if ch == "`":
            j = i + 1
            while j < n and cmd[j] != "`":
                j += 2 if cmd[j] == "\\" else 1
            inner = cmd[i + 1 : j].strip()
            if inner:
                subs.append(inner)
            i = j + 1
            continue
        i += 1
    return subs


def _shell_script(tokens):
    """The command text that `bash -c`, `sh -lc`, `bash <<<`, `su -c`, or `eval` would run, or ''."""
    name = _basename(tokens[0])
    args = tokens[1:]
    if name == "eval":
        return " ".join(args)
    if name == "su" and "-c" in args[:-1]:
        return args[args.index("-c") + 1]
    if name not in SHELLS:
        return ""
    here_string = ""
    for k, arg in enumerate(args):
        if arg.startswith("<<<"):
            here_string = arg[3:] or " ".join(args[k + 1 : k + 2])
            args = args[:k]
            break
    runs_text = False
    k = 0
    while k < len(args):
        arg = args[k]
        if not arg.startswith(("-", "+")) or arg == "--":
            break
        k += 1
        if not arg.startswith("--"):
            runs_text = runs_text or (arg[0] == "-" and "c" in arg)
            k += arg[-1] in "oO"  # -o pipefail, -euo pipefail
        elif arg in ("--rcfile", "--init-file"):
            k += 1
    if k < len(args) and args[k] == "--":
        k += 1
    if runs_text:
        return args[k] if k < len(args) else ""
    return here_string


def _format_printf_output(args):
    """Approximate the stdout text produced by a shell printf invocation."""
    i = 0
    while i < len(args):
        if args[i] == "--":
            i += 1
            break
        if args[i] == "-v":
            i += 2
            continue
        break
    rest = args[i:]
    if not rest:
        return ""
    fmt = rest[0]
    vals = rest[1:]
    spec = re.compile(r"%%|%[-+# 0]*(?:\d+)?(?:\.\d+)?[a-zA-Z]")
    has_val_spec = any(m.group(0) != "%%" for m in spec.finditer(fmt))
    if not has_val_spec or not vals:
        return fmt.replace("\\n", "\n")
    out = []
    idx = 0
    while idx < len(vals):
        start_idx = idx
        def repl(m):
            nonlocal idx
            if m.group(0) == "%%":
                return "%"
            val = vals[idx] if idx < len(vals) else ""
            idx += 1
            return val
        out.append(spec.sub(repl, fmt))
        if idx == start_idx:
            break
    return "".join(out).replace("\\n", "\n")


def _nested_commands(tokens, previous):
    """Command texts that this command runs: shell scripts, find -exec, xargs, echo ... | sh."""
    name = _basename(tokens[0])
    script = _shell_script(tokens)
    if script:
        return [script]
    if name in SHELLS and previous and _basename(previous[0]) in ("echo", "printf"):
        # -n only checks the syntax; --version and --help read nothing
        if all(re.match(r"^-[a-mo-zA-Z]*$|^--(login|norc|noprofile|posix)$", a) for a in tokens[1:]):
            if _basename(previous[0]) == "printf":
                text = _format_printf_output(previous[1:])
                return [text] if text else []
            words = [w for w in previous[1:] if not re.match(r"^-[neE]+$", w)]
            return [w.replace("\\n", "\n") for w in [" ".join(words)] + words]
    if name == "find":
        texts = [" ".join(shlex.quote(t) for t in c) for c in _find_exec_commands(tokens)]
        return [re.sub(r"\{\}|\$(?:[0-9@*]|\{[0-9@*]\})", FOUND_FILE, text) for text in texts]
    if name in ("xargs", "parallel"):
        inner = _xargs_command(tokens)
        return [" ".join(shlex.quote(t) for t in inner)] if inner else []
    return []


def _find_exec_commands(tokens):
    commands = []
    i = 1
    while i < len(tokens):
        if tokens[i] in ("-exec", "-execdir", "-ok", "-okdir"):
            j = i + 1
            while j < len(tokens) and tokens[j] not in (";", "+"):
                j += 1
            inner = _unwrap(tokens[i + 1 : j])
            if inner:
                commands.append(inner)
            i = j
        i += 1
    return commands


def _xargs_command(tokens):
    i = 1
    while i < len(tokens) and tokens[i].startswith("-"):
        i += 2 if tokens[i] in XARGS_VALUE_OPTS else 1
    if _basename(tokens[0]) == "parallel":
        # parallel takes its command as one quoted text too
        return _tokenize(" ".join(tokens[i:]))
    return _unwrap(tokens[i:])


def _runs_delete(tokens):
    """True for a delete command, or a shell script that runs one."""
    if not tokens:
        return False
    if _basename(tokens[0]) in DELETE_CMDS:
        return True
    script = _shell_script(tokens)
    parts = [seg for seg, _ in _split_segments(script)] + _extract_command_substitutions(script)
    return any(_runs_delete(_tokenize(part)) for part in parts if part != script or tokens[1:])


def _expand_home(path_str):
    """Expand ~, $HOME, and ${HOME} at the start of a path."""
    raw = (path_str or "").replace("\\", "/")
    m = re.match(r"^(?:~|\$HOME|\$\{HOME\})(?=/|$)", raw)
    if m:
        return os.path.expanduser("~").replace("\\", "/") + raw[m.end() :]
    return raw


def _is_system_or_home_root(cleaned, resolved):
    """True for /, system folders, a home folder, and everything directly in one (~/*)."""
    for path_str in (_expand_home(cleaned), resolved):
        if not _is_abs_path(path_str):
            continue
        norm = re.sub(r"^//+", "/", _norm_posix(path_str))
        norm = re.sub(r"/(?:\.?\*+|\{,\.\}\*)$", "", norm) or "/"
        if norm in SYSTEM_ROOTS or norm in CATASTROPHIC_TARGETS:
            return True
        if re.match(r"^/(?:Users|home)/[^/]+$", norm) or norm == _norm_posix(_expand_home("~")):
            return True
    return False


def _find_is_unfiltered(tokens):
    return not any(t.startswith(FIND_FILTERS) for t in tokens[1:])


def _resolve_target(target, current_dir):
    expanded = _expand_home(target)
    if _is_abs_path(expanded):
        return _norm_posix(expanded)
    if current_dir:
        return _norm_posix(current_dir.replace("\\", "/").rstrip("/") + "/" + expanded)
    return _norm_posix(expanded)


def _strip_quotes(text):
    return text.strip().strip("'\"")


def _drop_redirects(args):
    """Arguments without redirections such as 2>/dev/null or > log."""
    out = []
    skip = False
    for arg in args:
        m = REDIRECT.match(arg)
        if skip or m:
            skip = bool(m) and m.end() == len(arg) and not skip
            continue
        out.append(arg)
    return out


def _dedup_states(states):
    """Deduplicate (current, last, pushed) states, preserving order and bounding size."""
    out = []
    seen = set()
    for st in states:
        if st not in seen:
            seen.add(st)
            out.append(st)
            if len(out) >= MAX_FOLDER_STATES:
                break
    return out


class _Folders:
    """Follows possible (current, last, pushed) states through cd, pushd, popd, subshells, functions, and branches."""

    def __init__(self, cwd):
        self.states = [(cwd, cwd, ())]
        self.fail_states = list(self.states)
        self.chain_dirty = False
        self.parens = []
        self.braces = []
        self.ctrl = []
        self.cases = []
        self.func_name_next = ""
        self._pending_func_snap = None
        self._pending_func_piped = False
        self.func_bodies = {}
        self._call_depth = 0
        self.closing = 0
        self.in_case_pat = False
        self.consumed_case_pat = False
        self.seg_neg = False
        self._sep = ""
        self._or_prev_ok = []
        self.list_entry = (list(self.states), list(self.fail_states), dict(self.func_bodies))

    @property
    def current(self):
        return self.states[0][0]

    def possible(self):
        """Distinct working folders reachable at this point in the command."""
        out = []
        for cur, _, _ in self.states:
            if cur not in out:
                out.append(cur)
        return out

    def _active_func(self):
        for frame in reversed(self.braces):
            if frame[0] == "func":
                return frame
        return None

    @property
    def in_func_def(self):
        return self._active_func() is not None

    def _record_outcome(self, raw_ok, raw_fail, changed):
        """Combine (raw_ok, raw_fail) with negation, &&/|| chains, and active if/elif conditions."""
        ok_st, fail_st = (raw_fail, raw_ok) if self.seg_neg else (raw_ok, raw_fail)
        sep = self._sep
        if sep == "&&":
            self.states = _dedup_states(ok_st)
            self.fail_states = _dedup_states(self.fail_states + fail_st)
            if changed or self.seg_neg:
                self.chain_dirty = True
        elif sep == "||":
            self.states = _dedup_states(self._or_prev_ok + ok_st)
            self.fail_states = _dedup_states(fail_st)
            if changed or self.seg_neg:
                self.chain_dirty = True
        else:
            self.states = _dedup_states(ok_st)
            self.fail_states = _dedup_states(fail_st)
            if self.seg_neg and changed:
                self.chain_dirty = True
        if self.ctrl and self.ctrl[-1].get("in_cond"):
            self.ctrl[-1]["cond_ok"] = list(self.states)
            self.ctrl[-1]["cond_fail"] = list(self.fail_states)

    def change(self, tokens, sep=""):
        """Apply cd, pushd, or popd across all reachable states. False when command is none of them."""
        name = tokens[0]
        if name not in ("cd", "pushd", "popd"):
            return False
        before = list(self.states)
        args = [t for t in _drop_redirects(tokens[1:]) if t == "-" or not t.startswith("-")]
        next_states = []
        for cur, last, pushed in before:
            if name == "popd":
                if pushed:
                    next_states.append((pushed[-1], cur, pushed[:-1]))
                else:
                    next_states.append((cur, last, pushed))
            else:
                new_pushed = (pushed + (cur,))[-32:] if name == "pushd" else pushed
                if args:
                    nxt = last if args[0] == "-" else _resolve_target(args[0], cur)
                    next_states.append((nxt, cur, new_pushed))
                elif name == "cd":
                    next_states.append((_resolve_target("~", ""), cur, new_pushed))
                else:
                    next_states.append((cur, last, new_pushed))
        after = _dedup_states(next_states)
        self._record_outcome(after, before, after != before)
        return True

    def function_body_text(self, name):
        """Return the reconstructed body text of a defined function, or ''."""
        body = self.func_bodies.get(name)
        if not body:
            return ""
        parts = []
        for idx, (bseg, bsep) in enumerate(body):
            if not bseg and bsep:
                parts.append(" " + bsep)
            elif idx == 0 or not bsep:
                parts.append(bseg)
            elif bsep == "\n":
                parts.append("\n" + bseg)
            else:
                parts.append(" " + bsep + " " + bseg)
        return "".join(parts)

    def _snapshot(self):
        return (
            list(self.states),
            list(self.fail_states),
            self.chain_dirty,
            self._sep,
            list(self._or_prev_ok),
            self.seg_neg,
            dict(self.func_bodies),
            self.list_entry,
        )

    def _restore_isolated(self, snap):
        entry_states, prev_fail, prev_dirty, prev_sep, prev_or_ok, prev_neg, prev_funcs, prev_list = snap
        self.states = list(entry_states)
        self.fail_states = prev_fail
        self.chain_dirty = prev_dirty
        self._sep = prev_sep
        self._or_prev_ok = prev_or_ok
        self.seg_neg = prev_neg
        self.func_bodies = prev_funcs
        self.list_entry = prev_list
        self._record_outcome(entry_states, entry_states, False)

    def _finish_compound(self, snap, raw_ok, raw_fail, dirty):
        entry_states, prev_fail, prev_dirty, prev_sep, prev_or_ok, prev_neg, _, prev_list = snap
        self.fail_states = prev_fail
        self.chain_dirty = prev_dirty
        self._sep = prev_sep
        self._or_prev_ok = prev_or_ok
        self.seg_neg = prev_neg
        self.list_entry = prev_list
        changed = dirty or raw_ok != entry_states or raw_fail != entry_states
        self._record_outcome(raw_ok, raw_fail, changed)
        if dirty:
            self.chain_dirty = True

    def _mark_list_entry(self):
        self.list_entry = (list(self.states), list(self.fail_states), dict(self.func_bodies))

    def is_isolated_segment(self, sep, next_sep):
        """True when a simple segment runs in a pipeline or background subshell and cannot mutate parent state."""
        piped_in = self._sep in ("|", "|&") and not self.consumed_case_pat
        piped_or_bg_out = next_sep in ("|", "|&", "&") and not (self.cases and self.cases[-1]["awaiting_pat"])
        return piped_in or piped_or_bg_out

    def _sim_segments(self, sim, segs):
        for idx, (bseg, bsep) in enumerate(segs):
            bnext = segs[idx + 1][1] if idx + 1 < len(segs) else ""
            sim.enter(bseg, bsep, bnext)
            if sim.in_func_def:
                sim.leave()
                continue
            btokens = _tokenize(bseg, in_case_pat=sim.in_case_pat)
            if btokens:
                if sim.is_isolated_segment(bsep, bnext):
                    sim.step_noop()
                elif not sim.change(btokens, bsep):
                    if btokens[0] in sim.func_bodies:
                        sim.call_function(btokens[0], bsep)
                    elif _basename(btokens[0]) == "eval":
                        sim.eval_script(_shell_script(btokens), bsep)
                    else:
                        sim.step_noop()
            sim.leave()

    def call_function(self, name, sep=""):
        """Simulate a defined function from the caller's state; return its reconstructed body text or ''."""
        body = self.func_bodies.get(name)
        if body is None:
            return ""
        body_text = self.function_body_text(name)
        before = list(self.states)
        if self._call_depth < 3 and body:
            sim = _Folders(self.current)
            sim.states = list(before)
            sim.fail_states = list(before)
            sim.func_bodies = dict(self.func_bodies)
            sim._call_depth = self._call_depth + 1
            self._sim_segments(sim, body)
            self.func_bodies.update(sim.func_bodies)
            raw_ok = list(sim.states)
            raw_fail = list(sim.fail_states)
            changed = sim.chain_dirty or raw_ok != before or raw_fail != before
            self._record_outcome(raw_ok, raw_fail, changed)
            if sim.chain_dirty:
                self.chain_dirty = True
        else:
            self._record_outcome(before, before, False)
        return body_text

    def eval_script(self, script, sep=""):
        """Simulate an eval script from the caller's state, updating outcomes and any functions it defines."""
        before = list(self.states)
        if self._call_depth < 3 and script and script.strip():
            sim = _Folders(self.current)
            sim.states = list(before)
            sim.fail_states = list(before)
            sim.func_bodies = dict(self.func_bodies)
            sim._call_depth = self._call_depth + 1
            text, _ = _pull_heredocs(script)
            text = _join_continued_lines(text)
            self._sim_segments(sim, _split_segments_ext(text))
            self.func_bodies.update(sim.func_bodies)
            raw_ok = list(sim.states)
            raw_fail = list(sim.fail_states)
            changed = sim.chain_dirty or raw_ok != before or raw_fail != before
            self._record_outcome(raw_ok, raw_fail, changed)
            if sim.chain_dirty:
                self.chain_dirty = True
        else:
            self._record_outcome(before, before, False)

    def step_noop(self):
        """Record a non-cd command so &&/|| chains and if/elif conditions propagate current states accurately."""
        cur = list(self.states)
        self._record_outcome(cur, cur, False)

    def enter(self, seg, sep="", next_sep=""):
        """Before a segment runs: update branches, subshells, functions, and case arms."""
        stripped = seg.strip()
        mask = _mask_substitutions(stripped)
        self.in_case_pat = bool(self.cases and self.cases[-1]["awaiting_pat"])
        self.consumed_case_pat = False
        self.seg_neg = False
        self.closing = 0

        # While recording an enclosing function body, keep nested definitions and control flow raw
        # without touching outer separator or list_entry state until the enclosing function closes.
        outer_func = self._active_func()
        if outer_func is not None:
            if re.match(r"^\}(?=[\s);&|]|$)", mask):
                kind, fname, snap, body, piped_in = self.braces.pop()
                if kind == "func":
                    if sep == "&":
                        body.append(("", "&"))
                    self._restore_isolated(snap)
                    if not piped_in and next_sep not in ("|", "|&", "&"):
                        self.func_bodies[fname] = list(body)
                    mask = mask[1:].lstrip()
                    stripped = stripped[1:].lstrip()
                else:
                    outer_func[3].append((stripped, sep if outer_func[3] else ""))
                    for _ in re.findall(r"(?:^|(?<=[\s)\w]))\{(?=[\s]|$)", mask[1:]):
                        self.braces.append(("group", "", None, [], False))
                    return
            else:
                if stripped or sep == "&":
                    outer_func[3].append((stripped, sep if outer_func[3] else ""))
                for _ in re.findall(r"(?:^|(?<=[\s)\w]))\{(?=[\s]|$)", mask):
                    self.braces.append(("group", "", None, [], False))
                return
        else:
            pending_func_body = bool(self.func_name_next and sep == "\n" and re.match(r"^\{(?=\s|$)", mask))
            if not pending_func_body:
                self._sep = sep
            # Handle separator transitions before inspecting this segment.
            if sep in (";;", ";&", ";;&") and self.cases:
                frame = self.cases[-1]
                frame["exits"].extend(self.states)
                frame["fail_exits"].extend(self.fail_states)
                if self.chain_dirty:
                    frame["dirty"] = True
                if sep == ";;":
                    self.states = list(frame["entry"])
                else:
                    self.states = _dedup_states(frame["entry"] + self.states + self.fail_states)
                frame["awaiting_pat"] = True
                self.fail_states = list(self.states)
                self.chain_dirty = False
                self._mark_list_entry()
            elif sep == "&":
                # The entire preceding &&/|| list ran asynchronously in a subshell; restore pre-list state.
                le_states, le_fail, le_funcs = self.list_entry
                self.states = list(le_states)
                self.fail_states = list(le_states)
                self.func_bodies = dict(le_funcs)
                self.chain_dirty = False
                self._mark_list_entry()
            elif sep in ("", ";", "\n") and not pending_func_body:
                keeps_exit = bool(
                    re.match(r"^(?:then|elif|else|fi|do|done|esac)(?=[\s({);&|}]|$)", stripped)
                    or (re.match(r"^\}(?=[\s);&|]|$)", mask) and self.braces)
                )
                in_cond = bool(self.ctrl and self.ctrl[-1].get("in_cond"))
                if not keeps_exit:
                    if self.chain_dirty or (in_cond and sep in (";", "\n")):
                        self.states = _dedup_states(self.fail_states + self.states)
                    self.chain_dirty = False
                    self.fail_states = list(self.states)
                    self._mark_list_entry()
            elif sep == "||":
                # Right side of || runs from the left side's failure states; preserve left OK states for combining.
                self._or_prev_ok = list(self.states)
                self.states = list(self.fail_states)

            if re.match(r"^\}(?=[\s);&|]|$)", mask) and self.braces:
                kind, fname, snap, body, piped_in = self.braces.pop()
                if snap is not None:
                    if piped_in or next_sep in ("|", "|&", "&"):
                        self._restore_isolated(snap)
                    else:
                        self._finish_compound(snap, list(self.states), list(self.fail_states), self.chain_dirty)
                mask = mask[1:].lstrip()
                stripped = stripped[1:].lstrip()

        # Walk leading shell control keywords, case headers/patterns, and function headers.
        bare_func_header = False
        work = mask
        while work:
            if self.cases and self.cases[-1]["awaiting_pat"]:
                if re.match(r"^esac(?=[\s);&|}]|$)", work):
                    frame = self.cases.pop()
                    if frame.get("piped_in") or next_sep in ("|", "|&", "&"):
                        self._restore_isolated(frame["snap"])
                    else:
                        ok_exits = list(frame["exits"])
                        fail_exits = list(frame["fail_exits"])
                        if frame["has_default"] and ok_exits:
                            raw_ok = _dedup_states(ok_exits)
                            raw_fail = _dedup_states(fail_exits) if fail_exits else list(raw_ok)
                        else:
                            raw_ok = _dedup_states(frame["entry"] + ok_exits)
                            raw_fail = _dedup_states(frame["entry"] + fail_exits)
                        self._finish_compound(frame["snap"], raw_ok, raw_fail, frame["dirty"])
                    work = work[4:].lstrip()
                    continue
                m = CASE_PAT_MASK.match(work)
                if m:
                    pat = work[: m.end()].rstrip()[:-1].strip().lstrip("(").strip()
                    if pat == "*":
                        self.cases[-1]["has_default"] = True
                    self.cases[-1]["awaiting_pat"] = False
                    self.consumed_case_pat = True
                    self._sep = ""
                    self._mark_list_entry()
                    work = work[m.end() :].lstrip()
                    continue
                # Multi-branch pattern split across '|' (e.g. `(a` or `*` before `|b)`)
                if work.strip().lstrip("(").strip() == "*":
                    self.cases[-1]["has_default"] = True
                work = ""
                break

            m = CASE_HEADER_MASK.match(work)
            if m:
                c_piped = sep in ("|", "|&") and not self.consumed_case_pat
                self.cases.append({
                    "entry": list(self.states),
                    "exits": [],
                    "fail_exits": [],
                    "dirty": False,
                    "awaiting_pat": True,
                    "has_default": False,
                    "snap": self._snapshot(),
                    "piped_in": c_piped,
                })
                self.in_case_pat = True
                self._sep = ""
                self.seg_neg = False
                work = work[m.end() :].lstrip()
                continue

            m = re.match(r"^(if|then|elif|else|fi|for|while|until|do|done|esac)(?=[\s({);&|}]|$)\s*", work)
            if m:
                kw = m.group(1)
                if kw == "if":
                    c_piped = self._sep in ("|", "|&") and not self.consumed_case_pat
                    self.ctrl.append({
                        "kind": "if",
                        "in_cond": True,
                        "cond_ok": list(self.states),
                        "cond_fail": list(self.states),
                        "exits": [],
                        "fail_exits": [],
                        "dirty": False,
                        "has_else": False,
                        "snap": self._snapshot(),
                        "piped_in": c_piped,
                    })
                    self.fail_states = list(self.states)
                    self.chain_dirty = False
                    self._sep = ""
                    self.seg_neg = False
                    self._mark_list_entry()
                elif kw == "then" and self.ctrl and self.ctrl[-1]["kind"] == "if":
                    frame = self.ctrl[-1]
                    frame["in_cond"] = False
                    self.states = list(frame["cond_ok"])
                    self.fail_states = list(self.states)
                    self.chain_dirty = False
                    self._sep = ""
                    self._mark_list_entry()
                elif kw == "elif" and self.ctrl and self.ctrl[-1]["kind"] == "if":
                    frame = self.ctrl[-1]
                    frame["exits"].extend(self.states)
                    frame["fail_exits"].extend(self.fail_states)
                    if self.chain_dirty:
                        frame["dirty"] = True
                    frame["in_cond"] = True
                    self.states = list(frame["cond_fail"])
                    frame["cond_ok"] = list(self.states)
                    frame["cond_fail"] = list(self.states)
                    self.fail_states = list(self.states)
                    self.chain_dirty = False
                    self._sep = ""
                    self._mark_list_entry()
                elif kw == "else" and self.ctrl and self.ctrl[-1]["kind"] == "if":
                    frame = self.ctrl[-1]
                    frame["exits"].extend(self.states)
                    frame["fail_exits"].extend(self.fail_states)
                    if self.chain_dirty:
                        frame["dirty"] = True
                    frame["has_else"] = True
                    frame["in_cond"] = False
                    self.states = list(frame["cond_fail"])
                    self.fail_states = list(self.states)
                    self.chain_dirty = False
                    self._sep = ""
                    self._mark_list_entry()
                elif kw == "fi" and self.ctrl and self.ctrl[-1]["kind"] == "if":
                    frame = self.ctrl.pop()
                    if frame.get("piped_in") or next_sep in ("|", "|&", "&"):
                        self._restore_isolated(frame["snap"])
                    else:
                        ok_exits = frame["exits"] + self.states
                        fail_exits = frame["fail_exits"] + self.fail_states
                        dirty = frame["dirty"] or self.chain_dirty
                        if frame["has_else"]:
                            raw_ok = _dedup_states(ok_exits)
                            raw_fail = _dedup_states(fail_exits)
                        else:
                            raw_ok = _dedup_states(frame["cond_fail"] + ok_exits)
                            raw_fail = _dedup_states(frame["cond_fail"] + fail_exits)
                        self._finish_compound(frame["snap"], raw_ok, raw_fail, dirty)
                elif kw in ("for", "while", "until"):
                    c_piped = self._sep in ("|", "|&") and not self.consumed_case_pat
                    self.ctrl.append({
                        "kind": "loop",
                        "loop_kind": kw,
                        "in_cond": kw in ("while", "until"),
                        "cond_ok": list(self.states),
                        "cond_fail": list(self.states),
                        "entry": list(self.states),
                        "snap": self._snapshot(),
                        "piped_in": c_piped,
                    })
                    self.fail_states = list(self.states)
                    self.chain_dirty = False
                    self._sep = ""
                    self.seg_neg = False
                    self._mark_list_entry()
                elif kw == "do":
                    if self.ctrl and self.ctrl[-1]["kind"] == "loop":
                        frame = self.ctrl[-1]
                        frame["in_cond"] = False
                        if frame["loop_kind"] == "until":
                            self.states = list(frame["cond_fail"])
                        elif frame["loop_kind"] == "while":
                            self.states = list(frame["cond_ok"])
                        self.fail_states = list(self.states)
                        self.chain_dirty = False
                        self._sep = ""
                    self._mark_list_entry()
                elif kw == "done" and self.ctrl and self.ctrl[-1]["kind"] == "loop":
                    frame = self.ctrl.pop()
                    if frame.get("piped_in") or next_sep in ("|", "|&", "&"):
                        self._restore_isolated(frame["snap"])
                    else:
                        if frame["loop_kind"] == "until":
                            term = frame["cond_ok"]
                        elif frame["loop_kind"] == "while":
                            term = frame["cond_fail"]
                        else:
                            term = frame["entry"]
                        raw_ok = _dedup_states(term + self.states)
                        raw_fail = _dedup_states(term + self.fail_states)
                        self._finish_compound(frame["snap"], raw_ok, raw_fail, self.chain_dirty)
                elif kw == "esac" and self.cases:
                    frame = self.cases.pop()
                    if frame.get("piped_in") or next_sep in ("|", "|&", "&"):
                        self._restore_isolated(frame["snap"])
                    else:
                        ok_exits = frame["exits"] + ([] if frame["awaiting_pat"] else self.states)
                        fail_exits = frame["fail_exits"] + ([] if frame["awaiting_pat"] else self.fail_states)
                        dirty = frame["dirty"] or (not frame["awaiting_pat"] and self.chain_dirty)
                        if frame["has_default"] and ok_exits:
                            raw_ok = _dedup_states(ok_exits)
                            raw_fail = _dedup_states(fail_exits) if fail_exits else list(raw_ok)
                        else:
                            raw_ok = _dedup_states(frame["entry"] + ok_exits)
                            raw_fail = _dedup_states(frame["entry"] + fail_exits)
                        self._finish_compound(frame["snap"], raw_ok, raw_fail, dirty)
                work = work[m.end() :]
                continue

            m = re.match(r"^!\s+", work)
            if m:
                self.seg_neg = not self.seg_neg
                work = work[m.end() :]
                continue

            m = re.match(r"^function\s+([\w.-]+)\s*(?:\([ \t]*\))?\s*", work)
            if not m:
                m = re.match(r"^([\w.-]+)\s*\([ \t]*\)\s*", work)
            if m:
                self.func_name_next = m.group(1)
                work = work[m.end() :]
                if not work:
                    bare_func_header = True
                    self._pending_func_snap = self._snapshot()
                    self._pending_func_piped = self._sep in ("|", "|&") and not self.consumed_case_pat
                continue

            m = re.match(r"^\{\s*", work)
            if m:
                kind = "func" if self.func_name_next else "group"
                c_piped = self._sep in ("|", "|&") and not self.consumed_case_pat
                if kind == "func":
                    fsnap = self._pending_func_snap if self._pending_func_snap is not None else self._snapshot()
                    fpiped = self._pending_func_piped if self._pending_func_snap is not None else c_piped
                    self.braces.append((kind, self.func_name_next, fsnap, [], fpiped))
                    self.func_name_next = ""
                    self._pending_func_snap = None
                    self._pending_func_piped = False
                    work = work[m.end() :]
                    body_start = len(mask) - len(work)
                    body_text = stripped[body_start:].strip()
                    if body_text:
                        self.braces[-1][3].append((body_text, ""))
                    for _ in re.findall(r"(?:^|(?<=[\s)\w]))\{(?=[\s]|$)", work):
                        self.braces.append(("group", "", None, [], False))
                    work = ""
                    break
                self.braces.append((kind, "", self._snapshot(), [], c_piped))
                self.func_name_next = ""
                self._sep = ""
                self.seg_neg = False
                self._mark_list_entry()
                work = work[m.end() :]
                continue

            m = re.match(r"^\(\s*", work)
            if m:
                self.parens.append(self._snapshot())
                self.fail_states = list(self.states)
                self.chain_dirty = False
                self._sep = ""
                self._or_prev_ok = []
                self.seg_neg = False
                self._mark_list_entry()
                self.func_name_next = ""
                work = work[m.end() :]
                continue

            break

        if not bare_func_header:
            self.func_name_next = ""
            self._pending_func_snap = None
            self._pending_func_piped = False

        # Count any remaining subshell parens in work (case-arm ')' and func '()' are already stripped).
        for ch in work:
            if ch == "(":
                self.parens.append(self._snapshot())
                self.fail_states = list(self.states)
                self.chain_dirty = False
                self._sep = ""
                self._or_prev_ok = []
                self.seg_neg = False
                self._mark_list_entry()
            elif ch == ")" and self.parens:
                self.closing += 1
                if self.closing > len(self.parens):
                    self.closing = len(self.parens)

    def leave(self):
        """After a segment ran: a closed subshell restores its entry state and functions while preserving chain outcomes."""
        for _ in range(self.closing):
            self._restore_isolated(self.parens.pop())

def _check_move_and_sync(tokens, current_dir, is_protected):
    """Moves out of a protected path, and rsync --delete into one."""
    name = _basename(tokens[0])
    if name not in ("mv", "rsync"):
        return None
    value_opts = {"-t", "-S", "--suffix"} if name == "mv" else {
        "-e", "-f", "-B", "-T", "-M", "--rsh", "--exclude", "--include", "--filter", "--exclude-from",
        "--include-from", "--files-from", "--backup-dir", "--log-file", "--bwlimit", "--max-size", "--min-size"}
    paths, flags, into = [], [], ""
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if REDIRECT.match(tok):
            i += 1 if REDIRECT.match(tok).end() < len(tok) else 2
            continue
        if tok in value_opts:
            if name == "mv" and tok == "-t":
                into = (tokens[i + 1 : i + 2] or [""])[0]
            i += 2
            continue
        if tok.startswith("--target-directory="):
            into = tok.partition("=")[2]
        elif tok.startswith("-"):
            flags.append(tok)
        else:
            paths.append(tok)
        i += 1
    if not into and len(paths) > 1:
        into = paths.pop()
    if not into or not paths:
        return None

    def protected(p):
        return is_protected(p) or is_protected(_resolve_target(p, current_dir))

    if name == "mv":
        for p in paths:
            if _is_system_or_home_root(p, _resolve_target(p, current_dir)):
                return ("deny", "[careful] Blocked moving a system or home folder: " + p)
            if protected(p) and not protected(into):
                return ("force_ask", "[careful] Moving files out of a protected path requires confirmation: " + p)
        return None

    if "--dry-run" in flags or any(re.match(r"^-[a-zA-Z]*n", t) for t in flags):
        return None
    if any(re.match(r"^--del(ete(-[a-z]+)*)?$", t) for t in flags) and not re.match(r"^[^/]+:", into):
        if protected(into):
            return ("deny", "[careful] Blocked rsync --delete into a protected path: " + into)
        if _is_system_or_home_root(into, _resolve_target(into, current_dir)):
            return ("deny", "[careful] Blocked rsync --delete into a system or home folder: " + into)
    if "--remove-source-files" in flags and any(protected(p) for p in paths):
        return ("force_ask", "[careful] rsync --remove-source-files on a protected path requires confirmation.")
    return None


def _check_disk(tokens):
    name = _basename(tokens[0])
    args = tokens[1:]
    if (
        name.startswith(("mkfs", "newfs")) and any(re.match(r"^(/dev/\S|r?disk\d)", a) for a in args)
        or name == "diskutil" and args and re.match(r"(?i)^(erase|reformat|partitiondisk|zerodisk|secureerase)", args[0])
        or name == "dd" and any(re.match(r"^of=/dev/r?(disk|sd|hd|vd|nvme|mmcblk)", a) for a in args)
    ):
        return ("deny", "[careful] Blocked a command that erases or overwrites a disk: " + name)
    return None


def _git_subcommand(tokens, current_dir):
    """Return (subcommand, its arguments, working folder after -C)."""
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if tok == "-C" and i + 1 < len(tokens):
            current_dir = _resolve_target(tokens[i + 1], current_dir)
            i += 2
        elif tok in GIT_VALUE_OPTS:
            i += 2
        elif tok.startswith("-"):
            i += 1
        else:
            return tok, tokens[i + 1 :], current_dir
    return None, [], current_dir


def _git_flags(rest, value_short="", value_long=()):
    """Parse git subcommand options into (long_flags, short_flags, positionals), respecting -- and option values."""
    long_flags = set()
    short_flags = set()
    positionals = []
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--":
            positionals.extend(rest[i + 1 :])
            break
        if tok.startswith("--"):
            name = tok.partition("=")[0]
            long_flags.add(name)
            i += 2 if ("=" not in tok and name in value_long) else 1
        elif tok.startswith("-") and len(tok) > 1:
            chars = tok[1:]
            take_next = False
            for idx, ch in enumerate(chars):
                short_flags.add(ch)
                if ch in value_short:
                    # Any trailing characters in the same token are the option's value (e.g. -enode_modules/)
                    if idx == len(chars) - 1:
                        take_next = True
                    break
            i += 2 if take_next else 1
        else:
            positionals.append(tok)
            i += 1
    return long_flags, short_flags, positionals


def _git_clean_is_destructive(rest):
    """True when git clean requests force deletion without dry-run."""
    long_flags, short_flags, _ = _git_flags(rest, value_short="e", value_long=("--exclude",))
    has_force = "--force" in long_flags or "f" in short_flags
    has_dry = "--dry-run" in long_flags or "n" in short_flags
    return has_force and not has_dry


def _git_rm_targets(rest):
    """Return target paths for a destructive git rm, or None for --cached / --dry-run / -n."""
    long_flags, short_flags, positionals = _git_flags(rest, value_short="", value_long=("--pathspec-from-file",))
    if "--cached" in long_flags or "--dry-run" in long_flags or "n" in short_flags:
        return None
    return positionals


def _push_risk(rest):
    """Why a git push rewrites or deletes remote history, or ''. --force-with-lease alone is fine."""
    long_flags, short_flags, positionals = _git_flags(
        rest, value_short="o", value_long=("--push-option", "--repo", "--receive-pack", "--exec")
    )
    if "--dry-run" in long_flags or "n" in short_flags:
        return ""
    if "--force" in long_flags or "f" in short_flags:
        return "git push --force can overwrite remote history."
    if any(re.match(r"^\+\S", t) for t in positionals):
        return "git push with a +refspec is a force push and can overwrite remote history."
    if "--mirror" in long_flags or "--prune" in long_flags:
        return "git push --mirror or --prune deletes remote branches."
    if "--delete" in long_flags or "d" in short_flags or any(re.match(r"^:\S", t) for t in positionals):
        return "git push would delete a remote branch or tag."
    return ""


def _is_destructive_sql(tokens, seg, fed=""):
    """Destructive SQL in the command itself, or in text piped or heredoc-fed to an SQL client."""
    if re.search(r"\b(DROP\s+(TABLE|DATABASE)|TRUNCATE\s+TABLE)\b", seg, re.IGNORECASE):
        return True
    if not any(_basename(t) in SQL_CLIENTS for t in tokens):
        return False
    # Text inside SQL string literals does not run
    seg = re.sub(r"'[^']*'", "''", " ".join(tokens) + ";" + fed)
    if re.search(r"\b(DROP\s+(TABLE|DATABASE)|TRUNCATE\s+[\w\"`\[]|DROP\s+SCHEMA\b)", seg, re.IGNORECASE):
        return True
    return any(
        re.search(r"\bDELETE\s+FROM\b", s, re.IGNORECASE) and not re.search(r"\bWHERE\b", s, re.IGNORECASE)
        for s in seg.split(";")
    )
# --- End shell parsing ---


def _check_delete(tokens, current_dir, protected_markers, previous=()):
    cmd_name = _basename(tokens[0])

    if cmd_name == "find":
        has_delete = "-delete" in tokens[1:]
        has_exec_rm = any(_runs_delete(c) for c in _find_exec_commands(tokens))
        if has_delete or has_exec_rm:
            search_roots = []
            idx = 1
            while idx < len(tokens):
                tok = tokens[idx]
                if not search_roots and tok in ("-H", "-L", "-P", "-E", "-X", "-d", "-s", "-x"):
                    idx += 1
                    continue
                if tok.startswith("-") or tok in ("!", "(", ")"):
                    break
                search_roots.append(tok)
                idx += 1
            if not search_roots:
                search_roots = ["."]
            worst = None
            for root in search_roots:
                cleaned = _strip_quotes(root)
                resolved = _resolve_target(cleaned, current_dir)
                if _is_tmp_root_target(cleaned, resolved):
                    return ("deny", "[careful] Blocked find delete targeting shared temporary root: " + root)
                if _is_protected_path(cleaned, protected_markers) or _is_protected_path(resolved, protected_markers):
                    return ("deny", "[careful] Blocked find delete targeting protected path: " + root)
                if _is_system_or_home_root(cleaned, resolved) and _find_is_unfiltered(tokens):
                    return ("deny", "[careful] Blocked find delete across a system or home folder: " + root)
                if _is_safe_tmp(cleaned) or _is_safe_tmp(resolved):
                    continue
                if worst is None:
                    worst = (
                        "force_ask",
                        "[careful] find -delete / -exec rm outside /tmp requires confirmation: " + root,
                    )
            return worst
        return None

    if cmd_name in ("xargs", "parallel"):
        if not _runs_delete(_xargs_command(tokens)):
            return None
        if _is_protected_path(current_dir, protected_markers) or any(
            _is_protected_path(t, protected_markers) for t in tokens[1:] + (list(previous) if previous and _basename(previous[0]) in PATH_LISTERS else [])
        ):
            return ("deny", "[careful] Blocked xargs delete targeting protected path.")
        return ("force_ask", "[careful] " + cmd_name + " delete requires confirmation.")

    if cmd_name not in DELETE_CMDS:
        return None
    flags = set()
    targets = []
    end_of_opts = False
    for arg in _drop_redirects(tokens[1:]):
        if arg == "--" and not end_of_opts:
            end_of_opts = True
            continue
        if not end_of_opts and arg.startswith("-"):
            if arg.startswith("--"):
                flags.add(arg)
            else:
                for ch in arg[1:]:
                    flags.add("-" + ch)
        else:
            targets.append(arg)

    is_recursive = any(f in flags for f in ("-r", "-R", "--recursive"))
    is_force = any(f in flags for f in ("-f", "--force"))

    worst = None
    for raw_target in targets:
        cleaned = _strip_quotes(raw_target)
        if not cleaned:
            continue
        if cleaned in CATASTROPHIC_TARGETS and (
            is_recursive or is_force or cleaned in ("/", "/*", "~", "$HOME", "${HOME}")
        ):
            return ("deny", "[careful] Blocked catastrophic delete target: " + cleaned)

        resolved = _resolve_target(cleaned, current_dir)
        if (is_recursive or is_force or cleaned.endswith("*")) and _is_system_or_home_root(cleaned, resolved):
            return ("deny", "[careful] Blocked deleting a system or home folder: " + cleaned)
        if _is_tmp_root_target(cleaned, resolved):
            return ("deny", "[careful] Blocked deleting shared temporary root: " + cleaned)

        if _is_protected_path(cleaned, protected_markers) or _is_protected_path(
            resolved, protected_markers
        ):
            return ("deny", "[careful] Blocked deleting protected path: " + cleaned)

        if _is_safe_tmp(cleaned) or _is_safe_tmp(resolved):
            continue

        if is_recursive and is_force:
            worst = (
                "force_ask",
                "[careful] Recursive force delete outside /tmp requires confirmation: " + cleaned,
            )

    return worst


def _check_inline_delete(seg, current_dir, protected_markers):
    if not protected_markers:
        return None
    if not re.search(
        r"\b(os\.remove|os\.unlink|shutil\.rmtree|Path\([^)]*\)\.unlink|fs\.rmSync|fs\.unlinkSync)\s*\(",
        seg,
    ):
        return None
    if _text_mentions_protected_path(seg, protected_markers) or (
        _is_protected_path(current_dir, protected_markers) and "/tmp/" not in seg
    ):
        return ("deny", "[careful] Blocked inline file deletion targeting a protected path.")
    return None


def _check_deploy(tokens, seg, deploy_scripts):
    cmd_name = _basename(tokens[0])
    if cmd_name in READONLY_PREFIX_CMDS:
        return None

    has_help = any(t in ("--help", "-h", "-help") for t in tokens[1:]) or tokens[1:2] == ["help"]
    has_dry_run = has_help or any(t in ("--dry-run", "-n") for t in tokens[1:])
    script_candidates = tokens[:1] if cmd_name not in SCRIPT_RUNNERS else tokens[1:4]
    for tok in script_candidates:
        base = _basename(tok)
        if base in deploy_scripts and not has_dry_run:
            return (
                "force_ask",
                "[careful] Live deploy script (" + base + " without --dry-run) requires approval.",
            )

    if has_help:
        return None
    sub = tokens[1:5]
    if cmd_name == "firebase" and "deploy" in tokens[1:]:
        return ("force_ask", "[careful] Live firebase deploy requires approval.")
    if cmd_name == "npx" and any(t.startswith("firebase") for t in sub) and "deploy" in tokens[1:]:
        return ("force_ask", "[careful] Live firebase deploy requires approval.")
    if cmd_name == "vercel" and ("--prod" in tokens or "deploy" in sub and "--prod" in tokens):
        return ("force_ask", "[careful] Live vercel --prod deploy requires approval.")
    if cmd_name == "wrangler" and ("deploy" in sub or "publish" in sub) and not has_dry_run:
        return ("force_ask", "[careful] Live wrangler deploy requires approval.")
    if cmd_name == "terraform" and ("apply" in sub or "destroy" in sub):
        return ("force_ask", "[careful] terraform apply/destroy requires approval.")
    if cmd_name == "kubectl" and "delete" in sub:
        return ("force_ask", "[careful] kubectl delete requires approval.")
    if cmd_name in ("npm", "pnpm", "yarn") and "publish" in sub and not has_dry_run:
        return ("force_ask", "[careful] Package publish requires approval.")

    for rx, reason in EXTRA_ASK_PATTERNS:
        if rx.search(seg):
            return ("force_ask", "[careful] " + reason)
    return None


def _check_git(tokens, current_dir, protected_markers):
    cmd_name = _basename(tokens[0])
    if cmd_name != "git":
        return None

    subcmd, rest, git_dir = _git_subcommand(tokens, current_dir)
    if subcmd == "rm":
        targets = _git_rm_targets(rest)
        if targets is not None:
            for path in targets:
                if _is_protected_path(_resolve_target(path, git_dir), protected_markers):
                    return ("deny", "[careful] Blocked git rm of a protected path: " + path)
            if not targets and _is_protected_path(git_dir, protected_markers):
                return ("deny", "[careful] Blocked git rm inside a protected path.")
    if subcmd == "push":
        risk = _push_risk(rest)
        if risk:
            return ("force_ask", "[careful] " + risk + " Confirm first.")
    if subcmd == "reset" and "--hard" in rest:
        return ("force_ask", "[careful] git reset --hard discards uncommitted work. Confirm first.")
    if subcmd == "clean" and _git_clean_is_destructive(rest):
        return ("force_ask", "[careful] git clean -f permanently deletes untracked files. Confirm first.")
    return None


def _check_sql(tokens, seg, fed=""):
    cmd_name = _basename(tokens[0])
    if cmd_name in READONLY_PREFIX_CMDS:
        return None
    if _is_destructive_sql(tokens, seg, fed):
        return ("force_ask", "[careful] Destructive SQL statement (DROP/TRUNCATE) requires confirmation.")
    return None


def evaluate_command(
    command,
    cwd="",
    protected_markers=PROTECTED_PATH_MARKERS,
    deploy_scripts=DEPLOY_SCRIPT_NAMES,
    _depth=0,
    _init_states=None,
    _func_bodies=None,
    _replayed=None,
    _heredocs=None,
):
    """Return ('allow' | 'force_ask' | 'deny', reason)."""
    if _depth > 4:
        return ("force_ask", "[careful] Command nesting exceeded inspection limit. Approve only if verified.")
    if not isinstance(command, str) or not command.strip():
        if _depth == 0:
            return (
                "force_ask",
                "[careful] Empty or missing command cannot be verified automatically. Approve only if verified.",
            )
        return ("allow", "")

    current_dir = cwd or ""
    rank = {"allow": 0, "force_ask": 1, "deny": 2}
    best = ("allow", "")

    def nested(text, folder, init_states=None, func_bodies=None, replayed=None, heredocs=None):
        return evaluate_command(
            text,
            folder,
            protected_markers=protected_markers,
            deploy_scripts=deploy_scripts,
            _depth=_depth + 1,
            _init_states=init_states,
            _func_bodies=func_bodies,
            _replayed=replayed,
            _heredocs=heredocs,
        )

    def check(seg, tokens, current_dir, previous, bodies, caller_states=None, func_bodies=None, replayed=None, heredocs=None):
        fed = " ".join(previous) + ";" + ";".join(bodies)
        is_eval = _basename(tokens[0]) == "eval"
        nested_res = [
            nested(
                text,
                current_dir,
                init_states=caller_states if is_eval else None,
                func_bodies=func_bodies if is_eval else None,
                replayed=replayed if is_eval else None,
                heredocs=heredocs if is_eval else None,
            )
            for text in _nested_commands(tokens, previous)
        ]
        return nested_res + [
            _check_delete(tokens, current_dir, protected_markers, previous),
            _check_move_and_sync(tokens, current_dir, lambda p: _is_protected_path(p, protected_markers)),
            _check_disk(tokens),
            _check_inline_delete(seg, current_dir, protected_markers),
            _check_deploy(tokens, seg, deploy_scripts),
            _check_git(tokens, current_dir, protected_markers),
            _check_sql(tokens, seg, fed),
        ]

    command, new_heredocs = _pull_heredocs(command)
    heredocs = _heredocs if (_heredocs and not new_heredocs) else new_heredocs
    command = _join_continued_lines(command)
    results = []
    folders = _Folders(current_dir)
    if _init_states:
        folders.states = list(_init_states)
        folders.fail_states = list(_init_states)
    if _func_bodies:
        folders.func_bodies = dict(_func_bodies)
    previous = []
    fed_bodies = []
    replayed_funcs = set(_replayed) if _replayed else set()
    segs = _split_segments_ext(command)
    for idx, (seg, sep) in enumerate(segs):
        next_sep = segs[idx + 1][1] if idx + 1 < len(segs) else ""
        piped = sep in ("|", "|&")
        previous = previous if piped else []
        fed_bodies = fed_bodies if piped else []
        folders.enter(seg, sep, next_sep)
        if folders.in_func_def:
            folders.leave()
            continue
        if folders.consumed_case_pat:
            previous = []
            fed_bodies = []
        isolated = folders.is_isolated_segment(sep, next_sep)
        possible_dirs = folders.possible()
        caller_states = list(folders.states)
        caller_funcs = dict(folders.func_bodies)
        bodies = [heredocs[int(n)] for n in re.findall(r"<__heredoc_(\d+)__", seg) if int(n) < len(heredocs)]
        fed_bodies = fed_bodies + bodies
        for body in bodies:
            for folder in possible_dirs:
                results.append(nested(body, folder))
                try:
                    shlex.split(body)
                except ValueError:
                    # A stray quote in the text must not hide the lines after it
                    results.extend(nested(line, folder) for line in body.split("\n"))
        for sub in _extract_command_substitutions(seg):
            for st in caller_states:
                results.append(
                    nested(
                        sub,
                        st[0],
                        init_states=[st],
                        func_bodies=caller_funcs,
                        replayed=replayed_funcs,
                        heredocs=heredocs,
                    )
                )
        wrapper_folders = []
        tokens = _tokenize(seg, wrapper_folders, in_case_pat=folders.in_case_pat)
        if tokens and (isolated or not folders.change(tokens, sep)):
            if tokens[0] in caller_funcs:
                if isolated:
                    body_text = folders.function_body_text(tokens[0])
                    folders.step_noop()
                else:
                    body_text = folders.call_function(tokens[0], sep)
                if body_text:
                    for st in caller_states:
                        key = (tokens[0], body_text, st)
                        if key not in replayed_funcs:
                            replayed_funcs.add(key)
                            results.append(
                                nested(
                                    body_text,
                                    st[0],
                                    init_states=[st],
                                    func_bodies=caller_funcs,
                                    replayed=replayed_funcs,
                                    heredocs=heredocs,
                                )
                            )
            elif not isolated and _basename(tokens[0]) == "eval":
                folders.eval_script(_shell_script(tokens), sep)
            else:
                folders.step_noop()
            for folder in possible_dirs:
                target_dir = folder
                for wfolder in wrapper_folders:
                    target_dir = _resolve_target(wfolder, target_dir)
                results.extend(check(seg, tokens, target_dir, previous, fed_bodies, caller_states, caller_funcs, replayed_funcs, heredocs))
            previous = previous + tokens
        folders.leave()

    for result in results:
        if result and rank[result[0]] > rank[best[0]]:
            best = result
    return best


def emit(decision, reason, fmt):
    # Supported formats: Antigravity and Claude Code only.
    # Codex .codex/hooks.json currently ignores permissionDecision: "ask", so
    # this adapter is intentionally not recommended for Codex.
    if fmt == "claude":
        if decision == "allow":
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny" if decision == "deny" else "ask",
                "permissionDecisionReason": reason,
            }
        }
    if decision == "allow":
        return {"decision": "allow"}
    return {"decision": decision, "reason": reason}


def parse_hook_payload(raw, fmt):
    """Validate stdin JSON payload for the chosen format; fail closed on missing data.

    Returns (command, cwd, error_reason). Non-empty error_reason means fail closed.
    """
    if not raw or not raw.strip():
        return (
            "",
            "",
            "[careful] Empty PreToolUse stdin payload. Approve only if you verified this command.",
        )

    try:
        payload = json.loads(raw)
    except Exception:
        return (
            "",
            "",
            "[careful] Could not parse PreToolUse JSON payload. Approve only if you verified this command.",
        )

    if not isinstance(payload, dict):
        return (
            "",
            "",
            "[careful] Expected a JSON object PreToolUse payload. Approve only if you verified this command.",
        )

    cwd = payload.get("cwd", "")
    if cwd is None:
        cwd = ""
    if not isinstance(cwd, str):
        return (
            "",
            "",
            "[careful] Invalid cwd field in PreToolUse payload. Approve only if you verified this command.",
        )

    if fmt == "claude":
        tool_input = payload.get("tool_input")
        if not isinstance(tool_input, dict):
            return (
                "",
                cwd,
                "[careful] Missing or invalid Claude tool_input object. Approve only if you verified this command.",
            )
        command = tool_input.get("command")
        if not isinstance(command, str) or not command.strip():
            return (
                "",
                cwd,
                "[careful] Missing or empty Claude tool_input.command. Approve only if you verified this command.",
            )
        return (command, cwd, "")

    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return (
            "",
            cwd,
            "[careful] Missing or invalid Antigravity toolCall object. Approve only if you verified this command.",
        )
    tool_args = tool_call.get("args")
    if not isinstance(tool_args, dict):
        return (
            "",
            cwd,
            "[careful] Missing or invalid Antigravity toolCall.args object. Approve only if you verified this command.",
        )
    if "CommandLine" in tool_args and tool_args["CommandLine"] is not None:
        command = tool_args["CommandLine"]
    elif "command" in tool_args and tool_args["command"] is not None:
        command = tool_args["command"]
    else:
        command = None
    if not isinstance(command, str) or not command.strip():
        return (
            "",
            cwd,
            "[careful] Missing or empty Antigravity toolCall.args command. Approve only if you verified this command.",
        )
    return (command, cwd, "")


# Shell-parsing cases, checked in a neutral folder
PARSER_DENY = (
    "echo 'rm -rf ~' |\n  sh",
    "echo 'rm -rf ~' | # run it\n  sh",
    "printf '%s' 'rm -rf ~' | sh",
    "env -C / rm -rf home",
    "(cd /tmp && ls); cd ~ && rm -rf *",
    "pushd ~ && ls && popd; cd /tmp; cd - ; cd ~; rm -rf .",
    "bash -c 'read x; rm -rf ~' <<< 'input'",
    "f() { cd ~; }; f; rm -rf *",
    "ls | parallel -0 'rm -rf ~'",
    "mkfs.ext4 -L data /dev/sdb1",
    "find / -name x -o -exec sh -c 'ls; rm -rf ~' \\;",
    "echo 'rm -rf ~' | tee log | sh",
    "echo 'rm -rf ~' |& bash",
    "true & rm -rf ~",
    "if true; then rm -rf ~; fi",
    "for i in 1 2; do rm -rf ~; done",
    "while true; do rm -rf /; done",
    "if false; then ls; else rm -rf ~; fi",
    "case $x in a) rm -rf ~ ;; esac",
    "case \"$x y\" in\n  a|b) rm -rf ~ ;;\nesac",
    "f() { rm -rf ~; }; f",
    "function f { rm -rf ~; }; f",
    "! rm -rf ~",
    "{ rm -rf ~; }",
    "(cd / && rm -rf *)",
    "sudo -u root rm -rf /",
    "sudo -n rm -rf /",
    "env -i A=1 rm -rf ~",
    "env -S 'rm -rf ~'",
    "timeout -k 5 10 rm -rf ~",
    "nice -n 5 rm -rf ~",
    "exec rm -rf ~",
    "command rm -rf ~",
    "sudo timeout 5 nice rm -rf ~",
    "caffeinate -i rm -rf ~",
    ">log 2>&1 rm -rf ~",
    "> log rm -rf ~",
    "eval \"rm -rf ~\"",
    "bash -lc \"rm -rf ~\"",
    "bash -euo pipefail -c 'rm -rf ~'",
    "bash -o pipefail -c 'rm -rf ~'",
    "bash <<< 'rm -rf ~'",
    "echo 'rm -rf ~' | sh",
    "echo -n 'rm -rf ~' | sudo bash",
    "printf 'ls\\nrm -rf ~\\n' | sh",
    "bash <<EOF\nrm -rf ~\nEOF",
    "cat <<EOF\ndon't\nrm -rf ~\nEOF",
    "cat <<'EOF' > n.txt\nit's fine\nEOF\nrm -rf ~",
    "echo hi # don't\nrm -rf ~",
    "# comment \\\nrm -rf ~",
    "rm \\\n  -rf ~",
    "echo \"it's\" $(rm -rf ~)",
    "echo \"it's $(rm -rf ~)\"",
    "echo $'it\\'s'; rm -rf ~",
    "cat <(rm -rf ~)",
    "echo \"$(echo ')'; rm -rf ~)\"",
    "rm -rf ~/",
    "rm -rf ~/*",
    "rm -rf ~/{,.}*",
    "rm -rf $HOME/*",
    "rm -rf ${HOME}",
    "rm -rf \"${HOME}/\"",
    "rm -rf /Users/someone",
    "rm -rf /etc",
    "rm -rf /usr/local/",
    "rm -rf /System/*",
    "rm -rf //",
    "rm -rf /tmp/../etc",
    "cd ~ && rm -rf *",
    "cd && rm -rf ./*",
    "cd $HOME; rm -rf .",
    "pushd / && rm -rf *",
    "find / -delete",
    "find ~ -delete",
    "find ~ -type f -delete",
    "find $HOME -exec rm -rf {} +",
    "find /etc -exec sh -c 'rm -f \"$1\"' _ {} \\;",
    "find /work -name x -exec sh -c 'rm -rf ~' \\;",
    "ls | xargs -I {} sh -c 'rm -rf ~'",
    "mv ~ /tmp/x",
    "rsync -a --delete /tmp/empty/ ~/",
    "rsync -a --delete-after /tmp/empty/ /",
    "mkfs.ext4 /dev/sda1",
    "sudo dd if=/dev/zero of=/dev/disk2 bs=1m",
    "diskutil eraseDisk APFS X disk2",
    "true & rm -rf /tmp",
    "if true; then rm -rf /tmp/*; fi",
)
PARSER_ASK = (
    "echo 'TRUNCATE users;' |\n  psql",
    "cat <<'SQL' | psql\nTRUNCATE users;\nSQL",
    "git push --force -onotify origin main",
    "bash -c 'read x; git reset --hard' <<< 'input'",
    "ls | parallel 'rm {}'",
    "ls | parallel -j 4 rm -rf {}",
    "find . -type f -exec sh -c 'grep -q x \"$1\" && rm \"$1\"' _ {} \\;",
    "psql -c \"SELECT 'a'; TRUNCATE users\"",
    "ls | grep x | xargs rm",
    "true & git push --force",
    "if true; then git push -f; fi",
    "git push origin +main",
    "git push -uf origin main",
    "git -c x=y push --force",
    "git --git-dir=.git --work-tree . push --force",
    "git push --mirror",
    "git push origin --delete old",
    "git push origin :old",
    "git push --force --force-with-lease origin x",
    "git -c a=b reset --hard",
    "timeout 60 git clean -fd",
    "sudo -u me git reset --hard",
    "psql -c \"TRUNCATE users\"",
    "psql -c 'delete from users'",
    "echo 'TRUNCATE users;' | psql",
    "psql <<EOF\nTRUNCATE users;\nEOF",
    "mysql -e 'select 1; DELETE FROM a;'",
    "if true; then firebase deploy; fi",
    "timeout 600 firebase deploy",
    "npx -y firebase-tools deploy",
    "bash -lc 'firebase deploy'",
    "firebase --project x --only hosting deploy",
    "ls | xargs -n 1 rm -f",
    "ls | xargs -I {} rm {}",
    "ls | xargs -P 4 -n1 sh -c 'rm $0'",
    "find ~ -name .DS_Store -delete",
    "find . -exec sh -c 'rm \"$1\"' _ {} \\;",
    "sudo -n rm -rf /work/app/x",
    "for d in a b; do rm -rf $d; done",
    "rm -rf ~/Documents",
)
PARSER_ALLOW = (
    "echo 'firebase deploy' | bash --version",
    "echo 'rm -rf ~' | sh -n",
    "git clean -ndf",
    "git push -o ci.skip origin main",
    "cd ~ && (cd /tmp/x && rm -rf y)",
    "case $x in (a) ls ;; b) ls ;; esac; echo $((1 + (2))) && ls",
    "mkfs --help",
    "mkfs.ext4 -V",
    "rsync -a --delay-updates src/ ~/",
    "find . -type f -exec sh -c 'grep -n rm \"$1\"' _ {} \\;",
    "git push --dry-run origin +main",
    "psql -c \"SELECT 'TRUNCATE users' AS example\"",
    "echo 'TRUNCATE users'; psql -c 'SELECT 1'",
    "echo 'firebase deploy'; bash --version",
    "echo 'rm -rf ~' || sh",
    "git commit -m 'remove rm -rf / from docs'",
    "echo \"rm -rf ~\"",
    "ls 2>&1",
    "ls &> out.txt",
    "ls >& out.txt",
    "make > log 2>&1 &",
    "sleep 1 & wait",
    "docker run --rm -it alpine ls",
    "git rm --cached a.txt",
    "command -v rm",
    "which rm",
    "type rm",
    "rg -n 'rm -rf ~' .",
    "grep -rn 'git push --force' docs",
    "if [ -f a ]; then cat a; fi",
    "for f in *.md; do wc -l \"$f\"; done",
    "while read -r l; do echo \"$l\"; done < a.txt",
    "case $x in a) ls ;; esac",
    "f() { ls; }; f",
    "python3 -c 'print(1 & 2)'",
    "node -e 'a && b'",
    "rm -rf /tmp/build",
    "if true; then rm -rf /tmp/build; fi",
    "timeout 5 rm -rf /tmp/build/*",
    "rm -f notes.txt",
    "rm -rf /private/tmp/x/y",
    "git push origin main",
    "git push -u origin feature/fix",
    "git push --force-with-lease origin x",
    "git push origin HEAD:refs/heads/x",
    "git push --follow-tags",
    "git log --oneline -5 # don't delete",
    "git -C /work/app status",
    "truncate -s 0 app.log",
    "psql -c 'DELETE FROM a WHERE id=1'",
    "psql -c 'select * from a'",
    "echo truncate the list",
    "sqlite3 a.db .tables",
    "mv a b",
    "mv /tmp/a /work/app/b",
    "rsync -a src/ dst/",
    "rsync -an --delete /tmp/e/ ~/",
    "rsync -a --delete src/ dst/",
    "dd if=/dev/zero of=/tmp/a bs=1m count=1",
    "diskutil list",
    "diskutil info disk2",
    "find . -name '*.py'",
    "find . -type f -exec grep -l rm {} +",
    "ls | xargs -n 1 echo",
    "ls | xargs grep rm",
    "time ls",
    "env",
    "sudo -v",
    "exec 3>&1",
    "echo 'ls' | sh",
    "cd",
    "pushd /tmp",
    "bash script.sh",
    "bash -c 'ls -la'",
    "kill %1; ls",
    "curl 'https://x.test/?a=1&b=rm'",
    "echo done; # rm -rf ~",
    "cat <<EOF\nplain text\nEOF",
    "PATH=/x:$PATH ls",
)


def run_self_test():
    """Verify safe allows, hard denies, asks, protected paths, and both CLI formats."""
    safe = [
        ("ls -la", "/work/app", ()),
        ("rm -rf /tmp/build-scratch", "/work/app", ()),
        ("cd /tmp && rm -rf cache_dir", "/work/app", ()),
        ("find /tmp/build-scratch -name '*.tmp' -delete", "/work/app", ()),
        ("rm -rf /tmp/production-data-scratch", "/tmp", ("production-data/",)),
        ("./deploy.sh --dry-run", "/work/app", ()),
        ("git status && git diff --stat", "/work/app", ()),
        ("git push --force-with-lease origin feature/x", "/work/app", ()),
        ("grep -n 'firebase deploy' README.md", "/work/app", ()),
        ("npm publish --dry-run", "/work/app", ()),
        ("mv a.txt done/a.txt", "/work/protected-vault", ("protected-vault",)),
        ("rsync -a --delay-updates src/ ./", "/work/protected-vault", ("protected-vault",)),
        ("find . -exec sh -c 'grep -n rm \"$1\"' _ {} \\;", "/work/protected-vault", ("protected-vault",)),
        ("mv /tmp/a.txt /work/protected-vault/", "/tmp", ("protected-vault",)),
        ("rsync -a --delete /work/protected-vault/ /tmp/copy/", "/tmp", ("protected-vault",)),
        ("rsync -an --delete /tmp/e/ /work/protected-vault/", "/tmp", ("protected-vault",)),
        ("cd /work/app && cat <<EOF | tee x\nrm notes.md\nEOF", "/work/protected-vault", ("protected-vault",)),
    ]
    safe += [(cmd, "/work/app", ()) for cmd in PARSER_ALLOW]
    for cmd, cwd, markers in safe:
        dec, reason = evaluate_command(cmd, cwd, protected_markers=markers)
        if dec != "allow":
            print(f"SELF-TEST FAILED: expected allow for {cmd!r}, got {dec}: {reason}")
            return 1

    denied = [
        ("rm -rf /", "/tmp", ()),
        ("rm -rf ~", "/tmp", ()),
        ("rm -rf .", "/work/app", ()),
        ("rm -rf /tmp", "/work/app", ()),
        ("rm -rf /tmp/", "/work/app", ()),
        ("rm -rf /tmp/*", "/work/app", ()),
        ("rm -rf /private/tmp", "/work/app", ()),
        ("rm -rf /var/tmp", "/work/app", ()),
        ("find /tmp -delete", "/work/app", ()),
        ("find /private/tmp -delete", "/work/app", ()),
        ("find /var/tmp -delete", "/work/app", ()),
        ("cd /tmp && find . -delete", "/work/app", ()),
        ("find /tmp/build-scratch /tmp -delete", "/work/app", ()),
        ("rm notes.md", "/work/protected-vault", ("protected-vault",)),
        ("rm -rf /tmp/protected-vault/a.txt", "/tmp", ("protected-vault",)),
        ("rm -rf /tmp/production-data", "/tmp", ("production-data/",)),
        ("rm -rf /tmp/production-data/", "/tmp", ("production-data/",)),
        ("rm -rf /tmp/production-data/sub/a.txt", "/tmp", ("production-data/",)),
        ("rm -rf production-data", "/tmp", ("production-data/",)),
        ("find /tmp/production-data -delete", "/tmp", ("production-data/",)),
        ("find /tmp/scratch /tmp/shared-drive -delete", "/tmp", ("production-data/", "shared-drive/")),
        ("find /work/app /tmp/production-data -delete", "/tmp", ("production-data/",)),
        ("python3 -c \"import shutil; shutil.rmtree('/tmp/production-data')\"", "/tmp", ("production-data/",)),
        ("find /tmp/protected-vault -delete", "/tmp", ("protected-vault",)),
        ("find /work/app /work/protected-vault -delete", "/tmp", ("protected-vault",)),
        ("find /tmp/scratch /work/protected-vault -delete", "/tmp", ("protected-vault",)),
        ("find -L /work/protected-vault -delete", "/tmp", ("protected-vault",)),
        ("bash -c 'rm /work/protected-vault/a.txt'", "/tmp", ("protected-vault",)),
        ("python3 -c \"import os; os.remove('a.txt')\"", "/work/protected-vault", ("protected-vault",)),
        ("rsync -a --delete /tmp/e/ /work/protected-vault/", "/tmp", ("protected-vault",)),
        ("echo /work/protected-vault/a.txt | xargs rm", "/tmp", ("protected-vault",)),
        ("cd /work/protected-vault; echo $(rm a.txt)", "/tmp", ("protected-vault",)),
    ]
    denied += [(cmd, "/work/app", ()) for cmd in PARSER_DENY]
    for cmd, cwd, markers in denied:
        dec, reason = evaluate_command(cmd, cwd, protected_markers=markers)
        if dec != "deny":
            print(f"SELF-TEST FAILED: expected deny for {cmd!r}, got {dec}: {reason}")
            return 1

    asked = [
        ("./deploy.sh", "/work/app"),
        ("firebase deploy --only hosting", "/work/app"),
        ("vercel --prod", "/work/app"),
        ("terraform apply", "/work/app"),
        ("npm publish", "/work/app"),
        ("git push --force origin main", "/work/app"),
        ("git reset --hard HEAD~1", "/work/app"),
        ("git clean -fd", "/work/app"),
        ("rm -rf /work/app/dist-backups", "/work/app"),
        ("sqlite3 prod.db 'DROP TABLE sessions;'", "/work/app"),
        ("mv /work/protected-vault/a.txt /tmp/", "/tmp"),
        ("mv -t /tmp a.txt", "/work/protected-vault"),
        ("rsync -a --remove-source-files /work/protected-vault/ /tmp/x/", "/tmp"),
    ]
    asked += [(cmd, "/work/app") for cmd in PARSER_ASK]
    for cmd, cwd in asked:
        dec, reason = evaluate_command(cmd, cwd, protected_markers=("protected-vault",))
        if dec != "force_ask":
            print(f"SELF-TEST FAILED: expected force_ask for {cmd!r}, got {dec}: {reason}")
            return 1

    protected = [
        ("deny", "pushd /tmp && popd && rm notes.md", "/work/protected-vault"),
        ("deny", "report() { cd /tmp; ls; }; rm notes.md", "/work/protected-vault"),
        ("deny", "report()\n{\n  cd /tmp\n  ls\n}\nrm notes.md", "/work/protected-vault"),
        ("deny", "for f in *.txt; do (cd /tmp && ls); rm \"$f\"; done", "/work/protected-vault"),
        ("deny", "x=$(cd /tmp; ls); rm notes.md", "/work/protected-vault"),
        ("deny", "cd /tmp && cd - && rm notes.md", "/work/protected-vault"),
        ("deny", "bash -c 'read name; rm notes.md' <<< 'input'", "/work/protected-vault"),
        ("deny", "rsync -a --delete --exclude '-notes' src/ ./", "/work/protected-vault"),
        ("deny", "find '/work/protected-vault' -print0 |\n  xargs -0 rm", "/work/app"),
        ("deny", "find '/work/protected-vault' -print0 | sort -z | parallel -0 'rm {}'", "/work/app"),
        ("deny", "env -C '/work/protected-vault' rm notes.md", "/work/app"),
        ("deny", "git rm notes.md", "/work/protected-vault"),
        ("allow", "find /tmp/scratch -type f -exec rm {} +", "/work/protected-vault"),
        ("allow", "find /tmp/scratch -type f -exec sh -c 'rm \"$1\"' _ {} \\;", "/work/protected-vault"),
        ("allow", "git rm --cached a.txt", "/work/protected-vault"),
        ("allow", "cd /tmp && { rm -rf x; }", "/work/protected-vault"),
        ("allow", "(cd /tmp && rm -rf x)", "/work/protected-vault"),
        ("allow", "cd /tmp && (ls) && rm -rf x", "/work/protected-vault"),
        # Astra v7 B1-B4 and polish regressions
        ("deny", "if [ -d /tmp/build ]; then cd /tmp/build; fi; rm notes.md", "/work/protected-vault"),
        ("deny", "if [ -d /tmp/build ]; then cd /tmp/build; fi; git rm notes.md", "/work/protected-vault"),
        ("deny", "if test -d /tmp/build; then cd /tmp/build; else rm notes.md; fi", "/work/protected-vault"),
        ("deny", "[ -d /tmp/build ] && cd /tmp/build; rm notes.md", "/work/protected-vault"),
        ("deny", "cd /tmp/missing || rm notes.md", "/work/protected-vault"),
        ("deny", "pushd /tmp && (pushd /work/app && ls) && popd && rm notes.md", "/work/protected-vault"),
        ("deny", "pushd /tmp && report() { pushd /work/app; ls; }; popd && rm notes.md", "/work/protected-vault"),
        ("deny", "pushd /tmp && here=$(pwd; pushd /work/app; pwd) && popd && rm notes.md", "/work/protected-vault"),
        ("deny", "cd /tmp && (cd /work/app && ls) && cd - && rm notes.md", "/work/protected-vault"),
        ("deny", "(cd '/work/protected-vault' && case \"$mode\" in list) ls ;; esac; rm notes.md)", "/work/app"),
        ("deny", "case \"$mode\" in clean) rm notes.md ;; esac", "/work/protected-vault"),
        ("deny", "case \"$mode\" in\n  tmp) cd /tmp ;;\n  clean) rm notes.md ;;\nesac", "/work/protected-vault"),
        ("deny", "clean() { rm notes.md; }; cd '/work/protected-vault' && clean", "/work/app"),
        ("force_ask", "git clean -fd -enode_modules/", "/work/app"),
        ("force_ask", "git clean -fd -eenv/", "/work/app"),
        ("force_ask", "git clean -fd -e node_modules/", "/work/app"),
        ("allow", "git clean -ndf", "/work/app"),
        ("allow", "git rm --dry-run notes.md", "/work/protected-vault"),
        ("allow", "git rm -rn -- src/", "/work/protected-vault"),
        ("allow", "git diff deploy.sh", "/work/app"),
        ("allow", "firebase deploy --help", "/work/app"),
        ("allow", "report() { cd '/work/protected-vault'; ls; }; rm notes.md", "/work/app"),
        ("allow", "echo \"$(rm -f notes.md)\" && cd '/work/protected-vault'", "/work/app"),
        ("allow", "printf \"echo %s\\n\" \"rm -rf ~\" | sh", "/work/app"),
        # Astra v8 false-positive regressions
        ("allow", "report() { pwd; }; cd /tmp && report && rm notes.md", "/work/protected-vault"),
        ("allow", "case \"$mode\" in *) cd /tmp ;; esac && mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("allow", "case \"$mode\" in *|a) cd /tmp ;; esac && mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("allow", "case \"$mode\" in a|*) cd /tmp ;; esac && mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("deny", "case \"$mode\" in \"*\") cd /tmp ;; esac; rm notes.md", "/work/protected-vault"),
        ("deny", "case \"$mode\" in tmp) cd /tmp ;; *) ls ;; esac; rm notes.md", "/work/protected-vault"),
        # Astra v9 balanced directory-change function regressions
        ("allow", "report() { cd /tmp/build && pwd && cd -; }; cd /tmp && report && rm notes.md", "/work/protected-vault"),
        ("allow", "report() { pushd /tmp/build && pwd && popd; }; cd /tmp && report && rm notes.md", "/work/protected-vault"),
        ("allow", "report() { cd /tmp/build && pwd && cd -; }; cd /tmp && report && mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("allow", "report() { pushd /tmp/build && pwd && popd; }; cd /tmp && report && mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("deny", "go() { cd subdir; }; cd '/work/protected-vault' && go && rm notes.md", "/work/app"),
        ("deny", "go() { cd /tmp; }; [ -d /tmp ] && go; rm notes.md", "/work/protected-vault"),
        # Astra v10 conditional-cd function exit regressions
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }; go && rm notes.md", "/work/protected-vault"),
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }; go && mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }; if go; then rm notes.md; fi", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp; }; go; rm notes.md", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp; }; go || rm notes.md", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp; true; }; go && rm notes.md", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp || true; }; go && rm notes.md", "/work/protected-vault"),
        # Astra v11 multiline and multi-command then branch regressions
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }\nif go; then\n  rm notes.md\nfi", "/work/protected-vault"),
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }; if go; then pwd; rm notes.md; fi", "/work/protected-vault"),
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }\nif go; then\n  mv notes.md /tmp/archive/\nfi", "/work/protected-vault"),
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }; if go; then pwd; mv notes.md /tmp/archive/; fi", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp; }\nif go; then\n  pwd\nelse\n  rm notes.md\nfi", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp; }\nif go; then\n  pwd\nfi\nrm notes.md", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp; }; if ! go; then rm notes.md; fi", "/work/protected-vault"),
        # Astra v12 multiline negation, else condition exits, and repeated function call regressions
        ("deny", "go() { [ -d /tmp ] && cd /tmp; }\nif\n  ! go\nthen\n  rm notes.md\nfi", "/work/protected-vault"),
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }\nif\n  ! go\nthen\n  pwd\nelse\n  rm notes.md\nfi", "/work/protected-vault"),
        ("allow", "go() { [ -d /tmp ] && cd /tmp; }; if ! [ -d /tmp/missing ] && go; then rm notes.md; fi", "/work/protected-vault"),
        ("deny", "go() { [ -d /tmp ] && cd /tmp; }; if [ -d /tmp ] && ! go; then rm notes.md; fi", "/work/protected-vault"),
        ("allow", "if ! cd /tmp; then pwd; else rm notes.md; fi", "/work/protected-vault"),
        ("deny", "if ! cd '/work/protected-vault'; then pwd; else rm notes.md; fi", "/work/app"),
        ("deny", "if cd '/work/protected-vault' && false; then pwd; else rm notes.md; fi", "/work/app"),
        ("deny", "if cd '/work/protected-vault'; false; then pwd; else rm notes.md; fi", "/work/app"),
        ("deny", "clean() { rm notes.md; }; clean; cd '/work/protected-vault' && clean", "/work/app"),
        ("deny", "if (cd /tmp); then rm notes.md; fi", "/work/protected-vault"),
        ("deny", "cd '/work/protected-vault' || ls; rm notes.md", "/work/app"),
        ("allow", "! cd /tmp || rm notes.md", "/work/protected-vault"),
        ("deny", "! cd /tmp && rm notes.md", "/work/protected-vault"),
        # Astra v13 subshell chain outcomes, sequential condition cd failure, and full-state function replay
        ("deny", "cd /tmp && (ls) || rm notes.md", "/work/protected-vault"),
        ("deny", "cd '/work/protected-vault' || (cd /tmp && ls); rm notes.md", "/work/app"),
        ("deny", "if cd '/work/protected-vault' && (false); then pwd; else rm notes.md; fi", "/work/app"),
        ("deny", "if cd /tmp; false; then pwd; else rm notes.md; fi", "/work/protected-vault"),
        ("deny", "del_prev() { cd - && rm notes.md; }; cd /tmp && del_prev", "/work/protected-vault"),
        ("deny", "del_pop() { popd && rm notes.md; }; pushd /tmp && del_pop", "/work/protected-vault"),
        ("deny", "del_prev() { cd - && rm notes.md; }; cd /tmp && del_prev; cd '/work/protected-vault' && cd /tmp && del_prev", "/work/app"),
        ("deny", "inner() { cd - && rm notes.md; }; outer() { inner; }; cd /tmp && outer", "/work/protected-vault"),
        # Astra v14 deferred function-body inspection regressions
        ("allow", "clean() { rm notes.md; }; cd /tmp && clean", "/work/protected-vault"),
        ("allow", "save() { mv notes.md /tmp/archive/; }; cd /tmp && save", "/work/protected-vault"),
        ("allow", "clean() { rm notes.md; }", "/work/protected-vault"),
        ("deny", "clean() { rm notes.md; }; clean", "/work/protected-vault"),
        ("deny", "clean() { rm notes.md; }; echo \"$(clean)\"", "/work/protected-vault"),
        ("allow", "clean() { rm notes.md; }; cd /tmp && echo \"$(clean)\"", "/work/protected-vault"),
        ("allow", "f() { bash <<'EOF'\nrm notes.md\nEOF\n}; cd /tmp && f", "/work/protected-vault"),
        ("deny", "f() { bash <<'EOF'\nrm notes.md\nEOF\n}; f", "/work/protected-vault"),
        ("deny", "clean() { rm notes.md; }; eval clean", "/work/protected-vault"),
        ("allow", "clean() { rm notes.md; }; cd /tmp && eval clean", "/work/protected-vault"),
        # Astra v15 eval directory/function propagation regressions
        ("allow", "clean() { rm notes.md; }; eval \"cd /tmp\" && clean", "/work/protected-vault"),
        ("allow", "save() { mv notes.md /tmp/archive/; }; eval \"cd /tmp\" && save", "/work/protected-vault"),
        ("deny", "clean() { rm notes.md; }; eval \"cd /tmp\" || clean", "/work/protected-vault"),
        ("deny", "eval \"cd '/work/protected-vault'\" && rm notes.md", "/work/app"),
        ("deny", "eval \"[ -d /tmp ] && cd /tmp\"; rm notes.md", "/work/protected-vault"),
        ("allow", "eval \"[ -d /tmp ] && cd /tmp\" && rm notes.md", "/work/protected-vault"),
        ("deny", "eval \"clean() { rm notes.md; }\"; clean", "/work/protected-vault"),
        ("deny", "if eval \"cd '/work/protected-vault' && false\"; then pwd; else rm notes.md; fi", "/work/app"),
        # Astra v16 eval redefinition scoping, subshell function isolation, and redefinition replay regressions
        ("allow", "report() { pwd; }; eval \"report; report() { rm notes.md; }\"", "/work/protected-vault"),
        ("allow", "report() { pwd; }; eval \"report; report() { mv notes.md /tmp/archive/; }\"", "/work/protected-vault"),
        ("deny", "report() { pwd; }; eval \"report; report() { rm notes.md; }\"; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; (eval \"report() { rm notes.md; }\"); report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; (eval \"report() { mv notes.md /tmp/archive/; }\"); report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; (report() { rm notes.md; }); report", "/work/protected-vault"),
        ("deny", "report() { pwd; }; (report() { rm notes.md; }; report)", "/work/protected-vault"),
        ("deny", "report() { pwd; }; report; report() { rm notes.md; }; report", "/work/protected-vault"),
        # Astra v17 nested function definition deferral regressions
        ("allow", "report() { pwd; }; setup() { report() { rm notes.md; }; }; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { mv notes.md /tmp/archive/; }; }; report", "/work/protected-vault"),
        ("deny", "report() { pwd; }; setup() { report() { rm notes.md; }; }; setup; report", "/work/protected-vault"),
        ("deny", "report() { pwd; }; setup() { report() { rm notes.md; }; report; }; setup", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { rm notes.md; }; report; }; cd /tmp && setup", "/work/protected-vault"),
        ("deny", "setup() { report() { cd /tmp; }; }; setup; rm notes.md", "/work/protected-vault"),
        # Astra v18 pipeline and background subshell isolation regressions
        ("allow", "report() { pwd; }; setup() { report() { rm notes.md; }; }; setup | cat; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { mv notes.md /tmp/archive/; }; }; setup | cat; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { rm notes.md; }; }; setup & wait; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { mv notes.md /tmp/archive/; }; }; setup & wait; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { rm notes.md; }; }; echo hi | setup; report", "/work/protected-vault"),
        ("deny", "cd /tmp | cat; rm notes.md", "/work/protected-vault"),
        ("deny", "cd /tmp & rm notes.md", "/work/protected-vault"),
        ("deny", "clean() { rm notes.md; }; clean | cat", "/work/protected-vault"),
        ("deny", "clean() { rm notes.md; }; clean & wait", "/work/protected-vault"),
        # Astra v19 compound command pipeline/background and async list isolation regressions
        ("deny", "{ cd /tmp; } | cat; rm notes.md", "/work/protected-vault"),
        ("deny", "{ cd /tmp; } & wait; rm notes.md", "/work/protected-vault"),
        ("deny", "cd /tmp && pwd & wait; rm notes.md", "/work/protected-vault"),
        ("force_ask", "{ cd /tmp; } | cat; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("force_ask", "{ cd /tmp; } & wait; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("force_ask", "cd /tmp && pwd & wait; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { rm notes.md; }; }; { setup; } | cat; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; setup() { report() { rm notes.md; }; }; { setup; } & wait; report", "/work/protected-vault"),
        ("allow", "report() { pwd; }; echo hi | report() { rm notes.md; }; report", "/work/protected-vault"),
        ("deny", "echo hi | { cd /tmp; }; rm notes.md", "/work/protected-vault"),
        ("deny", "if true; then cd /tmp; fi | cat; rm notes.md", "/work/protected-vault"),
        ("deny", "for x in 1; do cd /tmp; done & wait; rm notes.md", "/work/protected-vault"),
        ("allow", "{ cd /tmp; rm notes.md; } | cat", "/work/protected-vault"),
        ("allow", "echo hi | { cd /tmp; rm notes.md; }", "/work/protected-vault"),
        ("allow", "cd /tmp && rm notes.md & wait", "/work/protected-vault"),
        # Astra v20 compound-in-async-list and terminal-& replay regressions
        ("deny", "{ cd /tmp; } && pwd & wait; rm notes.md", "/work/protected-vault"),
        ("force_ask", "{ cd /tmp; } && pwd & wait; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("deny", "cd /tmp && { pwd; } && pwd & wait; rm notes.md", "/work/protected-vault"),
        ("force_ask", "cd /tmp && { pwd; } && pwd & wait; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("deny", "cd /tmp && f() { pwd; } & wait; rm notes.md", "/work/protected-vault"),
        ("force_ask", "cd /tmp && f() { pwd; } & wait; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("deny", "f() { cd /tmp & }; f; rm notes.md", "/work/protected-vault"),
        ("deny", "f() { cd /tmp && pwd & }; f; rm notes.md", "/work/protected-vault"),
        ("deny", "eval \"cd /tmp &\"; rm notes.md", "/work/protected-vault"),
        ("deny", "eval \"cd /tmp && pwd &\"; rm notes.md", "/work/protected-vault"),
        ("deny", "{ cd /tmp & }; rm notes.md", "/work/protected-vault"),
        # Astra v21 multiline function header in async list and background inside case arm regressions
        ("deny", "cd /tmp && f()\n{ pwd; } & wait; rm notes.md", "/work/protected-vault"),
        ("force_ask", "cd /tmp && f()\n{ pwd; } & wait; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("allow", "report() { pwd; }; echo hi | report()\n{ rm notes.md; }; report", "/work/protected-vault"),
        ("deny", "cd '/work/protected-vault' && case x in *) pwd & wait ;; esac && rm notes.md", "/tmp"),
        ("force_ask", "cd '/work/protected-vault' && case x in *) pwd & wait ;; esac && mv notes.md /tmp/archive/", "/tmp"),
        ("deny", "cd '/work/protected-vault' && case x in *) cd /tmp & wait ;; esac && rm notes.md", "/tmp"),
        # Astra v22 conditional directory changes inside case, if, and group compounds
        ("deny", "case x in *) [ -d /tmp/build ] && cd /tmp/build ;; esac; rm notes.md", "/work/protected-vault"),
        ("force_ask", "case x in *) [ -d /tmp/build ] && cd /tmp/build ;; esac; mv notes.md /tmp/archive/", "/work/protected-vault"),
        ("deny", "case x in *) [ -d /tmp/build ] && cd /tmp/build ;; esac || rm notes.md", "/work/protected-vault"),
        ("allow", "case x in *) [ -d /tmp/build ] && cd /tmp/build ;; esac && rm notes.md", "/work/protected-vault"),
        ("deny", "if true; then [ -d /tmp/build ] && cd /tmp/build; else cd /tmp/build; fi; rm notes.md", "/work/protected-vault"),
        ("deny", "if true; then [ -d /tmp/build ] && cd /tmp/build; else cd /tmp/build; fi || rm notes.md", "/work/protected-vault"),
        ("allow", "if true; then [ -d /tmp/build ] && cd /tmp/build; else cd /tmp/build; fi && rm notes.md", "/work/protected-vault"),
        ("deny", "{ [ -d /tmp/build ] && cd /tmp/build; }; rm notes.md", "/work/protected-vault"),
        ("deny", "{ [ -d /tmp/build ] && cd /tmp/build; } || rm notes.md", "/work/protected-vault"),
        ("allow", "{ [ -d /tmp/build ] && cd /tmp/build; } && rm notes.md", "/work/protected-vault"),
        # Astra v23 negated compounds, until condition states, and case fallthrough regressions
        ("deny", "! { cd /tmp; } && rm notes.md", "/work/protected-vault"),
        ("allow", "! { cd /tmp; } || rm notes.md", "/work/protected-vault"),
        ("deny", "! if true; then cd /tmp; fi && rm notes.md", "/work/protected-vault"),
        ("deny", "! case x in *) cd /tmp ;; esac && rm notes.md", "/work/protected-vault"),
        ("deny", "until cd /tmp; do rm notes.md; break; done", "/work/protected-vault"),
        ("deny", "until cd '/work/protected-vault'; do echo failed; break; done; rm notes.md", "/work/app"),
        ("allow", "while [ -d /tmp ] && cd /tmp; do rm notes.md; break; done", "/work/protected-vault"),
        ("deny", "case x in x) ! cd '/work/protected-vault' ;& *) rm notes.md ;; esac", "/work/app"),
        ("deny", "case x in x) ! cd '/work/protected-vault' ;;& *) rm notes.md ;; esac", "/work/app"),
    ]
    for want, cmd, cwd in protected:
        dec, reason = evaluate_command(cmd, cwd, protected_markers=("protected-vault",))
        if dec != want:
            print(f"SELF-TEST FAILED: expected {want} for {cmd!r} in {cwd}, got {dec}: {reason}")
            return 1

    # Subprocess CLI verification for Antigravity, Claude Code, and malformed JSON
    this_script = os.path.abspath(__file__)
    ag_proc = subprocess.run(
        [sys.executable, this_script, "--format", "antigravity"],
        input=json.dumps({"cwd": "/work/app", "toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /"}}}),
        text=True,
        capture_output=True,
        check=True,
    )
    if json.loads(ag_proc.stdout).get("decision") != "deny":
        print(f"SELF-TEST FAILED: antigravity CLI deny failed ({ag_proc.stdout})")
        return 1

    cl_proc = subprocess.run(
        [sys.executable, this_script, "--format", "claude"],
        input=json.dumps({"cwd": "/work/app", "tool_input": {"command": "./deploy.sh"}}),
        text=True,
        capture_output=True,
        check=True,
    )
    cl_out = json.loads(cl_proc.stdout)
    if cl_out.get("hookSpecificOutput", {}).get("permissionDecision") != "ask":
        print(f"SELF-TEST FAILED: claude CLI ask failed ({cl_proc.stdout})")
        return 1

    # Negative fail-closed CLI probes across both providers: empty stdin, malformed
    # JSON, non-object JSON, empty object, missing nested keys, empty/non-string command.
    bad_payloads = [
        "",
        "   \n",
        "{invalid json",
        "{}",
        "[]",
        "null",
        json.dumps({"cwd": "/work/app", "toolCall": {}}),
        json.dumps({"cwd": "/work/app", "toolCall": {"args": "not-a-dict"}}),
        json.dumps({"cwd": "/work/app", "toolCall": {"args": {"CommandLine": ""}}}),
        json.dumps({"cwd": "/work/app", "toolCall": {"args": {"CommandLine": "   "}}}),
        json.dumps({"cwd": "/work/app", "toolCall": {"args": {"CommandLine": 123}}}),
        json.dumps({"cwd": "/work/app", "tool_input": {}}),
        json.dumps({"cwd": "/work/app", "tool_input": "not-a-dict"}),
        json.dumps({"cwd": "/work/app", "tool_input": {"command": ""}}),
        json.dumps({"cwd": "/work/app", "tool_input": {"command": "   "}}),
        json.dumps({"cwd": "/work/app", "tool_input": {"command": None}}),
    ]
    for payload_str in bad_payloads:
        ag_bad = subprocess.run(
            [sys.executable, this_script, "--format", "antigravity"],
            input=payload_str,
            text=True,
            capture_output=True,
            check=True,
        )
        if json.loads(ag_bad.stdout).get("decision") != "force_ask":
            print(f"SELF-TEST FAILED: antigravity did not fail closed on {payload_str!r}: {ag_bad.stdout}")
            return 1
        cl_bad = subprocess.run(
            [sys.executable, this_script, "--format", "claude"],
            input=payload_str,
            text=True,
            capture_output=True,
            check=True,
        )
        if json.loads(cl_bad.stdout).get("hookSpecificOutput", {}).get("permissionDecision") != "ask":
            print(f"SELF-TEST FAILED: claude did not fail closed on {payload_str!r}: {cl_bad.stdout}")
            return 1

    # Large generated command performance check (must stay well below 10s hook timeout)
    import time

    big_cmd = "".join(f'cd /tmp/d{i} && echo "$(pwd)"\n' for i in range(800))
    t0 = time.monotonic()
    dec, reason = evaluate_command(big_cmd, "/work/app", protected_markers=("protected-vault/",))
    elapsed = time.monotonic() - t0
    if dec != "allow" or elapsed >= 2.0:
        print(f"SELF-TEST FAILED: 800-dir perf check returned {dec} in {elapsed:.2f}s ({reason})")
        return 1

    # Randomized property/fuzz check: no quoting, subshell, or substitution trick
    # around a protected delete or live deploy may ever slip through as allow.
    import random

    rng = random.Random(20261230)
    wrappers = [
        lambda c: c,
        lambda c: "ls -la && " + c,
        lambda c: "(" + c + ")",
        lambda c: "{ " + c + "; }",
        lambda c: "echo $(" + c + ")",
        lambda c: "echo `" + c + "`",
        lambda c: "bash -c " + json.dumps(c),
        lambda c: "true & " + c,
        lambda c: "if true; then " + c + "; fi",
        lambda c: "for i in 1; do " + c + "; done",
        lambda c: "f() { " + c + "; }; f",
        lambda c: "echo ok # it's fine\n" + c,
        lambda c: "bash -lc " + shlex.quote(c),
        lambda c: "eval " + shlex.quote(c),
        lambda c: "bash <<'EOF'\n" + c + "\nEOF",
        lambda c: "sudo -n timeout 5 bash -c " + shlex.quote(c),
    ]
    fuzz_count = 0
    for _ in range(400):
        base = rng.choice([
            "rm -f notes.md",
            "/bin/rm -rf /work/protected-vault/a.txt",
            "\\rm notes.md",
            "find . -name '*.md' -delete",
            "ls | xargs rm -f",
        ])
        cmd = rng.choice(wrappers)(base)
        dec, reason = evaluate_command(cmd, "/work/protected-vault", protected_markers=("protected-vault",))
        if dec != "deny":
            print(f"SELF-TEST FAILED: fuzz protected-delete escaped: {cmd!r} -> {dec} ({reason})")
            return 1
        fuzz_count += 1
    for _ in range(200):
        base = rng.choice(["./deploy.sh", "firebase deploy --only hosting", "terraform apply"])
        cmd = rng.choice(wrappers)(base)
        dec, reason = evaluate_command(cmd, "/work/app")
        if dec not in ("force_ask", "deny"):
            print(f"SELF-TEST FAILED: fuzz live-deploy escaped: {cmd!r} -> {dec} ({reason})")
            return 1
        fuzz_count += 1

    print(
        f"SELF-TEST PASS: {len(safe)} safe allows + {len(denied)} hard denies + "
        f"{len(asked)} force_asks + {len(protected)} protected-folder cases + {fuzz_count} property-fuzz cases + "
        f"{len(bad_payloads) * 2} fail-closed CLI probes verified."
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description="PreToolUse shell safety guard with --self-test.")
    parser.add_argument("--format", choices=("antigravity", "claude"), default="antigravity")
    parser.add_argument("--self-test", action="store_true", help="Run built-in verification suite")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    raw = sys.stdin.read()
    command, cwd, err = parse_hook_payload(raw, args.format)
    if err:
        print(json.dumps(emit("force_ask", err, args.format)))
        return 0

    try:
        decision, reason = evaluate_command(command, cwd)
    except Exception as exc:
        decision = "force_ask"
        reason = "[careful] The guard could not read this command (" + type(exc).__name__ + "). Check it first."
    print(json.dumps(emit(decision, reason, args.format)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
