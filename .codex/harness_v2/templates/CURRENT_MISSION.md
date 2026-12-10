# CURRENT MISSION

> Keep this file current, concrete and short. Do not paste project history.
> Template stays with Harness; the active copy lives in external per-repo runtime state.

## MISSION

`<one bounded mission>`

## MODE

`PROBE | ENGINEERING | HARDENING`

## GOAL

`<observable outcome>`

## SUCCESS_CRITERIA

- `<criterion 1>`
- `<criterion 2>`
- `<criterion 3>`

## SOURCE_BASELINE

- Build/commit: `<identity>`
- Scene/state: `<exact baseline>`
- Quality/settings: `<parity requirements>`
- Evidence: `<receipt/report path>`

## PROBE_VALUE_GATE

<!-- Required when MODE=PROBE. Choose a mission-specific observable threshold before implementation. -->
- Observable: `<FPS / frame time / pass time / work removal / correctness result>`
- Minimum worthwhile result: `<mission-specific threshold; no global Solum percentage>`
- Measurement: `<A0/B/A1 method, sample requirement and noise rule>`

## QUALITY_GATE

- Allowed: `A_IDENTICAL | B_PERCEPTUALLY_EQUIVALENT`
- Forbidden for normal Sensus optimization: `C_NOTICEABLE_DEGRADATION`
- Acceptance evidence: `<visual/parity owner and method>`

## CURRENT_STATE

- Proven: `<facts only>`
- Unknown: `<missing evidence>`
- Blocker: `<owner/reason or NONE>`

## ALLOWED_CHANGES

- `<paths/systems/actions>`

## DO_NOT_TOUCH

- `<unrelated systems/files>`
- `<destructive/external actions without authority>`

## RELEVANT_DOCS

- `<repo-relative doc 1>`
- `<repo-relative doc 2>`
- `<maximum normally 1–3>`

## RELEVANT_FILES

- `<repo-relative source/tool 1>`
- `<repo-relative source/tool 2>`

## CURRENT_BRANCH

- Expected branch: `<branch>`
- Expected HEAD/checkpoint: `<commit or WORKTREE_ONLY>`

## EXPECTED_DIRTY

<!-- Use KIND + exact path or directory prefix. KIND: TRACKED, UNTRACKED, ANY. -->
<!-- Examples: TRACKED apps/engine/file.java ; UNTRACKED _work/probe/ ; ANY docs/mission/ -->
- NONE

## CHECKPOINT

- Last verified state: `<short statement>`
- Evidence: `<path/hash/test>`
- Date/session: `<UTC>`

## NEXT_ACTION

`<one exact first action after VERIFY>`

## STOP_CONDITIONS

- `<condition requiring user or new evidence>`
- `<scope/quality/correctness bound>`
