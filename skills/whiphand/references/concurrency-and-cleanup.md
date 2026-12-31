# Concurrency, writer locks, and staging hygiene

Designed for one laptop or workstation running parallel agents without thrashing CPU, RAM, or files.

## 1. One-writer-per-root lock

Maintain the lock table in `tasks/<date>-<sprint>-captain-state.md` before launching any writer thread. Never run two threads writing to the same directory at the same time. Read the workspace's lock roots from `AGENTS.md`.

Read-only research, spec, and audit threads can run in parallel freely.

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

## 4. Safe staging cleanup

- Record a deploy-to-staging map in the sprint state file linking each release timestamp/commit to its dry-run or staging directory.
- Prune superseded staging or temp build directories **only after** live deploy verification succeeds.
- Never delete rollback backups, active staging dirs, or user data without explicit approval.
