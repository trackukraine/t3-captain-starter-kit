# T3 Code field guide

The core T3 mechanics that keep multi-agent work calm, cheap on quota, and out of each other's way.

## 1. Threads, subagents, and git worktrees

| Tool | When to use it |
|---|---|
| `t3_thread_launch` | One bounded milestone or workstream visible in your sidebar. Set `notifyOnCompletion: true` so the first run wakes your Captain when done. Omit `message` to create an idle thread. |
| Native subagent | Quick, read-only file searches or inventories inside a task thread on a fast model. |
| `delegate_task` | Cross-model adversarial review on a different model family, 2-model stuck-bug diagnosis, or an isolated background task. Call `orchestrator_capabilities` once per thread first. It has no read-only setting: tell reviewers not to edit, and use `isolation: "worktree"` for Git work (uncommitted edits stay out, so pass a commit hash or paste the complete diff). |
| `workspaceStrategy: { type: "worktree" }` | Whenever two coding threads edit the same Git repo in parallel. Never run `git worktree add` by hand for a T3 thread. |
| `t3_thread_group` / `t3_thread_update` | Put top-level threads into named sidebar groups on turn 1 (`t3_thread_group` `action: "group"` with an exact `{ id, name, icon }` from `AGENTS.md`), and keep `3/5 · <title>` step counts updated on multi-step tasks (`t3_thread_update` `action: "rename"`). |

**Worktree base rule:** `workspaceStrategy` does not copy uncommitted edits, and independent work defaults to the remote branch (`startFromOrigin: true`). Verify that the chosen `baseRef` actually contains any required spec or config commit (push the commit before using `origin/<default-branch>` with `startFromOrigin: true`, or pass the local branch as `baseRef` with `startFromOrigin: false` whenever unpublished local commits are required).

## 2. Wakeups and fix loops

`notifyOnCompletion: true` wakes the Captain once when a launched thread's **first** run finishes (best effort). For later fix turns sent with `t3_thread_send`:
- Messaging a finished delegated child starts a new task and returns a `taskId` whose completion wakes the Captain.
- Messaging a top-level builder thread does not re-arm `notifyOnCompletion`. Follow that turn with `t3_thread_wait` (up to `45000` ms; if it returns `next`, end your turn and let T3 wake you) or launch a fresh fix thread with `notifyOnCompletion: true`. Never poll with `sleep`.

For a slow background shell command or Monitor in your own thread (build, test suite, deploy; not subagents or dev servers), call `t3_background_wait` with its `taskIds` and end your turn: it keeps the thread marked Working (`waiting=false` clears it), and the provider's background-task completion notice wakes you. Use `task_cancel` to stop a delegated helper (`delegate_task` child) you no longer need.

## 3. Model and quota routing

Launched threads inherit the Captain's model and runtime mode by default and cannot exceed the Captain's mode. Pass `modelSelection: { instanceId, model, options }` on `t3_thread_launch` (or `target` on `delegate_task`) using exact IDs from `orchestrator_capabilities`.

| Role | Model tier | Reason |
|---|---|---|
| Search, inventory, formatting | Fast/light (`flash`, `haiku`, `mini`) | Keeps bulky intermediate reads out of main threads at lower token cost |
| Primary builder and Captain | Workhorse flagship (Gemini, Codex, Sonnet) | Strong execution without draining tightest-quota models |
| Adversarial audit (code or high-stakes docs) | Distinct flagship family in a short, fresh thread | Catches builder blind spots while keeping review context short |
| Stuck bug (failed twice on one model) | 2-model independent diagnosis | Isolate the first factual disagreement and test it experimentally instead of running a 4-model council |

## 4. Shared rules and skill paths

Put standing rules in one `AGENTS.md`. Keep `CLAUDE.md` and `GEMINI.md` as short pointers (or `@AGENTS.md` imports for Claude Code and Gemini CLI).

Keep shared project memory in the repo (`AGENTS.md` and `tasks/`), never only in provider-local folders (`~/.claude/projects/*/memory/`, `~/.codex/`). Update state files after each milestone or commit (including what already failed), and trust git commits and live code whenever notes drift.

Keep router `SKILL.md` files under ~50 lines (and single-phase skills under ~65 lines) with phase-specific checklists in `references/*.md`, and mirror/symlink them cleanly across your enabled providers (see the provider table in [README.md](./README.md)). Disable unused global plugins so they do not crowd out your real skills.

## 5. MCP servers and secrets

- Add or edit MCPs with `t3_mcp_server_update` (never hand-edit `settings.json`). Scope project-only MCPs with `projectId`.
- Store API keys, tokens, and OAuth secrets through `request_secret` (`{ secretRef }`). GUI apps launched from the macOS Dock do not load `.zshrc` exports, so `${ENV_VAR}` only works if set in the GUI environment.
- For stdio MCPs (`npx`, `node`, `uvx`), find the binary with `command -v npx` (covers Homebrew, nvm, and volta) and pass an explicit `env.PATH` including that directory.

## 6. Daily flow and built-in T3 extras

1. Plan read-only first (`tasks/_MILESTONE_SPEC_TEMPLATE.md`) so every builder has explicit owned files and verify commands.
2. Talk to one active Captain thread at a time (authoritative link in the sprint state file, usually pinned as your front desk). Prefix multi-step task thread titles with finished step counts (`3/5 · <title>`, or `4/5 · needs user · <title>`) via `t3_thread_update` so progress is scannable from desktop and mobile. Review one Decision Queue and batch live deploys at one Release Sign-Off Desk.
3. Rotate the Captain thread at ~15 turns, ~100 tool calls, or first compaction, update `Active Captain thread` in the state file, hand the front-desk pin to the successor if the retiring Captain is pinned (`t3_thread_organize` `pin` then `unpin`), and settle finished waves.
4. Put new top-level threads into sidebar groups on turn 1 (`t3_thread_group`) using the `{ id, name, icon }` table in `AGENTS.md` so the sidebar stays organized across projects.
5. Built-in T3 tools worth using: `preview_*` (shared live browser), `html_preview` / `html_render` (inline HTML charts without a local server), and `schedule_task` (recurring read-only friction audits).
6. Before trusting any green check, read the 6 false-pass test traps in `skills/deliverable-quality/references/adversarial-and-blind-audit.md` and see `templates/hygiene_gate.py` for a working `--self-test` gate.
