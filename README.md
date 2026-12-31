# T3 Code captain and quality starter kit

A reusable setup for running multi-agent sprints in **T3 Code** across Claude, Codex, and Antigravity without conflicting rules, runaway context, or copy-pasting findings between threads.

New to T3 Code? Open [START-HERE.md](./START-HERE.md) for a single paste that lets your agent install and configure everything for you.

## What is inside

- [START-HERE.md](./START-HERE.md): single-paste Day-1 setup with no terminal commands.
- [T3-CHEATSHEET.md](./T3-CHEATSHEET.md): field guide to T3 threads, worktrees, model routing, MCPs, and provider skill paths.
- [PROMPTS.md](./PROMPTS.md): 11 copy-paste prompts across Track A (Day-1 setup and sprint execution) and Track B (skill cleanup, UI craft, adversarial audits, tool triage, and friction audits).
- `skills/t3-captain/`: lean router (`SKILL.md`) plus 4 phase-loaded references for multi-thread sprint coordination.
- `skills/deliverable-quality/`: lean router (`SKILL.md`) plus 3 references for UI craft, 5-lens code audits, blind-first document audits, and harness cleanup.
- `skills/unslop/SKILL.md`: prose editing skill to remove AI writing tells.
- `templates/`: drop-in `AGENTS-starter.md`, `CLAUDE-GEMINI-pointer.md`, `captain-state-template.md`, `milestone-spec-template.md`, `DESIGN-starter.md`, and `hygiene_gate.py`.

## Provider skill locations

| Provider | Project-scoped path | Global path | Notes |
|---|---|---|---|
| Antigravity | `.agents/skills/<name>/SKILL.md` | `~/.gemini/config/skills/<name>/SKILL.md` | Walks up from CWD to the repo root |
| Claude Code | `.claude/skills/<name>/SKILL.md` | `~/.claude/skills/<name>/SKILL.md` | Some versions skip symlinked skill folders; copy instead if a skill does not appear |
| Codex | `.agents/skills/<name>/SKILL.md` | `~/.codex/skills/<name>/SKILL.md` | Newer builds may also read `~/.agents/skills`; check for duplicate listings before symlinking |

## Manual install (macOS / Linux)

Set `KIT` to your unzipped folder, then run from your repo root for a project-scoped install:

```bash
KIT="/path/to/t3-captain-starter-kit"

# 1. Copy skills into .agents/skills (Antigravity + Codex)
mkdir -p .agents/skills .claude/skills
cp -R "$KIT/skills/." .agents/skills/

# 2. Mirror into .claude/skills for Claude Code (copying works on all versions;
#    if your Claude Code build follows symlinks, link each skill folder individually instead:
#    for s in t3-captain deliverable-quality unslop; do ln -s "$KIT/skills/$s" ".claude/skills/$s"; done)
cp -R "$KIT/skills/." .claude/skills/
```

For a global install, copy into `~/.gemini/config/skills/` (Antigravity), `~/.claude/skills/` (Claude Code), and one Codex path only (`~/.codex/skills/` or `~/.agents/skills/`, so Codex does not list every skill twice). Remove any pre-existing directory before symlinking individual skill folders so `ln -s` does not nest inside it. On Windows without Developer Mode, copy instead of symlinking.

Next, open T3 Code and run Prompts 1, 2, and 3 from [PROMPTS.md](./PROMPTS.md).
