---
name: solum-hardening
description: Harden an already working SOLUM architecture through edge cases, regression scope, restoration, diagnostics, UX, long-run validation, and final evidence. Use only in HARDENING mode, not to invent new features.
---

# SOLUM Hardening

## Entry gate

- CURRENT_MISSION mode is `HARDENING`.
- Core architecture works and has a linked checkpoint.
- No unresolved primary ownership question remains.
- Regression and device acceptance scopes are explicit.

If the architecture is still hypothetical, return to PROBE/ENGINEERING rather than hardening a design document.

## Review areas

- edge inputs and missing metadata;
- SOURCE fallback and recovery;
- repeated enable/disable lifecycle;
- state restoration;
- concurrency/revision boundaries;
- memory/resource leaks;
- frame pacing and thermal stability;
- visual transitions/pop/ghost/stale state;
- error reason coverage;
- UX of controls and diagnostic export;
- compatibility with declared scenes/assets/devices.

## Validation sequence

1. VERIFY checkpoint and expected dirty.
2. Run dependency-scoped CHECK_FAST.
3. Test negative and fallback paths.
4. Test repeated lifecycle/restore.
5. Review diff for architecture drift and fake counters.
6. Build only required target.
7. Run device/source-test parity when required.
8. Run FULL_GATE only at final major checkpoint/release.
9. Record unavailable evidence without fake zero/PASS.

## Regression rules

- Select regression tests by dependency graph.
- Preserve accepted user behavior.
- A new defect is not fixed by weakening the acceptance gate.
- Optional evidence failure may be non-fatal; correctness corruption remains fatal.
- Restore is reported independently from original failure.

## Completion

`DONE` requires success criteria, checks, artefacts and known issues. Build PASS alone is insufficient. User owns final visual acceptance and physical-device verdict.

## Forbidden

- new blind optimization candidate;
- quality reduction hidden as hardening;
- unrelated cleanup;
- deleting old work without authority;
- broad history reading without a specific question;
- silently changing CURRENT_MISSION scope.

## Handoff

Keep LAST_HANDOFF under 100 lines: final truth, changed files, tests, known problems, exact next action and expected dirty.

