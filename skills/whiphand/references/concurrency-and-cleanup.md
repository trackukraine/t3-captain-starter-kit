# Concurrency, writer locks, and staging hygiene

Designed for one laptop or workstation running parallel agents without thrashing CPU, RAM, or files.

## 1. One-writer-per-root lock

Maintain the lock table in `tasks/<date>-<sprint>-captain-state.md` before launching any writer thread. Never run two threads writing to the same directory at the same time. Read the workspace's lock roots from `AGENTS.md`.

Read-only research, spec, and audit threads can run in parallel freely.

**One release at a time per live target.** Two threads with separate folders can still collide on the same deployed site, protected branch, or shared dataset. Give each shared target its own row in the lock table, then right before every deploy or push:
- Check that no other release or push to that target is running (the lock table, plus a process or CI check).
- Confirm the live version is still the one your dry run was built on. If it moved, rebase and repeat the dry run.
- **Tie live deploys to the reviewed build:** make plain deploy commands dry-run by default, and require an explicit flag plus reviewed build ID/hash (for example `./deploy.sh --deploy <build-id>`) that publishes the already-verified build without rebuilding and refuses if built files changed.
- Hold the row until live verification passes, then free it.

## 2. Git worktree rules (avoiding base traps)

When two coding tasks must run in parallel on the same Git repository, launch them with `workspaceStrategy: { type: "worktree" }`:
- **Uncommitted files do not carry over, and local commits are not on `origin`:** Verify that the chosen `baseRef` actually contains every required wave spec, state file, or config change (for example via `git ls-tree <baseRef> <path>`). Either push the bootstrap commit before using `origin/<default-branch>` with `startFromOrigin: true`, or pass the local branch as `baseRef` with `startFromOrigin: false`.
- **Independent work:** Uses `origin/<default-branch>` with `startFromOrigin: true` (or local default if there is no remote) once required bootstrap files are pushed there.
- **Stacked or unpublished local work:** If M1 depends on unpushed commits from M0 or a locally committed spec/config, pass the local branch as `baseRef` with `startFromOrigin: false`.
- Never create worktrees manually in the shell for a T3 thread; let `workspaceStrategy` bind them.

## 3. Heavy-job pacing

Headless browsers (Playwright/Puppeteer), Docker builds, bundlers, and full integration suites dominate local CPU and RAM.
- Keep concurrent heavy jobs at **2 or fewer** across the whole machine.
- Only run 2 heavy jobs simultaneously when each targets a distinct root or isolated worktree.
- Queue extra heavy jobs behind completion notifications; never poll in a loop.
- For a slow background shell command or Monitor in your own thread (build, test suite, or deploy; not subagents or dev servers), call `t3_background_wait` with its `taskIds` and end your turn. It keeps the thread marked Working (`waiting=false` clears it), and the provider's background-task notice wakes you.
- Stop a delegated helper (`delegate_task` child) you replaced or no longer need with `task_cancel`, so it does not keep using quota or a heavy-job slot.

## 4. Safe staging cleanup

- Record a deploy-to-staging map in the sprint state file linking each release timestamp/commit to its dry-run or staging directory and rollback backup path.
- Prune superseded staging or temp build directories **only after** live deploy verification succeeds.
- Never delete rollback backups, active staging dirs, or user data without explicit approval.
