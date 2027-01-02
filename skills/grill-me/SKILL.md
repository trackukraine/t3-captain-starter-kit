---
name: "grill-me"
description: "Interview the user about a plan until every open decision is settled, before anything is built. Only when the user types the skill name or asks to be grilled."
disable-model-invocation: true
---

# Grill me

Interview the user about the plan, decision, or idea named in the request until you both understand it the same way. If none is named, use the plan under discussion in this thread.

Treat the plan as a **design tree**: each decision opens the decisions that depend on it. Work through it in **rounds**. The **frontier** is every decision whose prerequisites are settled, so it can be asked now without guessing at an open answer.

## Each round

1. **Look up the facts first.** Finding facts is your job: check the code, docs, task files, or the web. Use a read-only subagent for a broad search. Ask the user only for decisions.
2. **Ask the whole frontier at once**, in this format, then wait for the answers:

   ```text
   Q1. <short title>
   <the question in plain words, with the options and what each one leads to>
   Recommended: <your answer, and why in one sentence>
   ```

   Word each question so that "yes" accepts the recommended answer. A question that depends on another open question belongs to a later round.
3. **Update the tree.** Settle what was answered, add the decisions it opened, and ask the next round.

Check the plan against `AGENTS.md` and the project's own rules as you go. If an answer conflicts with a standing rule, quote the rule and ask which one holds.

## Finish

The interview is done when the frontier is empty: every branch visited, every fact looked up, and nothing assumed without saying so. Then send a short summary: the decisions, what is out of scope, and anything left open. Add the decisions to the milestone spec or sprint state file if there is one.

Start building only after the user confirms the summary. This interview does not replace an independent audit or release sign-off.

Adapted from `grill-me` and `grilling` in [mattpocock/skills](https://github.com/mattpocock/skills) (MIT License, see [LICENSE](LICENSE)).
