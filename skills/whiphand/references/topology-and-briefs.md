# Topology, task briefs, and decision queues

## Three-level topology

| Level | Scope | Tooling and rules |
|---|---|---|
| Captain (1 active thread per sprint) | Plans milestones, launches bounded task threads, enforces locks/pacing, routes review fixes directly to builders, and maintains one Decision Queue plus one Release Sign-Off Desk. | Launches top-level threads with `t3_thread_launch` (`notifyOnCompletion: true`, plus `modelSelection` from `orchestrator_capabilities`). Tracks state in `tasks/<date>-<sprint>-captain-state.md`. |
| Task thread (1 bounded milestone) | Owns one deliverable (`M0`, `M1`, migration, audit) with explicit owned files and do-not-touch boundaries. | Runs local tests and dry-run checks before handing back. Never bundles an unrelated second batch. Uses `workspaceStrategy: { type: "worktree" }` when parallel Git work needs branch isolation. |
| Subagent (scoped slice inside a task thread) | Mechanical file searches, inventories, or independent cross-model reviews. | Fast native subagents for mechanical read-only slices; `delegate_task` for cross-model audits or isolated worktrees. |

**One Captain at a time:** The sprint state file's `Active Captain thread` link is authoritative (usually also pinned as the user's front desk). Before launching or assigning work, check the state file's `Active Captain thread` and list running threads so nothing runs twice. Any other thread that plans or assigns cross-thread work sends its open items to the active Captain with `t3_thread_send`, finishes what it already started, and then settles. A status question stays a status question: answer it, and pass any follow-up work to the active Captain unless the user asks to run it there.

## Task thread brief contract

Before launching writers on a multi-milestone wave, run a read-only planning pass (`tasks/_MILESTONE_SPEC_TEMPLATE.md`) and include all 5 elements in every builder prompt:

1. **Single bounded goal** (`M0`, `M1`, etc.).
2. **Owned files** (the only files this thread may edit) and **do-not-touch** boundaries.
3. **Hard invariants** (from `AGENTS.md`, including dry-run immutability: compare before/after checksums of protected inputs, modified targets, and relevant `.gitignore`d output directories such as `dist/` or `build/`, plus `git status --short --untracked-files=all --ignored=matching`, not `git status --short` alone).
4. **Verification commands** to execute before handing back (never report an unexecuted read as Pass).
5. **Return format** (changed files, exact test/dry-run outputs, rollback notes, open blockers).

## Captain decision boundary

**Handle autonomously:**
- Launch read-only research, spec, inventory, and adversarial audit threads in parallel.
- Route mechanical and Blocker review findings back to builders (`t3_thread_send` or a fresh fix thread) so the user never copy-pastes between threads.
- Enforce writer locks, heavy-job caps, and Captain thread rotations.

**Escalate to the user:**
- Production deploys, live publishes, or releases (defined in `AGENTS.md`).
- Major product, visual, UX, or architecture shifts.
- Deleting files, database rows, unmerged branches, or external records.
- Pushing to protected branches or opening/merging external PRs unless pre-authorized.
- Unresolved disagreements between builder and reviewer.

## One-thread Decision Queue and Sign-Off Desk

Report status in one compact block:
- **Ready for decision:** action, dry-run/audit verdict, clickable file paths or preview links.
- **In flight:** active threads (verbatim T3 links), locked roots, awaited event.
- **Blocked / needs ruling:** one concrete question with recommended options (no raw log dumps).

When a wave finishes audit, batch live approvals into one **Release Sign-Off Desk** table (see `tasks/_CAPTAIN_TEMPLATE.md`): Milestone, What changed, Dry-run + audit verdict, Live command/action, and Rollback command/backup path.

## Step counts in thread titles

To make progress scannable from the sidebar on desktop and mobile, prefix each multi-step task thread's title with its count of finished steps (`3/5 · Add CSV export`):

- **Set the steps at launch:** List the thread's steps in the state file (a build milestone is usually build, local checks, review, fixes, sign-off, release) and launch with the count at `0/N`. If the plan changes, update `N` in both places.
- **Count a step only when its evidence is in** (test output, review verdict, user approval). Use whole finished steps, never percentages or estimates.
- **Update both together:** Whenever you mark a step done in the state file, rename the thread in the same turn with `t3_thread_update` (`action: "rename"`, the `threadId`, and the full `title`). Keep the words after the count unchanged, including any title the user chose.
- **Flag the user's turn:** While a thread waits on the user, write `4/5 · needs user · <title>`. Drop the flag once the user answers.
- **Who and which:** The Captain renames; task threads only report finished steps. Leave the Captain thread, single-step threads, and subagents without a count.
- **On takeover:** A new Captain compares every open thread's sidebar title against its step count in the state file and fixes any mismatch.
