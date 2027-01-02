# Project agent rules (`AGENTS.md`)

Single source of truth for every AI agent working in this repository (Claude, Codex, Antigravity, etc.). Keep this file short and focused on judgment, paths, commands, and guardrails. Move repeatable mechanical checks into scripts and tests instead of adding prose here.

## 1. Repository map and lock roots

Use repo-relative paths here so committing `AGENTS.md` never leaks local usernames or machine paths.

- Default branch: `[CUSTOMIZE: main]`
- Key directories:
  - `[CUSTOMIZE: src/ - application code]`
  - `[CUSTOMIZE: tests/ - automated checks]`
  - `[CUSTOMIZE: scripts/ - build, lint, hygiene_gate.py, and optional careful_guard.py PreToolUse hook]`
  - `tasks/` - sprint state files, wave specs, audit reports, and `MISTAKES.md` (append-only mistake and lesson log)
- Writer lock roots (1 writer per root unless using git worktrees):
  - `[CUSTOMIZE: . (primary repo root)]`
  - `[CUSTOMIZE: docs/ or sibling build root if separate]`
- Shared live targets (1 release or push at a time):
  - `[CUSTOMIZE: production hosting / main branch / shared database]`
- Installed skills: `.agents/skills/` (mirrored to `.claude/skills/` for Claude Code, or global per provider table).

## 2. Standard commands (run before handing back)

- Install / setup: `[CUSTOMIZE: npm install]`
- Fast lint / typecheck: `[CUSTOMIZE: npm run lint && npm run typecheck]`
- Tests: `[CUSTOMIZE: npm test]`
- Hygiene gate: `python3 scripts/hygiene_gate.py .`
- Public git-history email check (before public pushes/releases; scans all locally reachable refs): `python3 scripts/hygiene_gate.py . --check-git-emails`
- Dry-run build / verify (default, touches nothing live): `[CUSTOMIZE: npm run build]`
- Live deploy (human approval required; tie to reviewed build ID): `[CUSTOMIZE: ./deploy.sh --deploy <build-id>]`

## 3. Hard guardrails (never violate without explicit approval)

1. **No unapproved production actions:** never run live deploys, publish packages, run destructive migrations, or push/force-push to protected branches without approval.
2. **No silent deletions:** do not delete user files, database rows, or backups unless explicitly requested.
3. **No secrets in chat, code, or git:** never print, commit, or hardcode API keys, tokens, or credentials. Use T3 Code's `request_secret` or environment variables.
4. **Verify before claiming done:** run the build, lint, and test commands and report exit status and outputs. If a check was not run, write `not run`.
5. **Scope discipline:** change only the files owned by your current task. Never bundle unrelated refactors or a second batch into the same thread.

## 4. Multi-agent workflow

- One thread, one bounded task. Persist sprint state in `tasks/` and rotate coordinator threads around ~15 turns, ~100 tool calls, or first compaction.
- **Shared repo memory (never provider-only):** keep standing rules and project memory in the repo (`AGENTS.md`, `tasks/`), never only in provider-local directories (`~/.claude/projects/*/memory/`, `~/.codex/`), so switching between Claude, Codex, and Antigravity never drops context.
- **Commit-anchored notes and dead ends:** before starting, read the active state file in `tasks/` and recent commits (`git log -n 10 --oneline`). Update the state file after each milestone or commit (not only at session end), including what already failed so the next agent does not repeat dead ends. Record repeatable traps, leaks, or failed checks in `tasks/MISTAKES.md` (never paste secrets or personal emails). If a note and the code or commits disagree, trust the code and fix the note.
- Use deterministic scripts for mechanical checks and fast subagents for read-only searches.
- **Three-tier review before shipping or merging:** pure docs PRs (`docs/**` or prose-only markdown) need no cross-model review; small code PRs (scripts, tests, build/check tooling, config) get one fast, read-only review on a distinct model family (`delegate_task`); major releases and critical deploy, write, or security guards get the full 5-lens and 6-false-pass-trap adversarial audit. If only one provider is enabled (for example, Codex-only), use a fresh read-only review thread with zero builder history and explicitly label the verdict `single-provider review (reduced independence)`.
- Shift left: when the same mechanical mistake happens twice, encode it in a test or script with `--self-test` and remove the prose reminder. When editing skills or `AGENTS.md`, follow `writing-for-agents/SKILL.md`.

## 5. Sidebar thread groups (optional, T3 Code turn 1)

On the first turn of a new top-level T3 Code thread (skip subagents and delegates), group it with `t3_thread_group` (`action: "group"`) using the exact `id`, `name`, and `icon` below so matching threads share one group. Replace the placeholder UUIDs once with generated UUIDs (`uuidgen`):

| Area | `group` object for `t3_thread_group` |
|---|---|
| Engineering / builds | `{"id":"[CUSTOMIZE: uuid-1]","name":"Engineering","icon":{"kind":"lucide","name":"code","color":"blue"}}` |
| Research / specs | `{"id":"[CUSTOMIZE: uuid-2]","name":"Research","icon":{"kind":"lucide","name":"file-text","color":"green"}}` |
| Coordination / Captain | `{"id":"[CUSTOMIZE: uuid-3]","name":"Coordination","icon":{"kind":"lucide","name":"compass","color":"amber"}}` |
| Tools / skills | `{"id":"[CUSTOMIZE: uuid-4]","name":"Tools","icon":{"kind":"lucide","name":"wrench","color":"teal"}}` |

## 6. Output style

- Plain, concise English. No filler, slogans, or em-dashes.
- In chat replies, link files you created, edited, or cited by absolute path so they open in T3 Code; inside committed repo files, keep links repo-relative.
- `[CUSTOMIZE: add any project-specific coding, writing, or UI rules here]`
