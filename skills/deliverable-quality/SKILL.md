---
name: "deliverable-quality"
description: "Modular quality, UI craft, adversarial code review, blind-first document audit, and harness cleanup workflows. Use when upgrading a frontend, auditing a release or document before shipping, or cleaning up bloated agent rules and skills."
---

# Deliverable quality and harness hygiene

Load only the reference file matching your current phase.

## Hard invariants

1. **Verify before claiming pass:** Run the build, linter, test suite, or screenshot capture before reporting pass. If a check was not executed, write `not run`.
2. **Test the tests:** Every verification script must exit non-zero on a broken input (no silent skips, stubbed assertions, or self-compared baselines).
3. **Keep flagship models on judgment audits:** Use fast subagents for mechanical searches, never for source accuracy, adversarial code review, or blind second-reading passes.
4. **Shift left:** Move repeatable mechanical checks into scripts or tests with `--self-test` and delete the prose reminder from skills and `AGENTS.md`.
5. **Remove AI slop:** Keep UI free of decorative template clutter and run human-facing prose through `../unslop/SKILL.md`.

## Phase routing (load only what you need)

| Phase | Read this reference |
|---|---|
| Building, upgrading, or auditing frontend UI, CSS, or `DESIGN.md` | `references/ui-craft-and-design-system.md` |
| Explaining a subsystem, running a 5-lens code audit, or blind-checking docs/data | `references/adversarial-and-blind-audit.md` |
| Cleaning up bloated rules/skills/plugins, running a friction audit, or A/B-testing a skill | `references/harness-ablation-and-pruning.md` |
