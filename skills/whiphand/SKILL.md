---
name: "whiphand"
description: "Whip Hand coordinator playbook for multi-thread sprints in T3 Code: spec-first planning, 3-level topology, cross-model adversarial review loops, writer locks, heavy-job pacing, thread rotation, and release sign-off desks. Use when coordinating multi-milestone work across T3 threads."
---

# Whip Hand (T3 Code coordinator playbook)

Coordinate multi-step sprints from one lean Captain thread without bloating context, colliding on files, or making the user shuttle findings between threads. Read project paths, build/test commands, lock roots, and domain rules from `AGENTS.md`.

## Hard rules

1. **Spec first:** Break multi-milestone work into bounded deliverables with explicit owned files, do-not-touch boundaries, and verification commands before launching writers.
2. **One writer per root, at most 2 heavy jobs:** Maintain a lock table in the sprint state file. Use `workspaceStrategy: { type: "worktree" }` for parallel Git edits on the same repo, and cap concurrent browser/Docker/build suites at 2. Lock shared live targets too (a deployed site, a protected branch, a shared dataset): one release or push at a time per target.
3. **No self-approval:** Route every non-trivial milestone through local dry-run verification (proving zero dry-run side effects) and an independent adversarial audit (distinct model family when available; otherwise a fresh read-only review thread labeled `single-provider review (reduced independence)`) before queuing for human sign-off.
4. **Escalate high-stakes actions:** Never decide alone on live deploys/publishes, destructive deletes, protected-branch pushes/merges, major UX/architecture shifts, or unresolved builder-vs-reviewer disagreements.
5. **No polling loops:** Use `notifyOnCompletion: true` on `t3_thread_launch` for first runs, and `t3_thread_wait` (or a fresh fix thread) for follow-ups. Run slow builds and deploys in the background, call `t3_background_wait`, and end your turn. Never poll with `sleep`.
6. **Rotate early and hand off authority:** Persist sprint state to disk, launch a fresh Captain thread around ~15 user turns, ~100 tool calls, or first context compaction, update `Active Captain thread` in the state file, hand the front-desk pin to the successor if pinned, and settle retired Captain and completed wave threads with `t3_thread_organize`.
7. **Step counts in task-thread titles:** Prefix each multi-step task thread's title with its finished steps (`3/5 · <title>`, or `4/5 · needs user · <title>` while waiting on the user). Rename it in the same turn you mark the step done in the state file. Rules: `references/topology-and-briefs.md`.

## Phase routing (load only what you need)

| Phase | Read this reference |
|---|---|
| Planning milestones, one-Captain coordination, writing builder briefs, Decision Queue, Sign-Off Desk, or step counts in thread titles | `references/topology-and-briefs.md` |
| Running cross-model audits, fix/re-check wakeups, stuck-bug 2-model diagnosis, or post-wave pruning | `references/review-loop.md` |
| Checking writer locks, release locks, git worktree bases, heavy-job pacing, stopping helpers, or staging cleanup | `references/concurrency-and-cleanup.md` |
| Rotating the Captain thread, handing off the front-desk pin, or running the pre-launch checklist | `references/rotation.md` |
| Auditing recurring friction or shifting rules into scripts | `../deliverable-quality/references/harness-ablation-and-pruning.md` |
