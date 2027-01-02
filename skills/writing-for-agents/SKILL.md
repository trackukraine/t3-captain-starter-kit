---
name: "writing-for-agents"
description: "Writing documents for agents. Use when creating or editing skills, or modifying AGENTS.md, CLAUDE.md, or GEMINI.md."
---

# Writing for agents

Reference for writing any document an agent consumes: a skill, an `AGENTS.md` / `CLAUDE.md` / `GEMINI.md`, or a doc reached by a pointer. Adapted from Matt Pocock's `writing-for-agents` reference ([mattpocock/skills](https://github.com/mattpocock/skills), MIT License).

When writing a skill, also read [SKILL-MECHANICS.md](SKILL-MECHANICS.md) for frontmatter, per-provider invocation settings, and router skills.

## Context pointers

A context pointer is a reference held in the agent's context that names out-of-context material and encodes the condition for reaching it. A skill's description is one; a line in `AGENTS.md` naming a doc is the same object. The pointer's wording, not its target, decides when the agent reaches the material and how reliably. A must-have target behind a weakly worded pointer is a variance bug: sharpen the wording first, and inline the material only if sharpening fails.

A pointer does two jobs: state what the material is, and list the branches that should trigger reaching it. Every word of an always-loaded pointer costs on every turn, so prune pointers harder than the body:

- Front-load the leading word: the pointer is where it does its triggering work.
- One trigger per branch: collapse synonyms that rename the same branch.
- Cut identity the body already carries.

## The two loads

Every document and pointer spends one of two budgets:

- **Context load:** always-loaded material sitting in context every turn (`AGENTS.md`, `GEMINI.md`, skill descriptions), spending tokens and attention whether or not it fires.
- **Cognitive load:** what the human has to remember exists and when to reach for it. Spend cognitive load where human judgment matters; remove it where it does not.

Material reached only through a pointer escapes full context load at the price of the pointer's own line; material with no pointer at all rides entirely on cognitive load.

## Information hierarchy

A document contains steps (ordered actions) and reference (definitions, rules, facts consulted on demand). Place each item on the right tier:

1. **In-file step:** what the agent does, in order.
2. **In-file reference:** consulted on demand inside the file (flat peer-sets of rules are fine).
3. **Disclosed reference:** pushed into a sibling or external file behind a context pointer, loaded only when that branch fires.

- **Progressive disclosure:** inline what every branch needs, and disclose behind a pointer what only some branches reach. When a document has steps, un-disclosed reference buries the steps and makes attending to them inconsistent.
- **Co-location:** keep a concept's definition, rules, and caveats under one heading rather than scattered across a file.
- **Sprawl:** a document that is too long thins attention across every line. Cure sprawl by disclosing branch reference behind pointers and splitting cleanly.

## Steps and completion criteria

Every step ends on a completion criterion telling the agent when work is done:

- **Clarity:** can the agent tell done from not-done? Vague bounds ("understanding reached") invite premature completion because later steps pull attention forward. Sharpen the bound first; only if it is irreducibly fuzzy and agents still rush, split the sequence across a real context boundary (a handoff or subagent dispatch).
- **Demand:** "every modified file verified" drives real legwork where "list changes" does not. Strong completion criteria are both checkable and exhaustive.

## Leading words and positive framing

- **Leading words:** a compact concept already in the model's priors (`tight`, `red`, `tracer bullet`, `shift left`) anchors behavior in fewer tokens than repeating a multi-sentence explanation. Share the same leading word across prompts, docs, and pointers.
- **Prompt the positive:** steering by negation drags the forbidden behavior into attention. State the target behavior ("write one-line comments") instead of the ban; reserve prohibitions for hard guardrails that cannot be phrased positively, and pair them with the positive target.

## Pruning

- **Single source of truth:** keep each rule in one authoritative place so changing behavior is a one-place edit.
- **Do not cache cheap environment lookups:** leave one-command lookups (file layouts, `--help`, config files) to the environment where they cannot go stale. Document only what the environment does not confess: unwritten conventions, rationale, and gotchas.
- **Shift mechanical rules into code:** if a rule is repeatable and checkable, enforce it in a hook or verification script and delete the prose reminder.
- **Cut sediment and no-ops:** remove lines that no longer bear on the task or instructions the model already follows by default. Delete failing sentences outright rather than trimming words around them.
