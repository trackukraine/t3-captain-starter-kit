#!/usr/bin/env python3
"""
Shift-left starter gate (hygiene_gate.py).

Zero-dependency Python 3.9+ script demonstrating two rules of deterministic
verification:
  1. Encode repeatable mechanical checks in fast code (not prose reminders).
  2. Include a --self-test mutation mode proving every check exits non-zero on
     synthetic bad input (prevents false-pass gates).

Usage:
  python3 hygiene_gate.py <dir_or_file> [--allow-custom-placeholders] [--no-links]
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

    print(
        f"SELF-TEST PASS: {len(fault_cases)} fault mutations + non-UTF8 + {symlink_status} + "
        f"{unreadable_status} + empty-dir guard + clean edge-case fixture + CLI exit codes all verified."
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description="Shift-left starter hygiene gate with --self-test.")
    parser.add_argument("target", nargs="?", help="Directory or file to scan")
    parser.add_argument("--self-test", action="store_true", help="Run mutation self-tests proving checks catch faults")
    parser.add_argument("--allow-custom-placeholders", action="store_true", help="Allow template customize markers")
    parser.add_argument("--no-links", action="store_true", help="Skip relative markdown link checks")
    args = parser.parse_args()

    if args.self_test:
        if args.target:
            parser.error("Do not pass a target path together with --self-test.")
        sys.exit(run_self_test())

    if not args.target:
        parser.error("Provide a target path or pass --self-test.")

    target = pathlib.Path(args.target).resolve()
    if not target.exists():
        print(f"FAIL: target does not exist: {target}")
        sys.exit(1)

    findings, count = run_scan(target, allow_custom=args.allow_custom_placeholders, check_links=not args.no_links)
    if findings:
        print(f"FAIL: {len(findings)} issue(s) across {count} file(s):")
        for item in findings:
            print(f"  - {item}")
        sys.exit(1)

    print(f"PASS: 0 issues across {count} file(s).")
    sys.exit(0)


if __name__ == "__main__":
    main()
