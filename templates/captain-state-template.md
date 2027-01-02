# Sprint captain state: <Sprint Name>

- Status: `active` | `waiting_for_decision` | `done`
- Last updated: YYYY-MM-DD HH:MM <time zone> (update after each milestone or commit, not only on rotation; if a note and the code or commits disagree, trust the code and fix the note)
- Active Captain thread: `<verbatim T3 thread link>`
- Rotation count: 1
- Repo / base commit: `<branch> @ <short-sha>`
- Wave spec file: `tasks/<date>-<wave>-spec.md`

## 1. Decision queue (for human)

- Ready for decision:
  - *(None yet)*
- In flight:
  - *(None yet)*
- Blocked / needs ruling:
  - *(None yet)*

## 2. Writer lock table (1 writer per root, at most 2 heavy jobs)

| Root / worktree | Locked by (thread link) | Mode (`writer` / `read-only` / `release`) | Heavy job? (`yes`/`no`) | Since |
|---|---|---|---|---|
| `[repo root]` | *(free)* | - | no | - |
| `[live site, protected branch, or shared dataset]` | *(free)* | - | no | - |

- Current heavy-job count: `0 / 2`
- Provider cooldowns / fallback order: *(none active)*

## 3. Milestone and cross-model audit tracker

| Milestone | Scope | Builder thread | Steps (count + step list) | Dry-run verify (immutability OK?) | Adversarial audit (model + verdict) | Re-check | Status |
|---|---|---|---|---|---|---|---|
| M0 | `<deliverable>` | `<link>` | `0/6` (build, local checks, review, fixes, sign-off, release) | `pending` | `pending` | `n/a` | `queued` |
| M1 | `<deliverable>` | `<link>` | `0/6` (build, local checks, review, fixes, sign-off, release) | `pending` | `pending` | `n/a` | `queued` |

## 4. Release Sign-Off Desk (batch live approvals here)

| Milestone | What changed | Dry-run + audit verdict | Reviewed build ID / live command | Rollback command / backup path | Approved? |
|---|---|---|---|---|---|
| *(none ready yet)* | - | - | - | - | `pending` |

## 5. Deploy-to-staging map (for safe cleanup)

| Release timestamp | Target | Commit / version | Dry-run / staging dir | Rollback backup path | Cleanup status |
|---|---|---|---|---|---|
| *(none yet)* | - | - | - | - | - |

## 6. Key decisions made

- YYYY-MM-DD: `<concise record of user ruling or architectural decision>`

## 7. Dead ends and what already failed

- `<approach, tool, or command that failed and why, so a switched agent does not retry it>`
- *(Promote repeatable cross-sprint mistakes and gotchas into `tasks/MISTAKES.md`.)*

## 8. Next step (for Captain rotation)

Write this so a fresh Captain thread can take over without reading prior chat history. Rewrite it from sections 2 and 3 at every rotation:
1. `<next action>`
2. `<threads currently awaited>`
3. `<open blockers or Sign-Off Desk items pending>`
