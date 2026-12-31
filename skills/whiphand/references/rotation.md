# Captain thread rotation and pre-launch checklist

## Captain rotation ritual (state file as memory)

Do not let a Captain thread degrade past ~15 user turns, ~100 tool calls, or its first context compaction:

1. **Persist state:** Update `tasks/<date>-<sprint>-captain-state.md` with verbatim links to every active/finished thread, current writer locks, heavy-job count, audit statuses, Release Sign-Off Desk rows, and concrete Next Steps so a new thread needs zero prior chat history.
2. **Launch successor:** Call `t3_thread_launch` for the fresh Captain thread pointing it at the state file, `AGENTS.md`, and `whiphand/SKILL.md`.
3. **Clean up sidebar:** Settle or archive the retiring Captain thread (and any finished task threads from completed waves) using `t3_thread_organize`.

## Pre-launch checklist (before starting any writer thread)

- [ ] Read-only milestone spec exists (owned files, do-not-touch boundaries, verification commands, rollback path).
- [ ] Chosen worktree `baseRef` verified to contain every required spec or config file (pushed to remote if using `origin/<default-branch>` with `startFromOrigin: true`, or local `baseRef` with `startFromOrigin: false` for unpublished/stacked commits).
- [ ] Writer lock table checked (no concurrent writer on the same root) and heavy-job count is `<= 2`.
- [ ] `orchestrator_capabilities` checked if setting `modelSelection` or delegating cross-model.
- [ ] Dry-run immutability check and independent adversarial audit planned before Sign-Off Desk escalation.
- [ ] State file updated before rotating the Captain thread.
