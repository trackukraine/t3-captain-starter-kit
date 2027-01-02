# Skill mechanics

Skill-specific branch of [SKILL.md](SKILL.md): frontmatter, per-provider invocation choice, and router skills. Adapted from Matt Pocock's `writing-for-agents` reference ([mattpocock/skills](https://github.com/mattpocock/skills), MIT License).

## Invocation

Two choices, trading context load against cognitive load:

- **Model-invoked skill:** keeps a model-facing `description` with trigger branches. The agent can trigger it autonomously and other skills can invoke it; the human can still invoke it directly. Costs permanent context load for the description line.
- **User-invoked (manual-only) skill:** zero context load on unrelated turns, triggered only when the human invokes it. How to configure it depends on the provider:
  - **Claude Code:** set `disable-model-invocation: true` in `SKILL.md` frontmatter and use a short human-facing summary.
  - **Codex:** set `policy.allow_implicit_invocation: false` in the skill's `agents/openai.yaml`.
  - **Antigravity:** no matching frontmatter flag; keep descriptions concise so unused skills spend minimal context.

Pick model-invocation only when the agent must discover the skill on its own or another skill must reach it. If it only fires manually, make it user-invoked where the provider supports it.

Shared reference needed by multiple user-invoked skills should live in a plain file outside the skill system so any skill can point to it directly.

## Splitting by invocation

Split off a separate model-invoked skill only when you have a distinct trigger that fires independently (or another skill needs to invoke it), and that reach justifies the always-loaded description line.

## Router skills

When user-invoked skills multiply past what a human can easily remember, add one user-invoked router skill that lists the others and when to reach for each. It guides human selection without paying always-loaded context cost.
