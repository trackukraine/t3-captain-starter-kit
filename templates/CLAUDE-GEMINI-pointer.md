# Short pointer template for `CLAUDE.md` and `GEMINI.md`

Copy the block below into `CLAUDE.md` and `GEMINI.md` at your repository root so every provider reads the same canonical rules in `AGENTS.md` without drifting.

Claude Code and Gemini CLI also support `@AGENTS.md` import syntax to pull `AGENTS.md` directly into context; include `@AGENTS.md` on the first line if your provider supports it.

---

```markdown
@AGENTS.md

# Workspace instructions

Canonical rules, repo paths, build/test commands, lock roots, and guardrails live in [AGENTS.md](./AGENTS.md). Read `AGENTS.md` first before making changes. Where this file and `AGENTS.md` differ, `AGENTS.md` wins.
```
