# Copy-paste prompts for T3 Code

Paste these directly into T3 Code. Track A sets up a new workspace and runs sprints. Track B cleans up skills/agents and audits deliverables.

New to T3? Use the single-paste kickoff in [START-HERE.md](./START-HERE.md) first.

---

# Track A: Day-1 setup and sprint execution

## Prompt 1: Day-1 bootstrap (projects, agents, rules, skills)

*Run this first in your main project (default or full-access runtime mode).*

```text
Read `/path/to/t3-captain-starter-kit` (replace with where you unzipped this kit) and set up my T3 Code workspace so all enabled agents share one set of rules, skills, and project settings.

First inspect my environment read-only:
1. Call `orchestrator_capabilities`, `t3_project_list`, and `t3_mcp_servers_read`.
2. Check my workspace and home directory for existing `AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`, `GEMINI.md`, `.agents/skills/`, `.claude/skills/`, `~/.gemini/config/skills/`, `~/.claude/skills/`, `~/.agents/skills/` (Codex personal default), `~/.codex/skills/` (legacy Codex path), `scripts/`, `.agents/hooks.json`, `.claude/settings.json`, and `tasks/`.

Then ask me up to 6 concise questions:
- Which local project folders/repos to register in T3 (plus tracked folders or saved scripts like dev/test/build).
- Preferred builder model, distinct adversarial reviewer model (or single-provider fallback if only one provider is enabled), and fast subagent model.
- Project-scoped (`.agents/skills/` + `.claude/skills/`) vs. global skill install (`~/.agents/skills/` for Codex, `~/.gemini/config/skills/` for Antigravity, `~/.claude/skills/` for Claude Code), and whether to copy or symlink per the kit's provider table.
- Hard escalation rules (live deploys, pushes to main, deletes, domain rules).
- Whether this is a web/UI project that should get `DESIGN.md` from `templates/DESIGN-starter.md`.
- Any standing coding/writing preferences or sidebar thread groups I want (`t3_thread_group`, e.g., Engineering, Research, Coordination, Tools).

Once I answer:
1. Check for collisions across existing instruction files (`AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`, `GEMINI.md`), skill folders or symlinks (including dangling symlinks), and script/hook paths. Preserve existing customizations and ask for my explicit approval before overwriting or replacing any existing file, directory, or symlink.
2. Register or update projects with `t3_project_create` / `t3_project_update`.
3. Create or merge one canonical `AGENTS.md` (repo-relative paths, build/test commands, lock roots, live targets, sidebar thread groups table with exact UUIDs/icons if wanted, escalation rules) and short `CLAUDE.md` and `GEMINI.md` pointers to it (flag any `AGENTS.override.md` that could shadow `AGENTS.md` in Codex).
4. Install `whiphand`, `deliverable-quality`, `writing-for-agents`, `unslop`, `grill-me`, and `to-questionnaire` into the chosen skill directories for every enabled provider (for Codex global install, default to `~/.agents/skills/` and avoid duplicating skills already in `~/.codex/skills/`). If I chose global install, update any skill paths in my prompts/pointers to match.
5. Copy `captain-state-template.md` -> `tasks/_CAPTAIN_TEMPLATE.md`, `milestone-spec-template.md` -> `tasks/_MILESTONE_SPEC_TEMPLATE.md`, `mistakes-log-template.md` -> `tasks/MISTAKES.md`, `hygiene_gate.py` -> `scripts/hygiene_gate.py`, and `DESIGN-starter.md` -> `DESIGN.md` if UI. Run `python3 scripts/hygiene_gate.py --self-test` to verify it passes. Before any public git push, remind me to turn on GitHub "Keep my email addresses private" + "Block command line pushes that expose my email", set a global noreply `git config --global user.email`, and offer installing a `.git/hooks/pre-push` hook that runs `python3 scripts/hygiene_gate.py . --check-git-emails`. Optional (only if using Antigravity or Claude Code with a POSIX shell such as macOS/Linux/WSL/Git Bash; skip on native PowerShell/`cmd.exe` and do NOT wire into Codex `.codex/hooks.json` because Codex currently ignores `permissionDecision: "ask"`): copy `careful_guard.py` -> `scripts/careful_guard.py`, wire `.agents/hooks.json` from `templates/hooks-antigravity.json` (noting Antigravity fails open on workspace hook execution errors) and/or `PreToolUse` `Bash` in `.claude/settings.json` (with `--format claude`), and run `python3 scripts/careful_guard.py --self-test` to verify it passes.
6. Run a fresh-session check (or give me a 3-point check for a fresh thread per enabled provider): confirm `whiphand`, `deliverable-quality`, `writing-for-agents`, and `unslop` appear exactly once, `grill-me` and `to-questionnaire` can be started by name (Claude Code hides them from the agent's own skill list on purpose), the intended `AGENTS.md` loads without being shadowed by `AGENTS.override.md`, and any enabled provider hooks/settings are active.
7. Report clickable file paths for everything created or changed.
```

---

## Prompt 2: Wire up and verify MCP servers

```text
Configure my MCP servers natively in T3 Code so every enabled agent can use them.

First inspect `t3_mcp_servers_read` (environment-wide and per project) and check any existing local MCP configs from Claude, Cursor, or Codex read-only (never print or echo secrets).

Ask me:
1. Which MCP servers belong across all projects vs. scoped to a specific `projectId`.
2. Which servers need API keys, tokens, or OAuth credentials.

Once confirmed:
- Configure each server with `t3_mcp_server_update` (never edit `settings.json`).
- Use `request_secret` (`{ secretRef }`) for every token or OAuth secret. Do not rely on `.zshrc` exports for GUI-launched T3 unless set in the GUI environment.
- For stdio servers (`npx`, `node`, `uvx`), resolve the real binary path via `command -v` and pass an explicit `env.PATH` containing that directory.
- Verify each registered server and return a table: name, scope, transport, status.
```

---

## Prompt 3: Organize existing workstreams into idle threads

```text
Map my active workstreams into clean, idle T3 threads so nothing starts running until I kick it off.

1. Scan my registered project(s) for active git branches, recent commits, open task docs, and these ongoing items:
   - [List 2-5 active features, bugs, or research tracks]
2. Propose one top-level thread per workstream with title, `modelSelection` (from `orchestrator_capabilities`), and `root` vs. `worktree` (`workspaceStrategy`), flagging any overlapping directories.
3. Launch them idle (omit `message` in `t3_thread_launch`) and return their clickable links plus which one to start first.
```

---

## Prompt 4: Plan a wave spec (audit + spec file only)

*Run this before multi-milestone coding so builders have explicit owned files and verify commands. If the goal still has open decisions, start `grill-me` first (`/grill-me` in Claude Code, `$grill-me` in Codex).*

```text
Run a planning pass for [project / goal] using `tasks/_MILESTONE_SPEC_TEMPLATE.md`. Keep the codebase read-only: write ONLY the spec report at `tasks/<date>-<wave>-spec.md` and defer all code, config, and deploy changes until I approve.

1. Inspect the codebase, build/test scripts, and `git status` from disk. Do not edit code or deploy.
2. Break the work into 2-5 bounded milestones (`M0` foundation/gate first, `M1..Mn` features, final perf/pruning pass).
3. Give each milestone: deliverable, owned files, do-not-touch boundaries, `root` vs. `worktree` (`baseRef` and `startFromOrigin`, verifying the chosen base contains required spec/config files), verification commands (including before/after dry-run checksums and untracked-output checks), rollback path, and adversarial audit model.
4. Save to `tasks/<date>-<wave>-spec.md` and return a concise summary for my sign-off.
```

---

## Prompt 5: Run a sprint with a Captain thread

```text
Act as my Captain thread for this sprint following `whiphand` (`SKILL.md` and its references) and `AGENTS.md`.

- **Spec / goal:** [Link to `tasks/<date>-<wave>-spec.md` or list milestones]
- **State file:** Copy `tasks/_CAPTAIN_TEMPLATE.md` to `tasks/<date>-<sprint>-captain-state.md` and keep it current.
- **Reviewer model:** [Distinct model family from `orchestrator_capabilities`, e.g., Claude Opus/Sonnet or Codex; or note single-provider fresh-thread fallback if only one provider is enabled]

Start by checking `orchestrator_capabilities`, verifying that the chosen worktree `baseRef` already contains any spec or config files needed by worktree builders (push the bootstrap commit before using `origin/<default-branch>` with `startFromOrigin: true`, or branch worktrees from the local branch with `startFromOrigin: false`), confirming the lock table, and launching Wave 1 (or proposing it if no spec exists yet).
```

---

# Track B: Fix up skills, agents, and deliverables

## Prompt 6: Harness ablation and skill cleanup (audit + report only)

```text
Run a harness ablation audit following `deliverable-quality/references/harness-ablation-and-pruning.md` (Phase 1 only) and `writing-for-agents/SKILL.md`. Keep all code, rules, skills, plugins, and MCP configs read-only: write ONLY the proposed plan to `tasks/<date>-harness-ablation.md` and wait for my approval before modifying or removing anything.

1. Inventory instruction files, skills, synced copies, global plugins, provider-local project memory, and MCPs across my workspace and home directory (`AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.agents/skills/`, `.claude/skills/`, `~/.gemini/config/skills/`, `~/.claude/`, `~/.claude/projects/*/memory/`, `~/.agents/skills/`, `~/.codex/`, `t3_mcp_servers_read`). Report file counts and byte footprint by layer.
2. Flag contradictions, duplicated rules, project rules or learnings trapped in provider-local memory that belong in `AGENTS.md` or `tasks/`, router `SKILL.md` files over ~50 lines or single-phase skills over ~65 lines (definitely > 80 lines), manual-only skills that should be user-invoked (Claude Code `disable-model-invocation: true`, Codex `agents/openai.yaml` `policy.allow_implicit_invocation: false`), weak context pointers, prose rules that belong in a `--self-test` script, and unused plugins/MCPs.
3. Save the plan to `tasks/<date>-harness-ablation.md` and wait for my approval before making any other edits.
```

---

## Prompt 7: Frontend and UI craft upgrade

```text
Upgrade this frontend's design craft and automated checks following `deliverable-quality/references/ui-craft-and-design-system.md`.

1. Create or audit `DESIGN.md` (copying `templates/DESIGN-starter.md` from the kit if none exists yet) and verify `npx -y @google/design.md lint DESIGN.md` passes with 0 errors and 0 warnings.
2. Run `npx -y modern-web-guidance@latest legacy-scan` read-only and add/verify a fast static JS/TS linter (`oxlint` or existing linter) in the dry-run verify script.
3. Audit key screens for anti-slop UI issues, capture opening and scrolled desktop (light + dark) and mobile (`390px`) Playwright screenshots, and report findings as Blocker / Polish / Note.
4. Dry-run only; do not deploy live without approval.
```

---

## Prompt 8: Adversarial deliverable audit (code or documents)

```text
Run a read-only independent adversarial audit of [path / PR / deliverable] using `deliverable-quality/references/adversarial-and-blind-audit.md`. Delegate to a distinct model family via `delegate_task` (`orchestrator_capabilities` first) if available.

- **Mode:** [Mode B (5-lens code/release audit + 6 false-pass test traps) OR Mode C (blind-first second reader on raw sources before opening draft; full flagship model only; also apply `unslop` if prose cleanup is needed)]

Report findings as Blocker / Polish / Note with file paths and line numbers. Do not edit files in this pass.
```

---

## Prompt 9: Post-wave perf and pruning pass

```text
Run a dedicated post-wave perf and pruning pass on [project / directory]. Do not add features.

1. Measure baseline bundle/asset sizes, build/test times, and runtime/layout metrics (CLS, paint/startup time, query counts).
2. Remove dead code and unused CSS/JS/assets, and fix performance regressions. List any superseded staging folders for removal only after live deploy verification succeeds and I approve (never delete active staging dirs, user data, or rollback backups during this pass).
3. Run the full dry-run verification suite and report a before-vs-after metrics table. Hold live deploy/push for approval.
```

---

## Prompt 10: Read-only tool, article, or repo triage

```text
Run a read-only triage on these links/tools:
- [Paste 1-5 URLs, repos, posts, or MCP servers]

Compare them against my real stack and installed skills:
1. Read the actual linked resources directly.
2. Separate what is already covered, what does not fit our stack (reject bloat), and the 1-3 genuine wins worth adopting.
3. For each win, state the concrete problem it solves on our codebase (run a quick read-only CLI probe if applicable) and the smallest integration point. Wait for my go-ahead before installing or editing anything.
```

---

## Prompt 11: Weekly or post-sprint friction audit (audit + report only)

*Run after a sprint or schedule weekly via `schedule_task`.*

```text
Run a friction audit following `deliverable-quality/references/harness-ablation-and-pruning.md`. Keep code, skills, rules, and scripts read-only: write ONLY the report file `tasks/<date>-friction-audit.md` and defer all edits until I approve.

1. Inspect recent T3 threads (`t3_thread_list` + targeted `t3_thread_read`), sprint state files in `tasks/`, and `tasks/MISTAKES.md`.
2. Flag every mistake or reminder repeated twice or more, plus recurring audit Blockers (especially false-pass tests).
3. Route each fix by Shift-Left priority: (1) script/test gate with `--self-test`, (2) lean skill judgment rule (with blind A/B test for major rewrites), (3) Captain rule, (4) `AGENTS.md`.
4. Save to `tasks/<date>-friction-audit.md` with verbatim thread links, proposed fixes, and fresh-thread verification steps. Do not edit code, rules, or skills in this pass.
```
