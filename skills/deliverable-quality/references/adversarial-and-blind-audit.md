# Adversarial code review, architecture, and blind-first audits

Three verification modes for high-stakes deliverables.

## Mode A: explain architecture (before refactoring)

When tracing an unfamiliar multi-file subsystem, write 5 short sections:
1. **Overview:** what the subsystem owns and its hard invariants.
2. **Key concepts and data flow:** source files -> transforms -> generated outputs.
3. **How it works:** execution path (cold vs. warm load, edge paths).
4. **Where things live:** clickable file paths and symbols.
5. **Gotchas ("what usually lies"):** fragile couplings, load-order rules, or silent failure modes.

## Mode B: 5-lens adversarial code and release audit

Treat every diff as suspect. Delegate to a fresh read-only thread on a distinct model family via `delegate_task` when multiple providers are enabled, handing it the concrete diff/commit and verification outputs. If only one provider is enabled (for example, Codex-only), launch a fresh read-only review thread with zero builder history (using a different model tier or higher reasoning effort if available) and explicitly label the verdict `single-provider review (reduced independence)`:

1. **Correctness, data integrity, and 6 false-pass test traps:**
   - Check logic, edge cases, schemas/types, and derived vs. hardcoded counts/dates.
   - Check every test and verification gate for these 6 false-pass traps:
     1. *Top-of-page-only checks:* layout passes at scroll `y=0` while scrolled headers or panels break.
     2. *CSS masking:* `overflow-x: hidden` hides clipping so overflow assertions falsely pass.
     3. *Self-compared baselines:* diff/golden check compares new output against itself instead of the real prior baseline.
     4. *Stubbed paths:* mocking or bypassing the code path (service worker, auth guard, parser) the test claims to verify.
     5. *Silent skips:* missing file, fixture, or binary exits `0` instead of failing loudly.
     6. *Mutating dry-runs:* `--dry-run` silently creates or edits tracked, untracked, or gitignored files (verify before-and-after `shasum -a 256` / `sha256sum` checksums of protected inputs, modified targets, and relevant ignored output directories such as `dist/` or `build/`, plus `git status --short --untracked-files=all --ignored=matching`, not `git status --short` alone).
2. **UX, layout, and accessibility:** opening and scrolled desktop light/dark (`1440x900`) and mobile (`390px`/`360px`), sticky headers inside scroll containers (`overflow-x: clip` vs. `auto`), empty/loading/error states, keyboard focus traps.
3. **Idempotency and blast radius:** running the build/migration twice yields identical output; dry-runs leave no side effects; unrelated files stay untouched.
4. **Security and zero-leak:** no hardcoded secrets, tokens, internal paths, debug notes, or unsafe link schemes/HTML injection.
5. **Performance and payload:** bundle/asset bloat, N+1 queries, unnecessary observers, layout shift (`CLS < 0.05`), or cold-start regressions.

**Verdict format:**
- **Blocker (must fix before shipping):** broken behavior, wrong data, security leak, non-idempotent build, false-pass gate, mobile breakage.
- **Polish (fix in same pass):** visual clipping, low contrast, awkward copy, redundant code.
- **Note (informational):** intentional tradeoffs or pre-existing context.

## Mode C: blind-first second-reader audit (specs, reports, and data)

For high-stakes writing, PRDs, vendor evaluations, research memos, or structured extractions where confirmation bias weakens review:

1. **Keep a full flagship model:** never downgrade accuracy judgment to a lightweight model.
2. **Stage 1 (deterministic scan):** run `scripts/hygiene_gate.py` (or a domain schema script) first to catch mechanical formatting, link, placeholder, and schema errors.
3. **Stage 2 (blind read):** read the raw primary source material in full before opening the draft. Independently note the core facts, dates, attribution, hedges, and caveats.
4. **Stage 3 ("prove it wrong" diff):** open the draft and check every claim against the source:
   - *Attribution and direction:* who actually said or did what? Keep relayed statements distinct from direct statements.
   - *Hedges and scope:* keep qualifiers (`may`, `reportedly`, `appears`, `at least`, `some`) and exact scope (`proposed` != `shipped`, `like` != `including`).
   - *Event dates:* date an event by when it happened, not when a report or article was published.
   - *Verbatim quotes:* put quotation marks only around words seen directly inside an opened source file, never paraphrases.
   - *Silence vs. contradiction:* do not cut a sourced claim because another source omits it; only a direct contradiction on the same event or metric changes it.
   - *Conflicting metrics:* never silently blend or average conflicting numbers across dates or sources; show them side by side with each `"as of"` date.
   - *Caveats and replies:* scan the full source (including footnotes and closing paragraphs) for responses, limits, or counterpoints.
5. **Verdicts:** mark each item `Approve`, `Approve with edits` (with concrete replacement), `Downgrade`, or `Reject` (with reason).
