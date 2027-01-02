# Builder and cross-model adversarial review loop

No milestone or non-trivial change ships on self-review alone.

## 0. Three-tier PR and release review

- **Pure docs PRs (`docs/**` or prose-only markdown):** no cross-model review required.
- **Small code PRs (scripts, tests, build/check tooling, config):** one fast, read-only review on a distinct model family (or the single-provider fresh read-only fallback below) before merge, including before any pre-authorized repair merge.
- **Major releases and high-stakes deploy, write, or security guards:** full 5-lens + 6-false-pass-trap adversarial audit below.

## 1. Standard audit and fix loop

1. **Build and local verify:** Builder implements the milestone, runs the full local lint/test/dry-run suite from `AGENTS.md`, proves `--dry-run` left zero unintended side effects, and returns exact paths, diff summary, and command outputs.
2. **Independent adversarial audit:** Call `orchestrator_capabilities` once per thread and launch a fresh read-only reviewer via `delegate_task` on a distinct model family when available (for example, build on Gemini/Codex and audit on Claude, or vice versa). **Single-provider fallback** (for example, Codex-only setups): launch a fresh read-only review thread with zero builder history (using a different model tier or higher reasoning effort if available), pass the raw diff and test outputs directly, and explicitly label the verdict and Sign-Off Desk entry `single-provider review (reduced independence)`. **Keep it read-only:** `delegate_task` has no read-only setting, and by default the reviewer shares your checkout. Write "do not edit files" in the task. For Git work, also pass `isolation: "worktree"`, which starts from the parent commit and leaves uncommitted edits out, so give the reviewer a commit hash or paste the complete diff. A reviewer in a remote environment needs the same.
3. **Rubric:** Follow Mode B (5 lenses + 6 false-pass test traps) or Mode C (blind-first second reader for high-stakes docs/data) in `../../deliverable-quality/references/adversarial-and-blind-audit.md`.
4. **Structured handback:** Reviewer reports findings strictly as **Blocker** (must fix before shipping), **Polish** (quick fix in same pass), and **Note** (informational).
5. **Direct fix and re-check (wakeup mechanics):**
   - Route Blocker and straightforward Polish fixes back to the builder.
   - Note that `notifyOnCompletion: true` on `t3_thread_launch` only wakes the Captain on the thread's **first** run. For fix turns:
     - Either launch a fresh bounded fix thread (`t3_thread_launch` with `notifyOnCompletion: true`), OR
     - Send the fix with `t3_thread_send` and follow it with `t3_thread_wait` (up to `45000` ms; if it returns `next`, end your turn so T3 wakes you). If you message a finished delegated child, `t3_thread_send` starts a new task and returns a `taskId` whose completion wakes you.
   - **Two-round fix cap and scope breaker:** cap builder-reviewer fix cycles at 2 rounds per deliverable and block fixes that expand past the user's request; at the limit, stop, report what changed and what remains open, and ask the user.
   - **Worker owns its PR watch:** when a task thread opens or updates a PR, it watches its own PR (`watch_pull_request`) and handles CI or review fixes within the 2-round cap; the Captain watches a PR only when no worker thread owns it.
   - Once fixes pass local verification, run a fresh independent re-check on the updated diff before moving the milestone to the Release Sign-Off Desk.
   - Escalate to the user only when builder and reviewer disagree on product, editorial, or UX calls.

## 2. Root-cause gate and stuck-bug rule (2-model diagnosis)

Reproduce and prove root cause with a command or minimal test before editing code (never guess-and-patch):
- **Red command first:** before forming a theory, name and run one fast, repeatable command that fails on this exact symptom, and show its output with secrets redacted. The same command must pass after the fix. If you cannot build one, say what you tried and what you need.
- **Prove the break landed:** when you break code or a fixture on purpose to test a check (including `--self-test` cases), diff it against a clean copy before trusting the failure, and confirm the check failed for that reason. Then restore it and watch the check pass.

If a bug survives 2 failed fix attempts on the same model, stop iterating on it:
1. Run an independent diagnosis on 2 distinct models in parallel (not a 4-model council on routine work).
2. Isolate the first concrete factual disagreement between their hypotheses.
3. Verify that disagreement experimentally with a command or minimal repro instead of voting.

## 3. Post-wave perf and pruning pass

After a feature wave lands, launch one separate thread focused strictly on subtraction and speed: bundle/payload trimming, layout shift and paint timing, dead code/CSS/asset removal, and post-deploy staging cleanup.
