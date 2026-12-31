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
  - deny: catastrophic filesystem wipes and deletes targeting configured
    protected paths (protected markers take precedence over /tmp exemptions).
  - force_ask (Antigravity) / ask (Claude Code): recursive force deletes
    outside /tmp, force-pushes, hard resets, destructive SQL, live deploys,
    and missing/malformed hook payloads (fails closed to ask).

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

DELETE_CMDS = frozenset({"rm", "rmdir", "unlink", "trash", "srm"})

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


def _split_segments(cmd):
    """Split shell command on ;, &&, ||, |, newline outside quotes."""
    segments = []
    buf = []
    in_single = False
    in_double = False
    escaped = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\" and not in_single:
            buf.append(ch)
            escaped = True
            i += 1
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            i += 1
            continue
        if not in_single and not in_double:
            if ch in (";", "\n"):
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                i += 1
                continue
            if ch in ("&", "|"):
                if i + 1 < n and cmd[i + 1] == ch:
                    seg = "".join(buf).strip()
                    if seg:
                        segments.append(seg)
                    buf = []
                    i += 2
                    continue
                if ch == "|":
                    seg = "".join(buf).strip()
                    if seg:
                        segments.append(seg)
                    buf = []
                    i += 1
                    continue
        buf.append(ch)
        i += 1
    seg = "".join(buf).strip()
    if seg:
        segments.append(seg)
    return segments


def _tokenize(seg):
    cleaned_seg = seg.strip()
    while len(cleaned_seg) >= 2 and (
        (cleaned_seg[0] == "(" and cleaned_seg[-1] == ")")
        or (cleaned_seg[0] == "{" and cleaned_seg[-1] == "}")
    ):
        cleaned_seg = cleaned_seg[1:-1].strip()
    cleaned_seg = cleaned_seg.lstrip("({").rstrip(")}").strip()
    try:
        tokens = shlex.split(cleaned_seg)
    except ValueError:
        tokens = cleaned_seg.split()
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            idx += 1
            continue
        if tok in ("env", "command", "sudo", "nohup", "time", "!"):
            idx += 1
            continue
        break
    return tokens[idx:]


def _extract_command_substitutions(cmd):
    """Extract inner commands from $(...) and backtick `...` substitutions."""
    subs = []
    i = 0
    n = len(cmd)
    in_single = False
    while i < n:
        ch = cmd[i]
        if ch == "\\" and not in_single and i + 1 < n:
            i += 2
            continue
        if ch == "'":
            in_single = not in_single
            i += 1
            continue
        if not in_single and ch == "$" and i + 1 < n and cmd[i + 1] == "(":
            depth = 1
            j = i + 2
            while j < n and depth > 0:
                if cmd[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if cmd[j] == "(":
                    depth += 1
                elif cmd[j] == ")":
                    depth -= 1
                j += 1
            inner = cmd[i + 2 : j - 1].strip() if depth == 0 else cmd[i + 2 :].strip()
            if inner:
                subs.append(inner)
            i = j
            continue
        if not in_single and ch == "`":
            j = i + 1
            while j < n:
                if cmd[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if cmd[j] == "`":
                    break
                j += 1
            inner = cmd[i + 1 : j].strip()
            if inner:
                subs.append(inner)
            i = j + 1
            continue
        i += 1
    return subs


def _resolve_target(target, current_dir):
    raw = (target or "").replace("\\", "/")
    if raw.startswith("~") and (len(raw) == 1 or raw[1] == "/"):
        expanded = os.path.expanduser(raw).replace("\\", "/")
    else:
        expanded = raw
    if _is_abs_path(expanded):
        return _norm_posix(expanded)
    if current_dir:
        base = current_dir.replace("\\", "/").rstrip("/")
        return _norm_posix(base + "/" + expanded)
    return _norm_posix(expanded)


def _strip_quotes(text):
    return text.strip().strip("'\"")


def _check_delete(tokens, current_dir, protected_markers):
    cmd_name = _basename(tokens[0])

    if cmd_name == "find":
        has_delete = "-delete" in tokens[1:]
        has_exec_rm = any(
            tokens[i] in ("-exec", "-execdir") and _basename(tokens[i + 1]) in DELETE_CMDS
            for i in range(1, len(tokens) - 1)
        )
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
                if _is_safe_tmp(cleaned) or _is_safe_tmp(resolved):
                    continue
                if worst is None:
                    worst = (
                        "force_ask",
                        "[careful] find -delete / -exec rm outside /tmp requires confirmation: " + root,
                    )
            return worst
        return None

    if cmd_name == "xargs":
        for tok in tokens[1:]:
            if tok.startswith("-"):
                continue
            if _basename(tok) in DELETE_CMDS:
                if _is_protected_path(current_dir, protected_markers) or any(
                    _is_protected_path(t, protected_markers) for t in tokens[1:]
                ):
                    return ("deny", "[careful] Blocked xargs delete targeting protected path.")
                return ("force_ask", "[careful] xargs delete requires confirmation.")
            break
        return None

    if cmd_name not in DELETE_CMDS:
        return None
    flags = set()
    targets = []
    end_of_opts = False
    for arg in tokens[1:]:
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

    has_dry_run = any(t in ("--dry-run", "-n", "--help", "-h") for t in tokens)
    for tok in tokens[:3]:
        base = _basename(tok)
        if base in deploy_scripts and not has_dry_run:
            return (
                "force_ask",
                "[careful] Live deploy script (" + base + " without --dry-run) requires approval.",
            )

    sub = tokens[1:5]
    if cmd_name == "firebase" and "deploy" in sub:
        return ("force_ask", "[careful] Live firebase deploy requires approval.")
    if cmd_name == "npx" and "firebase" in sub and "deploy" in tokens[1:6]:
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


def _check_git(tokens):
    cmd_name = _basename(tokens[0])
    if cmd_name != "git":
        return None

    subcmd = None
    idx = 1
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "-C" and idx + 1 < len(tokens):
            idx += 2
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        subcmd = tok
        break

    rest = tokens[idx + 1 :] if subcmd else []
    if subcmd == "push":
        has_force = any(t in ("-f", "--force") for t in rest)
        has_lease = any(t.startswith("--force-with-lease") for t in rest)
        if has_force and not has_lease:
            return ("force_ask", "[careful] git push --force can overwrite remote history. Confirm first.")
    if subcmd == "reset" and "--hard" in rest:
        return ("force_ask", "[careful] git reset --hard discards uncommitted work. Confirm first.")
    if subcmd == "clean" and any(re.match(r"^-[a-zA-Z]*f", t) or t == "--force" for t in rest):
        return ("force_ask", "[careful] git clean -f permanently deletes untracked files. Confirm first.")
    return None


def _check_sql(tokens, seg):
    cmd_name = _basename(tokens[0])
    if cmd_name in READONLY_PREFIX_CMDS:
        return None
    if re.search(r"\b(DROP\s+(TABLE|DATABASE)|TRUNCATE\s+TABLE)\b", seg, re.IGNORECASE):
        return ("force_ask", "[careful] Destructive SQL statement (DROP/TRUNCATE) requires confirmation.")
    return None


def evaluate_command(
    command,
    cwd="",
    protected_markers=PROTECTED_PATH_MARKERS,
    deploy_scripts=DEPLOY_SCRIPT_NAMES,
    _depth=0,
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

    for sub in _extract_command_substitutions(command):
        sub_res = evaluate_command(
            sub,
            current_dir,
            protected_markers=protected_markers,
            deploy_scripts=deploy_scripts,
            _depth=_depth + 1,
        )
        if rank[sub_res[0]] > rank[best[0]]:
            best = sub_res
            if best[0] == "deny":
                return best

    for seg in _split_segments(command):
        tokens = _tokenize(seg)
        if not tokens:
            continue

        if tokens[0] == "cd" and len(tokens) >= 2:
            target_dir = _strip_quotes(tokens[1])
            if target_dir and target_dir != "-":
                current_dir = _resolve_target(target_dir, current_dir)
            continue

        cmd_base = _basename(tokens[0])
        if cmd_base in ("bash", "sh", "zsh") and "-c" in tokens:
            c_idx = tokens.index("-c")
            if c_idx + 1 < len(tokens):
                nested = evaluate_command(
                    tokens[c_idx + 1],
                    current_dir,
                    protected_markers=protected_markers,
                    deploy_scripts=deploy_scripts,
                    _depth=_depth + 1,
                )
                if rank[nested[0]] > rank[best[0]]:
                    best = nested
                    if best[0] == "deny":
                        return best

        checks = (
            _check_delete(tokens, current_dir, protected_markers),
            _check_inline_delete(seg, current_dir, protected_markers),
            _check_deploy(tokens, seg, deploy_scripts),
            _check_git(tokens),
            _check_sql(tokens, seg),
        )
        for result in checks:
            if result and rank[result[0]] > rank[best[0]]:
                best = result
                if best[0] == "deny":
                    return best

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
    ]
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
    ]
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
    ]
    for cmd, cwd in asked:
        dec, reason = evaluate_command(cmd, cwd)
        if dec != "force_ask":
            print(f"SELF-TEST FAILED: expected force_ask for {cmd!r}, got {dec}: {reason}")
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
    ]
    fuzz_count = 0
    for _ in range(120):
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
    for _ in range(60):
        base = rng.choice(["./deploy.sh", "firebase deploy --only hosting", "terraform apply"])
        cmd = rng.choice(wrappers)(base)
        dec, reason = evaluate_command(cmd, "/work/app")
        if dec not in ("force_ask", "deny"):
            print(f"SELF-TEST FAILED: fuzz live-deploy escaped: {cmd!r} -> {dec} ({reason})")
            return 1
        fuzz_count += 1

    print(
        f"SELF-TEST PASS: {len(safe)} safe allows + {len(denied)} hard denies + "
        f"{len(asked)} force_asks + {fuzz_count} property-fuzz cases + "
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

    decision, reason = evaluate_command(command, cwd)
    print(json.dumps(emit(decision, reason, args.format)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
