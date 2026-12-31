# Harness ablation, shift left, and periodic pruning

How to keep multi-agent workspaces fast and consistent as rules, skills, and plugins accumulate.

## 1. Harness ablation audit (when rules bloat or agents drift)

Over time, multi-agent setups accumulate overlapping `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, copied skills, and global marketplace plugins. That wastes tokens on every turn, creates contradictions between providers, and overflows skill context budgets so key skills get dropped.

Run a read-only ablation audit to measure and prune:
1. **Measure footprint by layer:** count files and bytes across `AGENTS.md`, provider rule files (`CLAUDE.md`, `GEMINI.md`, `.cursorrules`), project skills (`.agents/skills/`, `.claude/skills/`), global skills (`~/.gemini/config/skills/`, `~/.claude/skills/`, `~/.codex/skills/`, `~/.agents/skills/`), plugins, and `t3_mcp_servers_read`.
2. **Resolve contradictions and deduplicate:**
   - Make `AGENTS.md` the single canonical rule file.
   - Reduce `CLAUDE.md` and `GEMINI.md` to short pointers (or `@AGENTS.md` imports) referencing `AGENTS.md`.
   - Remove stale or diverged skill copies so every provider reads the same version.
3. **Convert fat skills to progressive disclosure:**
   - Keep `SKILL.md` under ~50 lines (purpose, hard rules, routing table).
   - Move phase-specific checklists into `references/*.md` loaded only when needed.
4. **Prune unused plugins and MCPs:**
   - Disable zero-use global plugins and park rarely used MCPs so they stop injecting unused rules or tool schemas.
   - Scope project-only MCPs via `projectId` in T3 Code instead of loading them globally.

## 2. Shift left (skills = judgment, scripts = mechanical rules)

Whenever an agent makes a repeatable mechanical mistake:
1. Encode the check in a fast script, linter, or unit test (modeled on `scripts/hygiene_gate.py`).
2. Add a `--self-test` or negative test proving the check exits non-zero on a broken input.
3. Delete the prose reminder from skills and `AGENTS.md`.

Reserve prose for judgment calls, architecture, decision boundaries, and taste that scripts cannot evaluate.

## 3. Blind A/B test before keeping major skill rewrites

Before keeping a major rewrite of a high-stakes skill (code review, verification, release gate):
- Run the old skill and new skill blind in separate fresh threads on 1-2 real past cases with known faults.
- Keep the rewrite only if it catches more real faults or cuts friction; otherwise revert.

## 4. Periodic pruning loop

After a sprint or every 2-3 releases (read-only pass first):
1. Scan recent T3 threads and sprint state files in `tasks/` for mistakes corrected twice or more or recurring manual workarounds.
2. Route each fix to the lowest permanent layer:
   - Layer 1: build, lint, or test script with `--self-test` (best).
   - Layer 2: lean skill judgment rule or "what usually lies" bullet.
   - Layer 3: Captain concurrency, lock, or model-routing rule.
   - Layer 4: `AGENTS.md` standing rule (last resort).
3. Remove obsolete scratch scripts and superseded notes so nothing contradicts current code.
4. Verify the fix in a fresh thread without repeating the verbal reminder before closing the item.
