# Captain thread rotation and pre-launch checklist

## Captain rotation ritual (state file as memory)

Do not let a Captain thread degrade past ~15 user turns, ~100 tool calls, or its first context compaction:

1. **Persist state:** Update `tasks/<date>-<sprint>-captain-state.md` after each milestone or commit (not only at rotation) with verbatim links to every active/finished thread, current writer and release locks, heavy-job count, audit statuses, Release Sign-Off Desk rows, each open thread's step list and count, a short **Dead ends / what already failed** block so switched agents do not repeat broken paths (promote repeatable cross-sprint lessons into `tasks/MISTAKES.md`), and concrete Next Steps so a new thread needs zero prior chat history. Write the date, time, and time zone at the top, and rewrite Next Steps from the current lock table and thread list, so no finished thread is still listed as active.
2. **Launch successor and update authority:** Call `t3_thread_launch` for the fresh Captain thread pointing it at the state file, `AGENTS.md`, and `whiphand/SKILL.md`. Tell it that every claim in the state file was true at the time written there: before acting on one, the successor checks the live state (commits, threads, locks, branches, pull requests, deployed versions) and corrects the file where it differs. Then update `Active Captain thread` in the state file to the successor's verbatim thread link.
3. **Hand off the pin (if pinned):** If `t3_thread_list` shows this retiring Captain thread has `pinned: true`, call `t3_thread_organize` with `action: "pin"` on the successor's `threadId`, then `action: "unpin"` on this thread. Done when `t3_thread_list` shows the successor pinned and this thread unpinned. If this thread is not pinned, leave pins alone; the state file's `Active Captain thread` link remains authoritative.
4. **Clean up sidebar:** Settle or archive the retiring Captain thread (and any finished task threads from completed waves) using `t3_thread_organize`.

## Pre-launch checklist (before starting any writer thread)

- [ ] Read-only milestone spec exists (owned files, do-not-touch boundaries, verification commands, rollback path).
- [ ] Chosen worktree `baseRef` verified to contain every required spec or config file (pushed to remote if using `origin/<default-branch>` with `startFromOrigin: true`, or local `baseRef` with `startFromOrigin: false` for unpublished/stacked commits).
- [ ] Writer and release lock table checked (no concurrent writer on the same root or release on the same live target) and heavy-job count is `<= 2`.
- [ ] `orchestrator_capabilities` checked if setting `modelSelection` or delegating cross-model.
- [ ] Dry-run immutability check and independent adversarial audit planned before Sign-Off Desk escalation.
- [ ] On Captain rotation: state file updated (including `Active Captain thread` link), front-desk pin handed off if the retiring Captain is pinned, and retired threads settled (`t3_thread_organize`).
