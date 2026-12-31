# Wave / milestone spec: <Project or Feature Name>

*Produced by a read-only planning thread (writing only this spec file) before any builder modifies code. Before launching worktree builders, verify that the chosen `baseRef` actually contains this spec and any required config (push first if using `origin/<default-branch>` with `startFromOrigin: true`, or set `baseRef` to your local branch with `startFromOrigin: false`).*

- Repo / base commit: `<branch> @ <short-sha>`
- Date: YYYY-MM-DD
- Goal: `<1-2 sentences stating what ships and why>`

## Global hard invariants

1. `<e.g., Dry-run builds leave zero side effects on tracked files or data directories>`
2. `<e.g., No new external runtime dependencies unless approved>`
3. `<e.g., Every custom verification check includes a --self-test proving non-zero exit on broken input>`

---

## Milestone breakdown

### M0: `<Foundation / pruning / test gate first>`
- Deliverable: `<verifiable outcome>`
- Owned files (only edit these):
  - `<path/to/file1>`
  - `<path/to/file2>`
- Do not touch: `<sibling directories, data folders, live deploy scripts, other milestones' files>`
- Dependencies: none
- Workspace mode: `root` | `worktree` (`baseRef`: `origin/main` with `startFromOrigin: true` only after required spec/config commits are pushed, OR local `<branch>` with `startFromOrigin: false` when relying on unpushed local bootstrap commits; verify with `git ls-tree <baseRef> <spec-path>`)
- Verification commands (run before handing back):
  - Pre/post dry-run immutability check (`shasum -a 256` / `sha256sum` of protected inputs, modified targets, and relevant `.gitignore`d output directories before and after, plus `git status --short --untracked-files=all --ignored=matching`)
  - `<lint / typecheck / unit test / dry-run build command>`
- Rollback path: `<git revert <sha> / restore backup path>`
- Adversarial audit model: `<distinct model family via delegate_task; or fresh read-only review thread labeled single-provider review (reduced independence) if only one provider is enabled>`

### M1: `<Core feature / refactor>`
- Deliverable: `<verifiable outcome>`
- Owned files (only edit these):
  - `<path/to/file3>`
- Do not touch: `<...>`
- Dependencies: `M0` audited clean
- Workspace mode: `root` | `worktree` (if stacking on unpushed M0, set `baseRef` to M0's local branch and `startFromOrigin: false`)
- Verification commands: `<...>`
- Rollback path: `<...>`
- Adversarial audit model: `<distinct model family; or single-provider review (reduced independence) fallback>`

### M2: `<Post-wave perf and pruning>`
- Deliverable: trim bundle/asset payload, remove dead code/CSS/assets, verify CLS/paint/timing budgets, and list superseded staging folders for post-deploy cleanup.
- Owned files (only edit these): `<paths touched in M0/M1 + build/style cleanup targets>`
- Do not touch: `<user data, rollback backups, live deploy targets>`
- Dependencies: `M1` audited clean
- Workspace mode: `root` | `worktree` (`baseRef` from M1, `startFromOrigin: false`)
- Verification commands: `<full dry-run suite + before-vs-after size and timing metrics>`
- Rollback path: `<git revert <sha>>`
- Adversarial audit model: `<distinct model family; or single-provider review (reduced independence) fallback>`

---

## Execution and concurrency plan

- Lock roots: `<list roots and whether milestones run sequentially or in parallel worktrees>`
- Heavy-job cap: `<= 2` concurrent build, browser, or Docker suites.
- Release Sign-Off Desk: hold all live deploys and merges until every milestone passes dry-run verify and independent re-check (cross-model when available; otherwise labeled `single-provider review (reduced independence)`), then present one approval table with rollback commands.
