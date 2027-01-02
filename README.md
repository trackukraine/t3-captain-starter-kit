# T3 Code captain and quality starter kit

A reusable setup for running multi-agent sprints in **T3 Code** across Claude, Codex, and Antigravity without conflicting rules, runaway context, or copy-pasting findings between threads.

**[Download the latest ZIP](https://github.com/trackukraine/t3-captain-starter-kit/releases/latest/download/t3-captain-starter-kit.zip)**

New to T3 Code? Open [START-HERE.md](./START-HERE.md) for a single paste that lets your agent install and configure everything for you.

## What is inside

- [START-HERE.md](./START-HERE.md): single-paste Day-1 setup with no terminal commands.
- [T3-CHEATSHEET.md](./T3-CHEATSHEET.md): field guide to T3 threads, worktrees, model routing, MCPs, and provider skill paths.
- [PROMPTS.md](./PROMPTS.md): 11 copy-paste prompts across Track A (Day-1 setup and sprint execution) and Track B (skill cleanup, UI craft, adversarial audits, tool triage, and friction audits).
- `skills/whiphand/`: Whip Hand lean router (`SKILL.md`) plus 4 phase-loaded references for multi-thread sprint coordination.
- `skills/deliverable-quality/`: lean router (`SKILL.md`) plus 3 references for UI craft, 5-lens code audits, blind-first document audits, and harness cleanup.
- `skills/writing-for-agents/`: reference (`SKILL.md` + `SKILL-MECHANICS.md`) for writing sharp skills, `AGENTS.md`, and context pointers without context bloat.
- `skills/unslop/SKILL.md`: prose editing skill to remove AI writing tells.
- `skills/grill-me/`: typed skill that interviews you about a plan, with a recommended answer to every question, before anything is built.
- `skills/to-questionnaire/`: typed skill that turns questions you can't answer alone into a short form for someone else. Claude Code and Codex start both typed skills only when you ask; Antigravity has no such setting and may start one on its own.
- `templates/`: drop-in `AGENTS-starter.md`, `CLAUDE-GEMINI-pointer.md`, `captain-state-template.md`, `milestone-spec-template.md`, `mistakes-log-template.md` (pre-seeded `tasks/MISTAKES.md` gotchas), `DESIGN-starter.md`, `hygiene_gate.py`, `careful_guard.py`, and `hooks-antigravity.json`.

## Provider skill locations

| Provider | Project-scoped path | Global path | Notes |
|---|---|---|---|
| Antigravity | `.agents/skills/<name>/SKILL.md` | `~/.gemini/config/skills/<name>/SKILL.md` | Walks up from CWD to the repo root; supports `PreToolUse` hooks in `.agents/hooks.json` (POSIX shells only; workspace hook execution errors fail open) |
| Claude Code | `.claude/skills/<name>/SKILL.md` | `~/.claude/skills/<name>/SKILL.md` | Some versions skip symlinked skill folders; copy instead if a skill does not appear. Supports `PreToolUse` hooks in `.claude/settings.json` (POSIX shells only) |
| Codex | `.agents/skills/<name>/SKILL.md` | `~/.agents/skills/<name>/SKILL.md` | Official personal default is `~/.agents/skills/`; also inspect `~/.codex/skills/` for older installs so skills are not duplicated. Note: `templates/careful_guard.py` targets Antigravity and Claude Code on POSIX shells only (Codex `.codex/hooks.json` currently ignores `permissionDecision: "ask"`) |

## Manual install (macOS / Linux)

Set `KIT` to your unzipped folder, then check for collisions (including dangling symlinks) before copying from your repo root for a project-scoped install:

```bash
KIT="/path/to/t3-captain-starter-kit"

# 1. Check for existing skill folders or symlinks (including dangling symlinks) before copying
for dir in .agents/skills .claude/skills; do
  for s in whiphand deliverable-quality writing-for-agents unslop grill-me to-questionnaire; do
    if [ -e "$dir/$s" ] || [ -L "$dir/$s" ]; then
      echo "COLLISION: $dir/$s already exists (preserve customizations and get explicit approval before replacing)"
    fi
  done
done

# 2. Copy non-colliding skills into .agents/skills (Antigravity + Codex)
#    and mirror into .claude/skills (Claude Code). Never replace an existing folder or symlink
#    without both preserving any custom edits and getting explicit approval first.
mkdir -p .agents/skills .claude/skills
for s in whiphand deliverable-quality writing-for-agents unslop grill-me to-questionnaire; do
  [ -e ".agents/skills/$s" ] || [ -L ".agents/skills/$s" ] || cp -R "$KIT/skills/$s" ".agents/skills/$s"
  [ -e ".claude/skills/$s" ] || [ -L ".claude/skills/$s" ] || cp -R "$KIT/skills/$s" ".claude/skills/$s"
done
```

For a global install, copy into `~/.gemini/config/skills/` (Antigravity), `~/.claude/skills/` (Claude Code), and `~/.agents/skills/` (Codex personal default). Inspect `~/.codex/skills/` first for older installs so Codex does not list every skill twice. Never remove or overwrite an existing skill directory or symlink (including dangling symlinks) without both preserving custom edits and getting explicit approval first. On Windows without Developer Mode, copy instead of symlinking.

Next, open T3 Code and run Prompts 1, 2, and 3 from [PROMPTS.md](./PROMPTS.md).

## Safety guard limits

`careful_guard.py` is a safety net, not a sandbox. It catches many destructive shell commands but cannot catch every one, so keep backups and review what your agents run.

## Credits and license

`grill-me`, `to-questionnaire`, and `writing-for-agents` are adapted from Matt Pocock's [mattpocock/skills](https://github.com/mattpocock/skills) (MIT, copyright notice in each skill folder). Whip Hand's debugging and handoff rules borrow from his `diagnosing-bugs` and `handoff` skills.

Everything else: [MIT](./LICENSE)
