#!/usr/bin/env python3
"""
Shift-left starter gate (hygiene_gate.py).

Zero-dependency Python 3.9+ script demonstrating two rules of deterministic
verification:
  1. Encode repeatable mechanical checks in fast code (not prose reminders).
  2. Include a --self-test mutation mode proving every check exits non-zero on
     synthetic bad input (prevents false-pass gates).

Usage:
  python3 hygiene_gate.py <dir_or_file> [--allow-custom-placeholders] [--no-links] [--check-git-emails] [--allow-email-regex REGEX]
  python3 hygiene_gate.py --self-test
"""

import argparse
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.parse

THIS_SCRIPT = pathlib.Path(__file__).resolve()

TEXT_EXTS = {
    ".md", ".mdx", ".txt", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".json", ".yaml", ".yml", ".toml", ".html", ".css", ".scss", ".sh", ".bash",
    ".zsh", ".go", ".rb", ".rs", ".java", ".kt", ".vue", ".svelte", ".sql",
    ".tf", ".xml", ".csv", ".ini", ".cfg", ".env",
}

SPECIAL_FILENAMES = {
    ".env", "Dockerfile", "Makefile", "Procfile", "Gemfile", "Rakefile",
}

SKIP_DIRS = {
    ".git", "node_modules", ".next", "dist", "build", "__pycache__", ".venv",
    "venv", ".tox", ".mypy_cache", ".pytest_cache",
}

SECRET_PATTERNS = [
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("OpenAI-style key", re.compile(r"\bsk-(?!ant-)[A-Za-z0-9_-]{20,}\b")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}\b")),
    ("GitHub classic PAT", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

PLACEHOLDER_PATTERNS = [
    ("Unresolved team-TODO marker", re.compile(r"\bTO" + r"DO\(team\)", re.IGNORECASE)),
    ("Insert placeholder", re.compile(r"\[" + r"INSERT\b", re.IGNORECASE)),
    ("Customize placeholder", re.compile(r"\[" + r"CUSTOMIZE:", re.IGNORECASE)),
]

SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
INLINE_CODE_RE = re.compile(r"(`+)(?:(?!\1).)*\1")
REF_LINK_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(\S+)")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")

DEFAULT_ALLOWED_GIT_EMAIL_PATTERNS = (
    r"^[^@\s]+@users\.noreply\.github\.com$",
    r"^noreply@github\.com$",
    r"^noreply@anthropic\.com$",
    r"^noreply@openai\.com$",
)
TRAILER_LINE_RE = re.compile(
    r"^[ \t]*(?:Co-authored-by|Signed-off-by|Reviewed-by|Acked-by):[ \t]*(.*)$",
    re.IGNORECASE,
)
ANGLE_EMAIL_RE = re.compile(r"<([^>\s]+)>")
BARE_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_GIT_OVERRIDE_ENV_VARS = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_PREFIX", "GIT_REPLACE_REF_BASE",
)


def _clean_git_env():
    env = os.environ.copy()
    for key in _GIT_OVERRIDE_ENV_VARS:
        env.pop(key, None)
    return env


def _extract_trailer_emails(body: str):
    """Extract every angle-bracketed or bare email from commit trailer lines in O(N)."""
    found = []
    for line in body.splitlines():
        m = TRAILER_LINE_RE.match(line)
        if not m:
            continue
        value = m.group(1)
        extracted = False
        for addr in ANGLE_EMAIL_RE.findall(value):
            found.append(addr)
            extracted = True
        without_angles = ANGLE_EMAIL_RE.sub(" ", value)
        for addr in BARE_EMAIL_RE.findall(without_angles):
            found.append(addr)
            extracted = True
        if not extracted and "@" in value:
            found.append(value.strip())
    return found


def _run_git(args, env):
    try:
        return subprocess.run(
            ["git"] + list(args),
            capture_output=True, text=True, encoding="utf-8", errors="surrogateescape", env=env,
        ), None
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)


def scan_git_emails(target: pathlib.Path, extra_allow_patterns=None):
    """Scan all locally reachable git commits, trailers, and tags for non-noreply emails."""
    raw_patterns = list(DEFAULT_ALLOWED_GIT_EMAIL_PATTERNS) + list(extra_allow_patterns or [])
    allowed = []
    for pat in raw_patterns:
        if not pat:
            return ["GIT EMAIL CHECK FAILED: empty --allow-email-regex is not allowed"]
        try:
            rx = re.compile(pat, re.IGNORECASE)
        except (re.error, OverflowError) as exc:
            return [f"GIT EMAIL CHECK FAILED: invalid --allow-email-regex ({exc})"]
        if rx.fullmatch(""):
            return [f"GIT EMAIL CHECK FAILED: --allow-email-regex must not match empty string: {pat!r}"]
        allowed.append(rx)

    git_env = _clean_git_env()
    cwd = target.parent if target.is_file() else target
    top, err = _run_git(["-C", str(cwd), "rev-parse", "--show-toplevel"], git_env)
    if err:
        return [f"GIT EMAIL CHECK FAILED: could not run git ({err})"]
    if top.returncode != 0:
        detail = (top.stderr or top.stdout or "not a git repository").strip()
        return [f"GIT EMAIL CHECK FAILED: {detail}"]

    repo_root = pathlib.Path(top.stdout.rstrip("\r\n"))

    shallow, err = _run_git(["-C", str(repo_root), "rev-parse", "--is-shallow-repository"], git_env)
    if err:
        return [f"GIT EMAIL CHECK FAILED: could not run git ({err})"]
    if shallow.returncode != 0:
        detail = (shallow.stderr or shallow.stdout or "shallow check failed").strip()
        return [f"GIT EMAIL CHECK FAILED: {detail}"]
    if shallow.stdout.strip().lower() == "true":
        return ["GIT EMAIL CHECK FAILED: shallow repository omits older history"]

    log_proc, err = _run_git(
        ["--no-replace-objects", "-C", str(repo_root), "log", "--all", "--format=%H%x00%ae%x00%ce%x00%B%x00"],
        git_env,
    )
    if err:
        return [f"GIT EMAIL CHECK FAILED: could not run git ({err})"]
    if log_proc.returncode != 0:
        detail = (log_proc.stderr or log_proc.stdout or "git log failed").strip()
        return [f"GIT EMAIL CHECK FAILED: {detail}"]

    def _is_allowed(email: str) -> bool:
        return any(rx.fullmatch(email) for rx in allowed)

    findings = []
    seen = set()

    def _record(role: str, ref: str, email: str):
        cleaned = email.strip().strip("<>").strip()
        if not cleaned or _is_allowed(cleaned):
            return
        key = (role, ref, cleaned.lower())
        if key in seen:
            return
        seen.add(key)
        findings.append(f"GIT EMAIL LEAK ({role} in {ref}): {cleaned}")

    tokens = log_proc.stdout.split("\x00")
    # Strip trailing empty token after final NUL terminator (git adds a newline between commits).
    if tokens and tokens[-1] in ("", "\n", "\r\n"):
        tokens.pop()
    if len(tokens) % 4 != 0:
        return ["GIT EMAIL CHECK FAILED: malformed git log output"]

    for i in range(0, len(tokens), 4):
        sha = tokens[i].lstrip("\r\n").strip()
        author_email = tokens[i + 1]
        committer_email = tokens[i + 2]
        body = tokens[i + 3]
        if not sha:
            findings.append("GIT EMAIL CHECK FAILED: missing commit sha in git log output")
            continue
        short_sha = sha[:7]
        _record("author", short_sha, author_email)
        _record("committer", short_sha, committer_email)
        for trailer_email in _extract_trailer_emails(body):
            _record("trailer", short_sha, trailer_email)

    tag_proc, err = _run_git(
        [
            "--no-replace-objects", "-C", str(repo_root),
            "for-each-ref", "--format=%(objecttype)%00%(refname)%00%(taggeremail)", "refs/tags",
        ],
        git_env,
    )
    if err:
        return findings + [f"GIT EMAIL CHECK FAILED: could not run git ({err})"]
    if tag_proc.returncode != 0:
        detail = (tag_proc.stderr or tag_proc.stdout or "git for-each-ref failed").strip()
        return findings + [f"GIT EMAIL CHECK FAILED: {detail}"]

    for line in tag_proc.stdout.splitlines():
        if not line:
            continue
        parts = line.split("\x00")
        if len(parts) != 3:
            findings.append(f"GIT EMAIL CHECK FAILED: malformed tag record ({line!r})")
            continue
        obj_type, refname, tagger_email = parts
        if obj_type == "tag":
            if not tagger_email.strip().strip("<>").strip():
                findings.append(f"GIT EMAIL CHECK FAILED: annotated tag missing tagger identity ({refname.strip()})")
            else:
                _record("tagger", refname.strip(), tagger_email)

    return findings


def is_scannable_file(path: pathlib.Path) -> bool:
    name = path.name
    if name in SPECIAL_FILENAMES or name.startswith(".env."):
        return True
    return path.suffix.lower() in TEXT_EXTS


def walk_targets(target: pathlib.Path):
    """Yield (path, broken_symlink_error_or_None) with pruned dirs and symlink cycle guard."""
    if target.is_symlink() and not target.exists():
        yield target, "BROKEN SYMLINK"
        return
    if target.is_file():
        if is_scannable_file(target):
            yield target, None
        return

    visited_dirs = set()
    try:
        st = os.stat(target)
        visited_dirs.add((st.st_dev, st.st_ino))
    except OSError:
        yield target, "UNREADABLE DIRECTORY"
        return

    walk_errors = []

    def _on_walk_error(exc):
        walk_errors.append(exc)

    for dirpath, dirnames, filenames in os.walk(target, followlinks=True, onerror=_on_walk_error):
        while walk_errors:
            exc = walk_errors.pop(0)
            err_path = pathlib.Path(exc.filename) if getattr(exc, "filename", None) else pathlib.Path(dirpath)
            yield err_path, f"UNREADABLE DIRECTORY ({exc})"

        cur = pathlib.Path(dirpath)
        kept_dirs = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS:
                continue
            dpath = cur / d
            if dpath.is_symlink() and not dpath.exists():
                yield dpath, "BROKEN SYMLINK"
                continue
            try:
                dst = os.stat(dpath)
            except OSError as exc:
                yield dpath, f"UNREADABLE DIRECTORY ({exc})"
                continue
            key = (dst.st_dev, dst.st_ino)
            if key in visited_dirs:
                continue
            visited_dirs.add(key)
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = cur / fname
            if fpath.is_symlink() and not fpath.exists():
                yield fpath, "BROKEN SYMLINK"
                continue
            if is_scannable_file(fpath):
                yield fpath, None

    while walk_errors:
        exc = walk_errors.pop(0)
        err_path = pathlib.Path(exc.filename) if getattr(exc, "filename", None) else target
        yield err_path, f"UNREADABLE DIRECTORY ({exc})"


def extract_markdown_hrefs(line: str):
    """Extract link destinations from a non-code markdown line, handling titles and balanced parens."""
    # Strip inline code spans so `[a](./missing)` inside backticks does not false-trigger.
    clean = INLINE_CODE_RE.sub("", line)
    hrefs = []

    ref_m = REF_LINK_RE.match(clean)
    if ref_m:
        hrefs.append(ref_m.group(1).strip("<>"))

    i = 0
    n = len(clean)
    while i < n:
        idx = clean.find("](", i)
        if idx == -1:
            break
        j = idx + 2
        while j < n and clean[j] in " \t":
            j += 1
        if j >= n:
            break
        if clean[j] == "<":
            end = clean.find(">", j + 1)
            if end != -1:
                hrefs.append(clean[j + 1 : end].strip())
                i = end + 1
                continue
        depth = 0
        start = j
        while j < n:
            ch = clean[j]
            if ch == "\\" and j + 1 < n:
                j += 2
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            elif ch in " \t" and depth == 0:
                # Title begins (e.g. `./a.md "Title"`): stop destination here.
                break
            j += 1
        dest = clean[start:j].strip()
        if dest:
            hrefs.append(dest)
        i = j + 1
    return hrefs


def check_file(path: pathlib.Path, root: pathlib.Path, allow_custom: bool, check_links: bool):
    findings = []
    try:
        rel = path.relative_to(root) if path != root else pathlib.Path(path.name)
    except ValueError:
        rel = path

    try:
        path.resolve()
    except RuntimeError:
        findings.append(f"{rel}: SYMLINK LOOP")
        return findings

    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        findings.append(f"{rel}: NON-UTF8 TEXT FILE (refusing silent skip)")
        return findings
    except OSError as exc:
        findings.append(f"{rel}: UNREADABLE FILE ({exc})")
        return findings

    # Scan every file (including this script itself; test fixtures are assembled dynamically).
    for label, rx in SECRET_PATTERNS:
        for m in rx.finditer(text):
            line_no = text.count("\n", 0, m.start()) + 1
            findings.append(f"{rel}:{line_no}: SECRET LEAK ({label})")

    for label, rx in PLACEHOLDER_PATTERNS:
        if allow_custom and label == "Customize placeholder":
            continue
        for m in rx.finditer(text):
            line_no = text.count("\n", 0, m.start()) + 1
            findings.append(f"{rel}:{line_no}: PLACEHOLDER ({label})")

    for m in re.finditer("\u2014", text):
        line_no = text.count("\n", 0, m.start()) + 1
        findings.append(f"{rel}:{line_no}: EM-DASH (U+2014)")

    if check_links and path.suffix.lower() in {".md", ".mdx"}:
        fence_char = None
        fence_len = 0
        prev_blank = True
        in_indented_code = False
        for line_no, line in enumerate(text.splitlines(), start=1):
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            if fence_char is None:
                fm = re.match(r"^(`{3,}|~{3,})", stripped)
                if fm and indent <= 3:
                    fence_char = fm.group(1)[0]
                    fence_len = len(fm.group(1))
                    prev_blank = False
                    in_indented_code = False
                    continue
                if not line.strip():
                    prev_blank = True
                    continue
                is_indented = indent >= 4 or line.startswith("\t")
                if is_indented and not LIST_ITEM_RE.match(line) and (prev_blank or in_indented_code):
                    in_indented_code = True
                    prev_blank = False
                    continue
                in_indented_code = False
                prev_blank = False
            else:
                if indent <= 3 and re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", stripped):
                    fence_char = None
                    fence_len = 0
                    prev_blank = False
                continue

            for href in extract_markdown_hrefs(line):
                if not href or href.startswith("#") or SCHEME_RE.match(href):
                    continue
                target_part = href.split("#", 1)[0].split("?", 1)[0]
                if not target_part or target_part.startswith("/"):
                    continue
                decoded = urllib.parse.unquote(target_part)
                try:
                    resolved = (path.parent / decoded).resolve()
                except RuntimeError:
                    findings.append(f"{rel}:{line_no}: BROKEN RELATIVE LINK (symlink loop: {href})")
                    continue
                if not resolved.exists():
                    findings.append(f"{rel}:{line_no}: BROKEN RELATIVE LINK ({href})")

    return findings


def run_scan(target: pathlib.Path, allow_custom: bool = False, check_links: bool = True):
    all_findings = []
    scanned = 0
    for path, err in walk_targets(target):
        try:
            rel = path.relative_to(target) if path != target else pathlib.Path(path.name)
        except ValueError:
            rel = path
        if err:
            all_findings.append(f"{rel}: {err}")
            continue
        scanned += 1
        all_findings.extend(check_file(path, target, allow_custom=allow_custom, check_links=check_links))
    if scanned == 0 and not all_findings:
        return [f"NO SCANNABLE FILES FOUND under {target} (refusing silent pass)"], 0
    return all_findings, scanned


def run_self_test():
    """Mutation self-test: verify every rule, edge case, and non-zero CLI exit."""
    # Construct synthetic test strings dynamically so scanning another copy of this
    # script never triggers false hits on its own test fixtures.
    fault_cases = [
        ("anthropic_secret", "a.md", "k = " + "sk-ant-" + "abc123456789012345678901\n", "Anthropic API key"),
        ("openai_secret", "a.md", "k = " + "sk-" + "abc123456789012345678901234\n", "OpenAI-style key"),
        ("stripe_secret", ".env", "STRIPE=" + "sk_live_" + "1234567890abcdef1234\n", "Stripe live key"),
        ("gh_classic", "a.py", "tok = '" + "ghp_" + "1234567890abcdefghij1234'\n", "GitHub classic PAT"),
        ("gh_fine", "a.py", "tok = '" + "github_pat_" + "1234567890abcdefghij'\n", "GitHub fine-grained PAT"),
        ("aws_key", "a.yaml", "key: " + "AKIA" + "IOSFODNN7EXAMPLE\n", "AWS access key"),
        ("slack_tok", "a.txt", "xoxb-" + "1234567890-abcdefghij\n", "Slack token"),
        ("priv_key", "a.txt", "-----BEGIN RSA " + "PRIVATE KEY-----\n", "Private key block"),
        ("todo_team", "a.md", "Fix later: " + "TODO" + "(team) wire auth\n", "Unresolved team-TODO marker"),
        ("insert_ph", "a.md", "[" + "INSERT link here]\n", "Insert placeholder"),
        ("custom_ph", "a.md", "[" + "CUSTOMIZE: repo]\n", "Customize placeholder"),
        ("em_dash", "a.md", "Clean prose " + "\u2014" + " no em dashes.\n", "EM-DASH"),
        ("broken_link", "a.md", "See [missing](./does-not-exist.md).\n", "BROKEN RELATIVE LINK"),
        ("broken_nested_list_link", "a.md", "- Outer\n    - Inner [missing](./nested-miss.md)\n", "BROKEN RELATIVE LINK"),
        ("broken_ref_link", "a.md", "[x]: ./nope.md\n", "BROKEN RELATIVE LINK"),
    ]

    with tempfile.TemporaryDirectory(prefix="hygiene-selftest-") as tmp:
        tmp_path = pathlib.Path(tmp)

        # 1. Empty directory must refuse silent pass
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        ef, _ = run_scan(empty_dir)
        if not any("NO SCANNABLE FILES FOUND" in x for x in ef):
            print(f"SELF-TEST FAILED: empty dir silently passed ({ef})")
            return 1

        # 2. Every synthetic fault must trigger
        for name, fname, body, expected in fault_cases:
            cdir = tmp_path / name
            cdir.mkdir()
            (cdir / fname).write_text(body, encoding="utf-8")
            findings, _ = run_scan(cdir)
            if not any(expected in x for x in findings):
                print(f"SELF-TEST FAILED: '{name}' missed '{expected}' (got {findings})")
                return 1

        # 3. Non-UTF8 file must not silently skip
        bin_dir = tmp_path / "non_utf8"
        bin_dir.mkdir()
        (bin_dir / "bad.txt").write_bytes(b"\xff\xfe\x80\x81")
        bf, _ = run_scan(bin_dir)
        if not any("NON-UTF8" in x for x in bf):
            print(f"SELF-TEST FAILED: non-UTF8 file silently skipped ({bf})")
            return 1

        # 4. Symlinked directory traversal + broken symlink + symlink loop safety
        #    (on Windows without Developer Mode, symlink creation requires privilege;
        #    skip cleanly and disclose untested coverage instead of crashing)
        sym_dir = tmp_path / "symlinks"
        sym_dir.mkdir()
        ext_dir = tmp_path / "external_skill"
        ext_dir.mkdir()
        (ext_dir / "leak.md").write_text("Bad \u2014 dash\n", encoding="utf-8")
        symlink_status = "symlinks/loops"
        try:
            os.symlink(ext_dir, sym_dir / "linked_skill")
            os.symlink(tmp_path / "nonexistent_target", sym_dir / "dangling.md")
            os.symlink(sym_dir, sym_dir / "loop")
        except (OSError, NotImplementedError) as exc:
            symlink_status = f"symlinks/loops SKIPPED (OS symlink privilege unavailable: {exc})"
        else:
            sf, _ = run_scan(sym_dir)
            if not (any("EM-DASH" in x for x in sf) and any("BROKEN SYMLINK" in x for x in sf)):
                print(f"SELF-TEST FAILED: symlink checks failed ({sf})")
                return 1

        # 4b. Unreadable subdirectory must fail loudly via os.walk onerror callback
        unreadable_status = "unreadable-dir guard"
        perm_root = tmp_path / "perm_check"
        perm_root.mkdir()
        (perm_root / "ok.md").write_text("Clean file.\n", encoding="utf-8")
        blocked_sub = perm_root / "blocked"
        blocked_sub.mkdir()
        (blocked_sub / "hidden.md").write_text("Hidden.\n", encoding="utf-8")
        try:
            os.chmod(blocked_sub, 0)
            still_readable = False
            try:
                os.listdir(blocked_sub)
                still_readable = True
            except PermissionError:
                still_readable = False
            if still_readable:
                unreadable_status = "unreadable-dir guard SKIPPED (privileged/non-POSIX chmod)"
            else:
                pf, _ = run_scan(perm_root)
                if not any("UNREADABLE DIRECTORY" in x for x in pf):
                    print(f"SELF-TEST FAILED: unreadable subdirectory silently skipped ({pf})")
                    return 1
        except OSError as exc:
            unreadable_status = f"unreadable-dir guard SKIPPED ({exc})"
        finally:
            try:
                os.chmod(blocked_sub, 0o700)
            except OSError:
                pass

        # 5. Clean fixture with edge cases that must NOT false-trigger
        clean_dir = tmp_path / "clean"
        clean_dir.mkdir()
        (clean_dir / "file (1).md").write_text("# Target\n", encoding="utf-8")
        (clean_dir / "normal.py").write_text("# TODO(alice): optimize later\n", encoding="utf-8")
        (clean_dir / "index.md").write_text(
            "See [spaced](./file%20(1).md \"Title\"), [scheme](vscode://open), "
            "`[inline](./nope.md)`.\n\n"
            "~~~md\n[fenced](./nope.md)\n~~~\n\n"
            "    [indented](./nope.md)\n\n"
            "[ok-ref]: ./file%20(1).md\n",
            encoding="utf-8",
        )
        cf, ccount = run_scan(clean_dir)
        if cf or ccount != 3:
            print(f"SELF-TEST FAILED: clean fixture failed ({cf}, count={ccount})")
            return 1

        # 6. Subprocess CLI checks: verify actual non-zero exit on fault and 0 on clean
        bad_proc = subprocess.run(
            [sys.executable, str(THIS_SCRIPT), str(tmp_path / "em_dash")],
            capture_output=True, text=True,
        )
        if bad_proc.returncode == 0:
            print("SELF-TEST FAILED: CLI returned 0 on faulty directory!")
            return 1
        ok_proc = subprocess.run(
            [sys.executable, str(THIS_SCRIPT), str(clean_dir)],
            capture_output=True, text=True,
        )
        if ok_proc.returncode != 0:
            print(f"SELF-TEST FAILED: CLI returned {ok_proc.returncode} on clean dir: {ok_proc.stdout}")
            return 1

        # 7. Hermetic git-email history checks (--check-git-emails)
        git_env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(tmp_path),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
        }

        def _make_git_repo(name: str, author_email: str, msg: str, tag_email=None, committer_email=None, light_tag=False):
            rdir = tmp_path / name
            rdir.mkdir()
            (rdir / "ok.md").write_text("Clean.\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(rdir), "init", "-q"], env=git_env, check=True)
            subprocess.run(["git", "-C", str(rdir), "add", "ok.md"], env=git_env, check=True)
            c_env = dict(git_env)
            c_env["GIT_AUTHOR_NAME"] = "Test"
            c_env["GIT_AUTHOR_EMAIL"] = author_email
            c_env["GIT_COMMITTER_NAME"] = "Committer"
            c_env["GIT_COMMITTER_EMAIL"] = committer_email or author_email
            subprocess.run(
                ["git", "-C", str(rdir), "commit", "-q", "-m", msg],
                env=c_env, check=True,
            )
            if light_tag:
                subprocess.run(["git", "-C", str(rdir), "tag", "v0.0.1"], env=git_env, check=True)
            if tag_email:
                subprocess.run(
                    [
                        "git", "-C", str(rdir),
                        "-c", "user.name=Tagger",
                        "-c", f"user.email={tag_email}",
                        "tag", "-a", "v0.1.0", "-m", "Release",
                    ],
                    env=git_env, check=True,
                )
            return rdir

        # 7a. Non-git dir fails loudly (no silent pass)
        ng_findings = scan_git_emails(clean_dir)
        if not any("GIT EMAIL CHECK FAILED" in x for x in ng_findings):
            print(f"SELF-TEST FAILED: non-git dir silently passed ({ng_findings})")
            return 1

        # 7b. Clean noreply repo with lightweight tag passes (also ignores contaminated GIT_DIR)
        git_clean = _make_git_repo("git_clean", "bot@users.noreply.github.com", "Clean commit", light_tag=True)
        dirty_env = dict(git_env)
        dirty_env["GIT_DIR"] = str(tmp_path / "nonexistent-git-dir")
        gc_proc = subprocess.run(
            [sys.executable, str(THIS_SCRIPT), str(git_clean), "--check-git-emails"],
            capture_output=True, text=True, env=dirty_env,
        )
        if gc_proc.returncode != 0:
            print(f"SELF-TEST FAILED: clean git repo failed: {gc_proc.stdout}{gc_proc.stderr}")
            return 1

        # 7c. Personal author email fails
        git_bad_author = _make_git_repo("git_bad_author", "alice@example.com", "Bad author")
        ga_proc = subprocess.run(
            [sys.executable, str(THIS_SCRIPT), str(git_bad_author), "--check-git-emails"],
            capture_output=True, text=True, env=git_env,
        )
        if ga_proc.returncode == 0 or "GIT EMAIL LEAK (author" not in ga_proc.stdout:
            print(f"SELF-TEST FAILED: bad author email missed: {ga_proc.stdout}{ga_proc.stderr}")
            return 1

        # 7d. Committer-only leak fails even with clean author
        git_bad_committer = _make_git_repo(
            "git_bad_committer",
            "bot@users.noreply.github.com",
            "Bad committer",
            committer_email="committer@example.com",
        )
        gcm_findings = scan_git_emails(git_bad_committer)
        if not any("GIT EMAIL LEAK (committer" in x and "committer@example.com" in x for x in gcm_findings):
            print(f"SELF-TEST FAILED: committer-only leak missed ({gcm_findings})")
            return 1

        # 7e. Multi-address and bare trailer email leaks caught even with clean author/committer
        git_bad_trailer = _make_git_repo(
            "git_bad_trailer",
            "bot@users.noreply.github.com",
            "Clean header\n\nReviewed-by: A <a@example.com> B <noreply@github.com>\nCo-authored-by: bare@example.com\n",
        )
        gt_findings = scan_git_emails(git_bad_trailer)
        if not (
            any("a@example.com" in x for x in gt_findings)
            and any("bare@example.com" in x for x in gt_findings)
        ):
            print(f"SELF-TEST FAILED: trailer email leak(s) missed ({gt_findings})")
            return 1

        # 7f. Annotated tagger email leak caught
        git_bad_tag = _make_git_repo(
            "git_bad_tag",
            "bot@users.noreply.github.com",
            "Clean commit",
            tag_email="carol@example.com",
        )
        gtag_findings = scan_git_emails(git_bad_tag)
        if not any("GIT EMAIL LEAK (tagger" in x and "carol@example.com" in x for x in gtag_findings):
            print(f"SELF-TEST FAILED: tagger email leak missed ({gtag_findings})")
            return 1

        # 7g. Explicit --allow-email-regex uses fullmatch (suffix attack rejected; exact match passes)
        suffix_findings = scan_git_emails(
            _make_git_repo("git_suffix", "evil@example.com.attacker.test", "Suffix attack"),
            extra_allow_patterns=[r"example\.com"],
        )
        if not any("evil@example.com.attacker.test" in x for x in suffix_findings):
            print(f"SELF-TEST FAILED: allowlist suffix attack bypassed ({suffix_findings})")
            return 1
        empty_rx_findings = scan_git_emails(git_clean, extra_allow_patterns=[""])
        if not any("GIT EMAIL CHECK FAILED" in x for x in empty_rx_findings):
            print(f"SELF-TEST FAILED: empty allow regex accepted ({empty_rx_findings})")
            return 1
        match_empty_findings = scan_git_emails(git_clean, extra_allow_patterns=[".*"])
        if not any("GIT EMAIL CHECK FAILED" in x for x in match_empty_findings):
            print(f"SELF-TEST FAILED: wildcard empty-matching regex accepted ({match_empty_findings})")
            return 1
        allow_proc = subprocess.run(
            [
                sys.executable, str(THIS_SCRIPT), str(git_bad_author),
                "--check-git-emails", "--allow-email-regex", r"^alice@example\.com$",
            ],
            capture_output=True, text=True, env=git_env,
        )
        if allow_proc.returncode != 0:
            print(f"SELF-TEST FAILED: allow-email-regex failed: {allow_proc.stdout}{allow_proc.stderr}")
            return 1

        # 7h. Shallow clone refused (no silent pass on truncated history)
        git_shallow = tmp_path / "git_shallow"
        subprocess.run(
            ["git", "clone", "-q", "--depth", "1", f"file://{git_clean}", str(git_shallow)],
            env=git_env, check=True,
        )
        sh_findings = scan_git_emails(git_shallow)
        if not any("shallow repository" in x for x in sh_findings):
            print(f"SELF-TEST FAILED: shallow repo silently passed ({sh_findings})")
            return 1

        git_checks_count = 8

    print(
        f"SELF-TEST PASS: {len(fault_cases)} fault mutations + non-UTF8 + {symlink_status} + "
        f"{unreadable_status} + empty-dir guard + clean edge-case fixture + "
        f"{git_checks_count} git-email checks + CLI exit codes all verified."
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description="Shift-left starter hygiene gate with --self-test.")
    parser.add_argument("target", nargs="?", help="Directory or file to scan")
    parser.add_argument("--self-test", action="store_true", help="Run mutation self-tests proving checks catch faults")
    parser.add_argument("--allow-custom-placeholders", action="store_true", help="Allow template customize markers")
    parser.add_argument("--no-links", action="store_true", help="Skip relative markdown link checks")
    parser.add_argument("--check-git-emails", action="store_true", help="Scan all git commits, trailers, and tags for non-noreply emails")
    parser.add_argument("--allow-email-regex", action="append", default=[], help="Extra allowed email regex (requires --check-git-emails)")
    args = parser.parse_args()

    if args.self_test:
        if args.target or args.allow_email_regex:
            parser.error("Do not pass a target path or --allow-email-regex together with --self-test.")
        sys.exit(run_self_test())

    if args.allow_email_regex and not args.check_git_emails:
        parser.error("--allow-email-regex requires --check-git-emails.")

    if not args.target:
        parser.error("Provide a target path or pass --self-test.")

    target = pathlib.Path(args.target).resolve()
    if not target.exists():
        print(f"FAIL: target does not exist: {target}")
        sys.exit(1)

    findings, count = run_scan(target, allow_custom=args.allow_custom_placeholders, check_links=not args.no_links)
    git_note = ""
    if args.check_git_emails:
        findings.extend(scan_git_emails(target, extra_allow_patterns=args.allow_email_regex))
        git_note = " + git emails"
    if findings:
        print(f"FAIL: {len(findings)} issue(s) across {count} file(s){git_note}:")
        for item in findings:
            print(f"  - {item}")
        sys.exit(1)

    print(f"PASS: 0 issues across {count} file(s){git_note}.")
    sys.exit(0)


if __name__ == "__main__":
    main()
