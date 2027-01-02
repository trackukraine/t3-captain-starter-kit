# Mistakes and Lessons Log (`tasks/MISTAKES.md`)

Append-only operational log shared across every AI agent in this project (Claude, Codex, Antigravity, etc.). Read this file before risky releases, history rewrites, or multi-agent automation.

**Hard rule:** Never paste secrets, tokens, API keys, or literal personal email addresses into this log. Describe them generically (for example, "personal email address") and run a redaction check after editing.

## Entry template

Copy this block whenever a mistake wastes time, leaks data, bypasses a check, or happens twice:

```markdown
## YYYY-MM-DD HH:MM TZ: <short title>
- **What happened:** <observable failure>
- **Root cause:** <why it happened, not just the symptom>
- **Shift-Left fix:** <script, hook, config, or template change so it cannot silently recur>
- **Verification:** <command run and exact output>
- **Residual risk / open decision:** <anything still open, or "none">
```

---

## Pre-seeded T3 Code and GitHub gotchas (Day-1 starter lessons)

These 11 entries come from real multi-agent sprints so new workspaces do not hit the same drama:

### 1. Personal email leaked in public git history (web/squash merges)
- **Trap:** Merging a PR in the GitHub UI while email privacy is off stamps your primary account email into the merge commit header. Even if you later rewrite history and force-push `main`, GitHub keeps closed PR `merge_commit_sha` objects reachable server-side.
- **Prevention:**
  1. Turn on GitHub **Settings -> Emails -> Keep my email addresses private** AND **Block command line pushes that expose my email**.
  2. Set a global noreply identity: `git config --global user.email "<id>+<username>@users.noreply.github.com"`.
  3. Install an automatic `.git/hooks/pre-push` hook (`chmod +x`):
     ```sh
     #!/bin/sh
     set -eu
     exec python3 scripts/hygiene_gate.py . --check-git-emails
     ```
     *(In the starter kit repo itself, run `templates/hygiene_gate.py . --allow-custom-placeholders --check-git-emails`.)*
  4. If a private email already leaked through a PR merge on a public repo, rewrite history, refresh release ZIPs, and either ask GitHub Support to purge the cached SHA or delete and recreate the repo fresh (when it has no stars/forks).

### 2. Provider-local memory silos lose context when switching agents
- **Trap:** Saving project rules or debugging notes only in `~/.claude/projects/*/memory/` or `~/.codex/` makes them invisible to other providers inside T3 Code.
- **Prevention:** Keep standing rules in `AGENTS.md`, sprint state and dead ends in `tasks/`, and permanent lessons in `tasks/MISTAKES.md`. Treat provider-local memory as temporary scratch only.

### 3. False-pass checks and masked shell exit codes
- **Trap:** A check script that has never been tested on broken input can pass silently. Running a failing command followed by a succeeding command on a new line without `&&` or `set -euo pipefail` returns exit code `0` and hides the failure.
- **Prevention:** Pair every check script with a `--self-test` mutation suite proving it exits non-zero on real bad input, and start multi-step verification scripts with `set -euo pipefail` (or chain every step with `&&`).

### 4. `claude -p` variadic tool flags swallow positional prompts
- **Trap:** Passing a prompt string after `--allowedTools` or `--disallowedTools` lets the flag parser eat words of the prompt as tool names, running nothing.
- **Prevention:** Always feed prompts to `claude -p` via stdin (`<<'EOF'`) or after an explicit `--` separator.

### 5. `t3_thread_group` inherits the Captain's group on launch
- **Trap:** Newly launched threads inherit the launching Captain thread's sidebar group, so calling `action: "group"` directly returns an error saying the thread is already in another group.
- **Prevention:** Call `t3_thread_group(action="ungroup")` before moving a newly launched thread into its target group.

### 6. Git history check traps (`%x00` vs `%00`, shallow clones, ambient `GIT_DIR`)
- **Trap:** `git log` uses `%x00` for NUL framing while `git for-each-ref` requires `%00`. Shallow clones omit older commits silently, replace refs can hide real identities, and ambient `GIT_DIR` / `GIT_WORK_TREE` variables can redirect a scan.
- **Prevention:** Reuse `scripts/hygiene_gate.py --check-git-emails` (which handles NUL framing, `--no-replace-objects`, shallow-clone refusal, and env scrubbing) and verify changes with `--self-test`.

### 7. Zsh globbing, dual heredocs, and protected-folder safety hooks
- **Trap:** Unquoted `?` or `&` query strings in zsh fail with `no matches found`. Putting two heredocs inside one `&&` chain misaligns stdin. Inline Python file-deletion calls launched from a protected sync-folder CWD can trip safety hooks even when targeting `/tmp`.
- **Prevention:** Quote URLs and API paths in zsh, use at most one heredoc per command, and delete `/tmp` scratch files with explicit shell `rm` commands.

### 8. Check sanctioned automation before punting UI steps to the user
- **Trap:** Asking the user to perform routine clicks manually when an already-configured browser extension or CLI tool can get all the way to the confirmation gate wastes time. Conversely, trying to bypass auth gates breaks security.
- **Prevention:** Exhaust sanctioned automation paths first, and stop cleanly (leaving the page visible, entering nothing) whenever a site prompts for a password, 2FA code, passkey, or CAPTCHA.

### 9. Run cross-model review on small code changes too
- **Trap:** Small helper scripts and security checks hide subtle bypasses (`re.search()` instead of `re.fullmatch()`, empty/wildcard allowlist regexes, quadratic backtracking, missing error checks).
- **Prevention:** Run one fast, read-only review on a distinct model family before shipping code changes (pure prose docs need none).

### 10. Secondary release copies drift and stale branches linger
- **Trap:** Updating a GitHub repo without rebuilding mirrored ZIPs or all-in-one Markdown bundles leaves secondary copies several releases behind. Keeping merged temporary branches makes old commits stick around locally.
- **Prevention:** Rebuild mirrored bundles in the same release command (with byte-for-byte round-trip verification) and delete merged temporary branches once landed.

### 11. Track CLI login expiration warnings early
- **Trap:** Provider CLI sessions expire periodically; ignoring an expiration warning breaks unattended sprint threads mid-run.
- **Prevention:** Whenever a CLI prints an auth-expiry date, record it under open user actions in the sprint state file and renew before the earliest deadline.
