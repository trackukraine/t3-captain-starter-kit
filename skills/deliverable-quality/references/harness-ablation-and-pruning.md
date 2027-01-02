# Harness ablation, shift left, and periodic pruning

How to keep multi-agent workspaces fast and consistent as rules, skills, and plugins accumulate.

## 1. Harness ablation audit (when rules bloat or agents drift)

Over time, multi-agent setups accumulate overlapping `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, copied skills, and global marketplace plugins. That wastes tokens on every turn, creates contradictions between providers, and overflows skill context budgets so key skills get dropped.

Run a two-phase ablation workflow so auditing never modifies your workspace unapproved:

**Phase 1 (Read-only audit and written proposal; write ONLY `tasks/<date>-harness-ablation.md`):**
1. **Measure footprint by layer:** count files and bytes across `AGENTS.md`, `AGENTS.override.md`, provider rule files (`CLAUDE.md`, `GEMINI.md`, `.cursorrules`), project skills (`.agents/skills/`, `.claude/skills/`), global skills (`~/.gemini/config/skills/`, `~/.claude/skills/`, `~/.agents/skills/`, `~/.codex/skills/`), provider-local project memory (`~/.claude/projects/*/memory/`, `~/.codex/`), plugins, and `t3_mcp_servers_read`.
2. **Identify contradictions and duplication:** flag overlapping rule files, stale or diverged skill copies, project rules or learnings trapped inside provider-local memory that should move into `AGENTS.md` or `tasks/`, router `SKILL.md` files over ~50 lines or single-phase skills over ~65 lines (definitely > 80 lines), prose rules that belong in a `--self-test` script, and zero-use plugins or global MCPs.
3. **Write the proposal:** save concrete recommended edits and deletions to `tasks/<date>-harness-ablation.md` and wait for explicit approval before changing any rule, skill, plugin, or MCP config.

**Phase 2 (Apply approved changes after explicit user sign-off):**
1. **Deduplicate rules and skills:** make `AGENTS.md` the single canonical rule file, reduce `CLAUDE.md` and `GEMINI.md` to short pointers (or `@AGENTS.md` imports), and remove approved stale/diverged skill copies so every provider reads the same version.
2. **Convert fat skills to progressive disclosure:** follow `../../writing-for-agents/SKILL.md` and `../../writing-for-agents/SKILL-MECHANICS.md` (keep router `SKILL.md` files under ~50 lines and single-phase skills under ~65 lines; move phase-specific checklists into `references/*.md`; make manual-only skills user-invoked where supported, e.g., Claude Code `disable-model-invocation: true` or Codex `agents/openai.yaml` `policy.allow_implicit_invocation: false`).
3. **Prune unused plugins and MCPs:** disable approved zero-use global plugins, park rarely used MCPs, and scope project-only MCPs via `projectId` in T3 Code instead of loading them globally.

## 2. Shift left (skills = judgment, scripts = mechanical rules)

Whenever an agent makes a repeatable mechanical mistake:
1. Encode the check in a fast script, linter, or unit test (modeled on `scripts/hygiene_gate.py`).
2. Add a `--self-test` or negative test proving the check exits non-zero on a broken input. For parsers, serializers, safety guards, and idempotent transforms, add seeded property/fuzz tests that check invariants across hundreds of generated edge-case inputs instead of only hand-picked examples.
3. Delete the prose reminder from skills and `AGENTS.md`, and prune brittle tests coupled to internal implementation details so verification stays fast and worth copying.

Reserve prose for judgment calls, architecture, decision boundaries, and taste that scripts cannot evaluate.

## 3. Blind A/B test before keeping major skill rewrites

Before keeping a major rewrite of a high-stakes skill (code review, verification, release gate):
- Run the old skill and new skill blind in separate fresh threads on 1-2 real past cases with known faults.
- Keep the rewrite only if it catches more real faults or cuts friction; otherwise revert.

## 4. Periodic pruning loop

After a sprint or every 2-3 releases, split discovery from edits:

**Phase 1 (Read-only audit; write ONLY `tasks/<date>-friction-audit.md`):**
1. Scan recent T3 threads, sprint state files in `tasks/`, and `tasks/MISTAKES.md` for mistakes corrected twice or more or recurring manual workarounds.
2. Route each proposed fix to the lowest permanent layer:
   - Layer 1: build, lint, or test script with `--self-test` (best).
   - Layer 2: lean skill judgment rule or "what usually lies" bullet.
   - Layer 3: Captain concurrency, lock, or model-routing rule.
   - Layer 4: `AGENTS.md` standing rule (last resort).
3. List any obsolete scratch scripts or superseded notes recommended for removal, and wait for explicit user approval before modifying or deleting anything.

**Phase 2 (Apply approved changes after explicit sign-off):**
4. Apply the approved fixes and remove only the approved obsolete scratch scripts and superseded notes so nothing contradicts current code.
5. Verify each fix in a fresh thread without repeating the verbal reminder before closing the item.

## 5. Writing lean skills and context pointers

`AGENTS.md` instructions load on every turn, and several providers also inject skill names or descriptions into initial context (while others, such as current Codex CLI defaults, omit skill descriptions from the initial list until loaded). Apply these rules so both standing instructions and skill metadata stay lean and route cleanly:
- **Sharpen context pointers:** front-load the trigger word, keep one trigger per distinct branch (collapse synonyms), and cut identity the skill body already states.
- **Prompt the positive:** state the target behavior ("write one-line comments") instead of steering by negation. Reserve prohibitions for hard guardrails that cannot be phrased positively, and pair them with the positive target.
- **Do not cache cheap environment lookups:** leave directory layouts, `package.json` scripts, and `--help` output to the environment where they cannot go stale; document only unwritten conventions, rationale, and gotchas.
- **Delete no-ops outright:** if an instruction matches what the model already does by default, remove the whole sentence rather than trimming words around it.
